"""An in-memory stand-in for the EPL database, for the epl-config engine's offline tests.

It understands exactly the statements the engine sends (SET XACT_ABORT, BEGIN TRAN, COMMIT, rollback, the snapshot
SELECTs, the catalog script and the cache queue call) and runs the fee template script's effect in Python. It checks
the engine's sequence and decisions. Whether the SQL itself is right is proven against the sandbox.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Callable
from typing import Any

KEYS = {"CAFEETEMPLATE": "CAFEETEMPLATEID", "CACONDITIONGROUP": "CACONDITIONGROUPID",
        "CAFEETEMPLATEFEE": "CAFEETEMPLATEFEEID"}


class ScriptError(Exception):
    """What the driver raises when the script THROWs: (number, message)."""


class FakeWriteDb:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {t: [] for t in KEYS}
        self.tables["OBJECTCACHESTAGING"] = []
        self.tables["PMPERMITTYPE"] = []
        self.tables["ROLERECORDTYPEXREF"] = []
        # DDL: the columns of each table (name -> (data type, length)), the count of non-null values per column, and a
        # hook a test uses to make an ALTER do something other than what it says.
        self.columns: dict[str, dict[str, tuple[str, int | None]]] = {}
        self.values: dict[tuple[str, str], int] = {}
        self.on_alter: Callable[[FakeWriteDb, str, str, str], None] | None = None
        self.fail_alter = False
        self._saved_columns: dict[str, dict[str, tuple[str, int | None]]] | None = None
        self.procedure_calls: list[tuple[str, tuple]] = []
        self.on_procedure: Callable[[FakeWriteDb, str, tuple], None] | None = None
        self._saved: dict[str, list[dict[str, Any]]] | None = None
        self.log: list[str] = []
        self.alters: list[str] = []
        self.lock_timeouts: list[str] = []
        self.commits = 0
        self.rollbacks = 0
        self.scripts: list[tuple[str, tuple]] = []
        self.cache_calls: list[tuple] = []
        self.effect: Callable[[FakeWriteDb, str, tuple], None] = fee_template_effect
        self.users: list[tuple] = []
        self.closed = False
        self.fingerprint = ("energov_prod", "https://epl.example.com/", "2026.1.1.17", "svc_writer")
        self.sql: list[str] = []
        self.context: str | None = None
        self.context_seen_by_script: list[str | None] = []

    # --- connection ---
    def cursor(self) -> FakeWriteCursor:
        return FakeWriteCursor(self)

    def close(self) -> None:
        self.closed = True

    @property
    def in_tran(self) -> bool:
        return self._saved is not None

    def count(self, table: str) -> int:
        return len(self.tables[table])


class FakeWriteCursor:
    def __init__(self, db: FakeWriteDb) -> None:
        self.db = db
        self.description: list[tuple] | None = None
        self._rows: list[tuple] = []

    def execute(self, sql: str, params: tuple = ()) -> None:
        db = self.db
        text = " ".join(sql.split())
        db.sql.append(text)
        self.description, self._rows = None, []
        if text.upper().startswith("SET XACT_ABORT ON"):
            db.log.append("xact_abort")
        elif text.upper().startswith("SET LOCK_TIMEOUT"):
            db.lock_timeouts.append(text)  # not in db.log: the sequence tests do not care about it
        elif "ENERGOVENTERPRISESERVERBUILD" in text.upper():
            self.description = [(n,) for n in ("database_name", "application_url", "server_build", "login")]
            self._rows = [db.fingerprint]
        elif "SET CONTEXT_INFO @ctx" in text:
            db.context = params[0]
            db.log.append("context")
        elif text == "SET CONTEXT_INFO 0x":
            db.context = None
            db.log.append("context_clear")
        elif text.upper() == "BEGIN TRAN":
            assert db._saved is None, "a transaction is already open"
            db._saved = copy.deepcopy(db.tables)
            db._saved_columns = copy.deepcopy(db.columns)
            db.log.append("begin")
        elif text.upper() == "COMMIT":
            assert db._saved is not None
            db._saved = None
            db.commits += 1
            db.log.append("commit")
        elif "ROLLBACK" in text.upper() and "@@TRANCOUNT" in text.upper():
            if db._saved is not None:
                db.tables = db._saved
                db.columns = db._saved_columns or {}
                db._saved = None
                db.rollbacks += 1
            db.log.append("rollback")
        elif text == "SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = %s":
            self.description, self._rows = [("n",)], [(len(db.columns.get(params[0], {})),)]
        elif text.startswith("SELECT DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, IS_NULLABLE FROM INFORMATION_SCHEMA.COLUMNS"):
            found = db.columns.get(params[0], {}).get(params[1])
            self.description = [("DATA_TYPE",), ("CHARACTER_MAXIMUM_LENGTH",), ("IS_NULLABLE",)]
            self._rows = [(found[0], found[1], "YES")] if found else []
        elif m := re.fullmatch(r"SELECT COUNT\(\*\) FROM dbo\.\[(\w+)\] WHERE \[(\w+)\] IS NOT NULL", text):
            self.description, self._rows = [("n",)], [(db.values.get((m.group(1), m.group(2)), 0),)]
        elif m := re.fullmatch(r"ALTER TABLE dbo\.\[(\w+)\] (ADD|DROP COLUMN) \[(\w+)\](?: (\S+) NULL)?", text):
            table, verb, column, kind = m.group(1), m.group(2), m.group(3), m.group(4)
            db.log.append("ddl")
            db.alters.append(text)
            if db.fail_alter:
                raise RuntimeError("alter failed")
            cols = db.columns.setdefault(table, {})
            if verb == "ADD":
                base, _, length = kind.partition("(")
                cols[column] = (base, int(length.rstrip(")")) if length else None)
            else:
                cols.pop(column)
            if db.on_alter:
                db.on_alter(db, table, verb, column)
        elif m := re.fullmatch(r"SELECT COUNT\(\*\) FROM (\w+)", text):
            self.description, self._rows = [("n",)], [(db.count(m.group(1)),)]
        elif m := re.fullmatch(r"SELECT \* FROM (\w+) WHERE (\w+) IN \(([%s, ]+)\)", text):
            table, column = m.group(1), m.group(2)
            rows = [r for r in db.tables[table] if r[column] in set(params)]
            names = sorted({k for r in db.tables[table] for k in r}) or [column]
            self.description = [(n,) for n in names]
            self._rows = [tuple(r.get(n) for n in names) for r in rows]
        elif text.startswith("SELECT DISTINCT ROLEID FROM ROLERECORDTYPEXREF WHERE RECORDTYPEID = %s"):
            db.log.append("roles_read")
            self.description = [("ROLEID",)]
            found = sorted({r["ROLEID"] for r in db.tables["ROLERECORDTYPEXREF"]
                            if r["RECORDTYPEID"] == params[0] and r.get("MODULERECORDTYPEID") == params[1]})
            self._rows = [(role,) for role in found]
        elif text.startswith("INSERT INTO CACHECLEARQUEUE"):
            db.log.append("cache_clear")
            db.tables["CACHECLEARQUEUE"].extend(
                {"CREATEDBYBUSINESSOBJECT": "Role", "CACHECLEARAREAID": 3, "ADDITIONALID": p} for p in params)
        elif "USP_OBJECTCACHESTAGING_INSERT_BULK" in text:
            db.cache_calls.append(params)
            db.tables["OBJECTCACHESTAGING"].extend({"CLASSNAME": p} for p in params)
            db.log.append("cache")
        elif text.startswith("EXEC dbo."):
            db.procedure_calls.append((text, params))
            db.log.append("procedure")
            assert db.on_procedure is not None, f"no procedure was expected: {text[:80]}"
            db.on_procedure(db, text, params)
        elif text.startswith("SELECT SUSERGUID FROM USERS WHERE ID = %s"):
            self.description = [("SUSERGUID",)]
            self._rows = [row for row in db.users if row[1] == params[0]]
            self._rows = [(row[0],) for row in self._rows]
        elif text.startswith("DECLARE @"):
            db.scripts.append((sql, params))
            db.context_seen_by_script.append(db.context)
            db.log.append("script")
            db.effect(db, sql, params)
        else:
            raise AssertionError(f"the engine sent a statement the fake does not know: {text[:120]}")

    def fetchall(self) -> list[tuple]:
        return list(self._rows)

    def fetchone(self) -> tuple | None:
        return self._rows[0] if self._rows else None

    def close(self) -> None:
        pass


def fee_template_effect(db: FakeWriteDb, sql: str, params: tuple) -> None:
    """What the fee template apply and rollback scripts do to the three tables."""
    template_id, _changed_by, name, fees_json = params[:4]
    fees = json.loads(fees_json)
    if "DELETE FROM CAFEETEMPLATEFEE" in sql:
        t = db.tables
        t["CAFEETEMPLATEFEE"] = [r for r in t["CAFEETEMPLATEFEE"] if r["CAFEETEMPLATEID"] != template_id]
        groups = {f["group_id"] for f in fees}
        t["CACONDITIONGROUP"] = [r for r in t["CACONDITIONGROUP"] if r["CACONDITIONGROUPID"] not in groups]
        t["CAFEETEMPLATE"] = [r for r in t["CAFEETEMPLATE"] if r["CAFEETEMPLATEID"] != template_id]
        return
    db.tables["CAFEETEMPLATE"].append({"CAFEETEMPLATEID": template_id, "CAFEETEMPLATENAME": name})
    for f in fees:
        db.tables["CACONDITIONGROUP"].append({"CACONDITIONGROUPID": f["group_id"], "ISORGROUP": 0})
        db.tables["CAFEETEMPLATEFEE"].append({"CAFEETEMPLATEFEEID": f["id"], "CAFEETEMPLATEID": template_id,
                                               "FEENAME": f["name"]})
