"""Phase 4b: the engine runs typed DDL after the script, checks the columns it made, and refuses to drop a column that
holds a value.

A custom field's value lives in a column of a `CUSTOMSAVERPERMITMANAGEMENT` table, so creating a field adds a column and
undoing it drops one. The statement is built by the engine from names the loader checked; the engine proves the column
exists with the type asked for, that the table gained exactly the columns the call named, and (before a drop) that no
row holds a value. The catalog here is small and built for the test; the real operation is proven in the sandbox.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

import pytest
import yaml
from epl_delivery.catalog import loader
from epl_delivery.config import engine
from fake_write_db import FakeWriteDb

TYPE_ID = str(uuid.UUID(int=0xA1))
USER = str(uuid.UUID(int=0xB2))
TABLE = "CUSTOMSAVERPERMITMANAGEMENT"

APPLY = """
IF EXISTS (SELECT 1 FROM PMPERMITTYPE WHERE PMPERMITTYPEID = @PermitTypeId) THROW 52821, 'already exists', 1;
INSERT INTO PMPERMITTYPE (PMPERMITTYPEID, NAME, LASTCHANGEDBY) VALUES (@PermitTypeId, @Name, @ChangedBy);
"""
ROLLBACK = """
DELETE FROM PMPERMITTYPE WHERE PMPERMITTYPEID = @PermitTypeId;
"""
IN_BOUNDS = {
    "version": 1,
    "tables": [{"name": "PMPERMITTYPE", "operations": ["insert", "delete"]},
               {"name": "OBJECTCACHESTAGING", "operations": ["insert"]}],
    "procedures": [{"name": "USP_OBJECTCACHESTAGING_INSERT_BULK"}],
    "ddl": [{"statement": f"ALTER TABLE {TABLE} ADD <column> <type> NULL"},
            {"statement": f"ALTER TABLE {TABLE} DROP COLUMN <column>"}],
    "endpoints": []}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def entry(tmp_path: Path) -> loader.Operation:
    root = tmp_path / "catalog"
    (root / "sql").mkdir(parents=True)
    (root / "sql" / "type.apply.sql").write_text(APPLY)
    (root / "sql" / "type.rollback.sql").write_text(ROLLBACK)
    manifest = {"version": 1, "operations": [{
        "id": "type-create", "version": 1, "kind": "permit_type", "status": "draft", "description": "Test type.",
        "parameters": [{"name": "PermitTypeId", "type": "guid", "description": "id"},
                       {"name": "ChangedBy", "type": "guid", "description": "author"},
                       {"name": "Name", "type": "text", "max_length": 50, "description": "name"},
                       {"name": "Columns", "type": "json", "description": "storage columns",
                        "fields": {"name": "text", "type": "text"}}],
        "writes": [{"table": "PMPERMITTYPE", "operations": ["insert", "delete"], "key_column": "PMPERMITTYPEID",
                    "key_param": "PermitTypeId", "expect": {"fixed": 1}}],
        "ddl": [{"kind": "add_column", "table": TABLE, "per": "Columns", "column_field": "name",
                 "type_field": "type"},
                {"kind": "drop_column", "table": TABLE, "per": "Columns", "column_field": "name"}],
        "procedures": [], "endpoints": [],
        "cache_classes": ["EnerGovBusiness.PermitManagement.PermitTypeSecondaryData"],
        "apply": {"file": "sql/type.apply.sql", "sha256": sha(APPLY)},
        "rollback": {"file": "sql/type.rollback.sql", "sha256": sha(ROLLBACK), "refuses_when": ["a permit exists"]}}]}
    (root / "manifest.json").write_text(json.dumps(manifest))
    bounds = tmp_path / "in_bounds.yaml"
    bounds.write_text(yaml.safe_dump(IN_BOUNDS))
    return loader.load(root, bounds).get("type-create")


COLUMNS = [{"name": "HeightFence", "type": "int"}, {"name": "MaterialFence", "type": "nvarchar(36)"}]


def values() -> dict[str, Any]:
    return {"PermitTypeId": TYPE_ID, "ChangedBy": USER, "Name": "Fence", "Columns": COLUMNS}


def script_effect(db: FakeWriteDb, sql: str, params: tuple) -> None:
    if "DELETE FROM PMPERMITTYPE" in sql:
        db.tables["PMPERMITTYPE"] = [r for r in db.tables["PMPERMITTYPE"] if r["PMPERMITTYPEID"] != params[0]]
        return
    db.tables["PMPERMITTYPE"].append({"PMPERMITTYPEID": params[0], "NAME": params[2]})


def world(with_columns: bool = False) -> FakeWriteDb:
    db = FakeWriteDb()
    db.effect = script_effect
    db.columns[TABLE] = {"CUSTOMSAVERID": ("char", 36), "Existing": ("int", None)}
    if with_columns:
        db.columns[TABLE].update({"HeightFence": ("int", None), "MaterialFence": ("nvarchar", 36)})
        db.tables["PMPERMITTYPE"].append({"PMPERMITTYPEID": TYPE_ID, "NAME": "Fence"})
    return db


def apply(db: FakeWriteDb, entry: loader.Operation) -> engine.Outcome:
    return engine.run(db, entry, values(), "apply", allow_draft_scripts=True, author=USER)


def void(db: FakeWriteDb, entry: loader.Operation) -> engine.Outcome:
    return engine.run(db, entry, values(), "rollback", allow_draft_scripts=True, author=USER)


def test_apply_adds_each_column_after_the_script_and_before_the_cache(entry) -> None:
    db = world()
    out = apply(db, entry)
    assert out.committed, (out.refused, out.problems)
    assert db.log == ["xact_abort", "begin", "context", "script", "ddl", "ddl", "cache", "context_clear", "commit"]
    assert db.alters == [f"ALTER TABLE dbo.[{TABLE}] ADD [HeightFence] int NULL",
                         f"ALTER TABLE dbo.[{TABLE}] ADD [MaterialFence] nvarchar(36) NULL"]
    assert db.columns[TABLE]["HeightFence"] == ("int", None) and db.columns[TABLE]["MaterialFence"] == ("nvarchar", 36)
    assert out.ddl == [f"add_column {TABLE}.HeightFence int", f"add_column {TABLE}.MaterialFence nvarchar(36)"]


def test_rollback_drops_the_columns_when_no_row_holds_a_value(entry) -> None:
    db = world(with_columns=True)
    out = void(db, entry)
    assert out.committed, (out.refused, out.problems)
    assert db.alters == [f"ALTER TABLE dbo.[{TABLE}] DROP COLUMN [HeightFence]",
                         f"ALTER TABLE dbo.[{TABLE}] DROP COLUMN [MaterialFence]"]
    assert set(db.columns[TABLE]) == {"CUSTOMSAVERID", "Existing"}
    assert out.ddl == [f"drop_column {TABLE}.HeightFence", f"drop_column {TABLE}.MaterialFence"]


def test_a_column_that_holds_a_value_is_never_dropped(entry) -> None:
    db = world(with_columns=True)
    db.values[(TABLE, "MaterialFence")] = 3
    out = void(db, entry)
    assert not out.committed and "MaterialFence" in (out.refused or "") and "value" in (out.refused or "")
    assert db.alters == [] and db.rollbacks == 1 and db.commits == 0
    assert "HeightFence" in db.columns[TABLE] and len(db.tables["PMPERMITTYPE"]) == 1


def test_a_column_that_already_exists_is_refused_and_nothing_is_kept(entry) -> None:
    db = world()
    db.columns[TABLE]["MaterialFence"] = ("nvarchar", 36)
    out = apply(db, entry)
    assert not out.committed and "MaterialFence" in (out.refused or "") and "already" in (out.refused or "")
    assert db.alters == [] and db.tables["PMPERMITTYPE"] == [] and db.rollbacks == 1


def test_a_column_to_drop_that_is_missing_is_refused(entry) -> None:
    db = world(with_columns=True)
    del db.columns[TABLE]["HeightFence"]
    out = void(db, entry)
    assert not out.committed and "HeightFence" in (out.refused or "") and "not in" in (out.refused or "")
    assert db.commits == 0 and len(db.tables["PMPERMITTYPE"]) == 1


def test_a_column_made_with_the_wrong_type_is_caught_and_rolled_back(entry) -> None:
    db = world()

    def wrong_type(d: FakeWriteDb, table: str, verb: str, column: str) -> None:
        if column == "HeightFence":
            d.columns[table][column] = ("bigint", None)

    db.on_alter = wrong_type
    out = apply(db, entry)
    assert not out.committed and any("HeightFence" in p and "int" in p for p in out.problems)
    assert db.commits == 0 and "HeightFence" not in db.columns[TABLE] and db.tables["PMPERMITTYPE"] == []


def test_a_table_that_gained_a_column_the_call_did_not_name_is_caught(entry) -> None:
    db = world()

    def extra(d: FakeWriteDb, table: str, verb: str, column: str) -> None:
        d.columns[table]["Stray"] = ("int", None)

    db.on_alter = extra
    out = apply(db, entry)
    assert not out.committed and any("column count" in p and "+3" in p and "+2" in p for p in out.problems)
    assert db.commits == 0 and "Stray" not in db.columns[TABLE]


def test_a_database_error_in_the_alter_rolls_back_the_script_too(entry) -> None:
    db = world()
    db.fail_alter = True
    out = apply(db, entry)
    assert not out.committed and out.refused and "database error" in out.refused
    assert db.tables["PMPERMITTYPE"] == [] and "commit" not in db.log and "rollback" in db.log


def test_a_failed_script_never_reaches_the_ddl(entry) -> None:
    db = world()
    db.tables["PMPERMITTYPE"].append({"PMPERMITTYPEID": TYPE_ID, "NAME": "x"})

    def throws(d: FakeWriteDb, sql: str, params: tuple) -> None:
        from fake_write_db import ScriptError
        raise ScriptError(52821, b"already exists")

    db.effect = throws
    out = apply(db, entry)
    assert not out.committed and db.alters == []


# --- a lock the application holds (found live in 4b) ---------------------------------------------------------

def test_every_run_sets_a_lock_timeout_before_its_transaction_starts(entry) -> None:
    db = world()
    assert apply(db, entry).committed
    assert db.lock_timeouts == ["SET LOCK_TIMEOUT 8000"]
    assert db.sql.index("SET LOCK_TIMEOUT 8000") < db.sql.index("BEGIN TRAN")


def test_a_lock_the_application_will_not_release_ends_in_a_rollback_with_a_plain_message(entry) -> None:
    class LockTimeout(Exception):
        pass

    db = world()

    def blocked(d: FakeWriteDb, sql: str, params: tuple) -> None:
        raise LockTimeout(1222, b"Lock request time out period exceeded.")

    db.effect = blocked
    out = apply(db, entry)
    assert not out.committed and db.commits == 0 and "commit" not in db.log and "rollback" in db.log
    assert out.refused and "application" in out.refused and "try again" in out.refused
    assert "1222" not in out.refused
