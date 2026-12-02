"""The read path (R1): what `epl-read` runs, and how (docs/ARCHITECTURE.md, Read path).

The environment's SQL user can read and write (D13), so this module is the control that keeps a read a
read, tested as if it were the only one:

1. The lexer (`guard.sqllex`) refuses anything but reads before the database sees it. Ad hoc input is
   one SELECT; named library queries may hold several statements, each a read.
2. An ad hoc SELECT may name only allowlisted configuration tables: every name in it is compared with
   the database's own object catalog, read once per session by fixed code.
3. Every read runs inside an explicit transaction that is always rolled back, so a write that slipped
   past the lexer still changes nothing. The read stops if the transaction did not open.
4. Masked columns are replaced by source table and column (`sys.dm_exec_describe_first_result_set`).
5. Rows count against a budget per session, not per call.
"""

from __future__ import annotations

import datetime as dt
import decimal
import re
import uuid
from typing import Any

from ..guard import sqllex
from .allowlist import Allowlist

MASKED = "<masked>"
MAX_ROWS_PER_CALL = 1000
DEFAULT_MAX_ROWS = 200
TABLE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")

# SQL Server reserved keywords. A bare keyword can never be a table reference, so a keyword is skipped
# when names are compared with the object catalog, unless it appeared bracketed or quoted.
RESERVED = frozenset("""
ADD ALL ALTER AND ANY AS ASC AUTHORIZATION BACKUP BEGIN BETWEEN BREAK BROWSE BULK BY CASCADE CASE CHECK
CHECKPOINT CLOSE CLUSTERED COALESCE COLLATE COLUMN COMMIT COMPUTE CONSTRAINT CONTAINS CONTAINSTABLE CONTINUE
CONVERT CREATE CROSS CURRENT CURRENT_DATE CURRENT_TIME CURRENT_TIMESTAMP CURRENT_USER CURSOR DATABASE DBCC
DEALLOCATE DECLARE DEFAULT DELETE DENY DESC DISK DISTINCT DISTRIBUTED DOUBLE DROP DUMP ELSE END ERRLVL ESCAPE
EXCEPT EXEC EXECUTE EXISTS EXIT EXTERNAL FETCH FILE FILLFACTOR FOR FOREIGN FREETEXT FREETEXTTABLE FROM FULL
FUNCTION GOTO GRANT GROUP HAVING HOLDLOCK IDENTITY IDENTITY_INSERT IDENTITYCOL IF IN INDEX INNER INSERT
INTERSECT INTO IS JOIN KEY KILL LEFT LIKE LINENO LOAD MERGE NATIONAL NOCHECK NONCLUSTERED NOT NULL NULLIF OF
OFF OFFSETS ON OPEN OPENDATASOURCE OPENQUERY OPENROWSET OPENXML OPTION OR ORDER OUTER OVER PERCENT PIVOT PLAN
PRECISION PRIMARY PRINT PROC PROCEDURE PUBLIC RAISERROR READ READTEXT RECONFIGURE REFERENCES REPLICATION
RESTORE RESTRICT RETURN REVERT REVOKE RIGHT ROLLBACK ROWCOUNT ROWGUIDCOL RULE SAVE SCHEMA SECURITYAUDIT SELECT
SESSION_USER SET SETUSER SHUTDOWN SOME STATISTICS SYSTEM_USER TABLE TABLESAMPLE TEXTSIZE THEN TO TOP TRAN
TRANSACTION TRIGGER TRUNCATE TRY_CONVERT TSEQUAL UNION UNIQUE UNPIVOT UPDATE UPDATETEXT USE USER VALUES
VARYING VIEW WAITFOR WHEN WHERE WHILE WITH WITHIN WRITETEXT
""".split())

_SETUP = "SET NOCOUNT ON; SET XACT_ABORT ON; SET LOCK_TIMEOUT 5000; BEGIN TRAN;"
_TRANCOUNT = "SELECT @@TRANCOUNT;"
_ROLLBACK = "IF @@TRANCOUNT > 0 ROLLBACK TRAN;"
_CATALOG = "SELECT DISTINCT UPPER(name) FROM sys.all_objects;"
_DESCRIBE_RESULT = (
    "SELECT is_hidden, name, source_table, source_column "
    "FROM sys.dm_exec_describe_first_result_set(%s, NULL, 1) ORDER BY column_ordinal;"
)
_COLUMNS = (
    "SELECT c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH, c.IS_NULLABLE "
    "FROM INFORMATION_SCHEMA.COLUMNS c WHERE c.TABLE_SCHEMA = N'dbo' AND c.TABLE_NAME = %s ORDER BY c.ORDINAL_POSITION;"
)


class ReadRefused(Exception):
    pass


def to_json(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, decimal.Decimal):
        return str(value)
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<binary, {len(bytes(value))} bytes>"
    return str(value)


class ReadSession:
    """One bound environment, one connection, one row budget. The caller has already checked the
    environment's fingerprint on this connection (`connection.check_fingerprint`)."""

    def __init__(self, conn: Any, environment_id: str, allowlist: Allowlist, row_budget: int) -> None:
        self.conn = conn
        self.environment_id = environment_id
        self.allowlist = allowlist
        self.budget_remaining = row_budget
        self._objects: set[str] | None = None

    # --- the transaction ------------------------------------------------------------------------

    def _fixed(self, sql: str, *params: Any) -> list[tuple]:
        """Fixed server-side code, never user input: catalog reads, describes."""
        cursor = self.conn.cursor()
        try:
            if params:
                cursor.execute(sql, tuple(params))
            else:
                cursor.execute(sql)
            return [tuple(r) for r in cursor.fetchall()] if cursor.description else []
        finally:
            cursor.close()

    def _run_rolled_back(self, sql: str, params: tuple, max_rows: int, raw: bool = False) -> list[dict[str, Any]]:
        """Run `sql` inside BEGIN TRAN ... ROLLBACK and return its result sets, at most `max_rows` rows in
        all. Never call this with input the lexer has not passed: it is the seam the live test uses to
        prove that a write past the lexer is rolled back."""
        cursor = self.conn.cursor()
        try:
            cursor.execute(_SETUP)
            cursor.execute(_TRANCOUNT)
            opened = cursor.fetchone()
            if not opened or int(opened[0]) < 1:
                raise ReadRefused("the read transaction did not open, so nothing was run")
            if params:
                cursor.execute(sql, tuple(params))  # pyformat (%s) placeholders, bound by the driver
            else:
                cursor.execute(sql)  # no parameters, so a % in the text is sent as written
            sets, left = [], max_rows
            while True:
                if cursor.description:
                    columns = [d[0] for d in cursor.description]
                    rows = cursor.fetchmany(left + 1) if left >= 0 else []
                    truncated = len(rows) > left
                    rows = rows[:left]
                    left -= len(rows)
                    sets.append({"columns": columns,
                                 "rows": [tuple(r) for r in rows] if raw else [[to_json(v) for v in r] for r in rows],
                                 "truncated": truncated})
                if not cursor.nextset():
                    break
            return sets
        finally:
            try:
                cursor.execute(_ROLLBACK)
            finally:
                cursor.close()

    def _spend(self, sets: list[dict[str, Any]]) -> int:
        count = sum(len(s["rows"]) for s in sets)
        self.budget_remaining -= count
        return count

    def _limit(self, max_rows: int) -> int:
        if self.budget_remaining <= 0:
            raise ReadRefused("this session's row budget is spent; start a new session to read more")
        return max(1, min(max_rows, MAX_ROWS_PER_CALL, self.budget_remaining))

    # --- ad hoc SELECT ----------------------------------------------------------------------------

    def _object_names(self) -> set[str]:
        if self._objects is None:
            self._objects = {str(r[0]).upper() for r in self._fixed(_CATALOG)}
        return self._objects

    def _check_tables(self, sql: str) -> None:
        objects = self._object_names()
        quoted = {q.upper() for q in sqllex.quoted_names(sql)}
        for parts in sqllex.names(sql):
            for part in parts:
                name = part.upper()
                if name in RESERVED and name not in quoted:
                    continue
                if name in objects and name not in self.allowlist.tables:
                    reason = self.allowlist.never.get(name)
                    raise ReadRefused(
                        f"the query names {name}, which ad hoc reads may not use"
                        + (f" ({reason})" if reason else " because it is not on the configuration allowlist")
                        + "; use a named library query or describe the table instead"
                    )

    def _masks(self, sql: str) -> dict[int, str]:
        """Column positions to mask. Refuses a masked column used where its values cannot be traced."""
        masked_names = {m.column.upper() for m in self.allowlist.masks}
        used = {p.upper() for parts in sqllex.names(sql) for p in parts} & masked_names
        if not used:
            return {}
        visible = [r for r in self._fixed(_DESCRIBE_RESULT, sql) if not r[0]]
        positions: dict[int, str] = {}
        for i, (_, name, table, column) in enumerate(visible):
            if any(m.matches(table, column) for m in self.allowlist.masks):
                positions[i] = str(name)
            elif column is None:
                raise ReadRefused(
                    f"the query uses the masked column {', '.join(sorted(used))} where its values cannot be traced to "
                    "a column; select it directly so it is masked, or leave it out"
                )
        return positions

    def query(self, sql: str, max_rows: int = DEFAULT_MAX_ROWS) -> dict[str, Any]:
        try:
            sqllex.check_ad_hoc(sql)
        except sqllex.SqlRefused as exc:
            raise ReadRefused(str(exc)) from exc
        self._check_tables(sql)
        masks = self._masks(sql)
        limit = self._limit(max_rows)
        sets = self._run_rolled_back(sql, (), limit)
        result = sets[0] if sets else {"columns": [], "rows": [], "truncated": False}
        for row in result["rows"]:
            for i in masks:
                row[i] = MASKED
        count = self._spend(sets)
        return {**result, "row_count": count, "masked_columns": list(masks.values()),
                "budget_remaining": self.budget_remaining}

    # --- named library queries ------------------------------------------------------------------

    def run_named(self, sql: str, params: tuple, max_rows: int = DEFAULT_MAX_ROWS) -> dict[str, Any]:
        """Run a reviewed library query (already hash-checked by the library) with bound parameters."""
        try:
            sqllex.check_read_only(sql)
        except sqllex.SqlRefused as exc:
            raise ReadRefused(str(exc)) from exc
        sets = self._run_rolled_back(sql, params, self._limit(max_rows))
        count = self._spend(sets)
        return {"result_sets": sets, "row_count": count, "truncated": any(s["truncated"] for s in sets),
                "budget_remaining": self.budget_remaining}

    # --- fixed server reads (legacy adapters) ---------------------------------------------------

    def fixed_read(self, sql: str, max_rows: int) -> tuple[list[str], list[tuple]]:
        """One fixed read from server code, such as a legacy adapter: lexer-checked, rolled back, typed values.
        Its rows go to files and profile items, not to the model, so they do not spend the row budget; a read
        that returns more than `max_rows` rows is refused instead of cut short."""
        try:
            sqllex.check_read_only(sql)
        except sqllex.SqlRefused as exc:
            raise ReadRefused(str(exc)) from exc
        sets = self._run_rolled_back(sql, (), max_rows, raw=True)
        if not sets:
            return [], []
        if sets[0]["truncated"]:
            raise ReadRefused(f"a fixed read returned more than {max_rows} rows, so it was stopped")
        return sets[0]["columns"], sets[0]["rows"]

    # --- describe -------------------------------------------------------------------------------

    def describe(self, table: str) -> dict[str, Any]:
        if not TABLE_NAME.match(table or ""):
            raise ReadRefused("give a bare table name (letters, digits and underscores), without schema or brackets")
        rows = self._fixed(_COLUMNS, table)
        if not rows:
            raise ReadRefused(f"no table named {table} in the dbo schema")
        name = table.upper()
        return {
            "table": name,
            "columns": [{"name": r[0], "type": r[1], "max_length": r[2], "nullable": r[3] == "YES"} for r in rows],
            "ad_hoc_allowed": name in self.allowlist.tables,
            "never_reason": self.allowlist.never.get(name),
        }
