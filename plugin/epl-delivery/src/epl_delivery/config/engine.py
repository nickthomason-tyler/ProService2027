"""The `epl-config` run sequence (docs/design/epl-config.md section 5).

One operation, one set of values, one direction (`apply` or `rollback`), on a connection the caller opened to a
registered environment:

    validate values, then: SET XACT_ABORT ON, BEGIN TRAN, snapshot before, run the catalog script, queue the cache,
    snapshot after, compare, then COMMIT when every comparison holds, else ROLLBACK.

The comparison is the proof that the script did what its entry says and nothing else to the declared tables: each
table's row count changed by exactly the manifest's formula, and the rows with this call's key values are exactly the
ones the operation creates or removes. A mismatch, a guard that throws, or any database error rolls the transaction
back. The engine never writes the change log: the caller does that after a commit, so an entry exists only for a
change that was kept.

Nothing here takes SQL, a table name or an id from an agent. Table and column names come from the manifest, which the
loader checked; values are bound by the driver.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from epl_delivery.catalog import loader

MAX_KEYS = 1000
# The running application polls setup tables (workflow templates) with its own session. A write that waits on one of
# its locks would hold the connection until the driver gives up, so a wait longer than this ends in a rollback.
LOCK_TIMEOUT_MS = 8000
LOCK_TIMEOUT_ERROR = 1222
GUARD_CODES = range(52800, 52900)
CACHE_SQL = (
    "DECLARE @names dbo.LONG_NAMES;\nINSERT INTO @names (NAME) VALUES {values};\n"
    "EXEC dbo.USP_OBJECTCACHESTAGING_INSERT_BULK @NAMES = @names;"
)
# The role cache clear rows the Admin UI writes when it saves a record type with role security: one per role, area 3
# (Role), the role id as the additional id, in UTC. The application's service sends them on and marks them sent.
ROLES_SQL = "SELECT DISTINCT ROLEID FROM ROLERECORDTYPEXREF WHERE RECORDTYPEID = %s AND MODULERECORDTYPEID = %s"
CLEAR_QUEUE_SQL = ("INSERT INTO CACHECLEARQUEUE (CREATEDDATE, CREATEDBYBUSINESSOBJECT, CACHECLEARAREAID, ADDITIONALID) "
                   "VALUES {values}")
CLEAR_QUEUE_ROW = "(GETUTCDATE(), 'Role', 3, %s)"
CLEAR_QUEUE_COUNT_SQL = "SELECT COUNT(*) FROM CACHECLEARQUEUE"
# char(36), not the driver's nvarchar: the function reads the first 36 single-byte characters of CONTEXT_INFO.
SET_CONTEXT = ("DECLARE @user char(36) = %s; DECLARE @ctx varbinary(128) = CAST(@user AS varbinary(128)); "
               "SET CONTEXT_INFO @ctx;")
CLEAR_CONTEXT = "SET CONTEXT_INFO 0x"
_log = logging.getLogger("epl-config")


class AuthorError(Exception):
    pass


class _Refused(Exception):
    """A check the engine itself makes before it changes anything (a DDL step that would be unsafe)."""


@dataclass
class Outcome:
    direction: str
    committed: bool = False
    refused: str | None = None  # a guard's message, or a database error class
    problems: list[str] = field(default_factory=list)  # comparison failures
    rows_expected: int = 0
    rows_changed: int = 0
    expected: dict[str, int] = field(default_factory=dict)
    observed: dict[str, int] = field(default_factory=dict)
    ddl: list[str] = field(default_factory=list)  # the DDL steps that ran, e.g. "add_column TABLE.Column int"
    before: dict[str, Any] = field(default_factory=dict)
    after: dict[str, Any] = field(default_factory=dict)


def resolve_changed_by(conn: Any, login: str | None) -> str:
    """The SUSERGUID of the environment's `changed_by_login` (docs/epl-schema-notes.md, Application users)."""
    if not login:
        raise AuthorError("this environment has no changed_by_login; a person adds it to the registry entry "
                          "(`epl env register --changed-by-login`) before a catalog write can run")
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT SUSERGUID FROM USERS WHERE ID = %s AND BACTIVE = 1", (login,))
        rows = cursor.fetchall()
    finally:
        cursor.close()
    if len(rows) != 1:
        raise AuthorError(f"changed_by_login must match exactly one active application user; it matched {len(rows)}")
    return str(rows[0][0])


def run(conn: Any, entry: loader.Operation, values: Mapping[str, Any], direction: str, *,
        allow_draft_scripts: bool, author: str) -> Outcome:
    """Run the operation in one transaction. Raises `CatalogError` for a refusal before anything is sent.

    `author` is the SUSERGUID of the environment's `changed_by_login`. The application's own history triggers read
    the acting user from the session's CONTEXT_INFO (`dbo.UFN_GET_USERID_FROM_CONTEXT_INFO`), which only the
    application sets, so a delete or update through SQL fails on a NOT NULL CHANGEDBY unless the engine sets it. It
    is set inside the transaction and cleared before the commit, and on every other way out.
    """
    entry.check_runnable(allow_draft_scripts)
    if not loader.GUID.fullmatch(author):
        raise loader.CatalogError("the author must be an application user's SUSERGUID")
    sql, bound = entry.bind(values, direction)  # also validates the values
    expected = entry.expected_changes(values, direction)
    keys = entry.key_values(values)
    steps = entry.ddl_steps(values, direction)
    _check_keys(keys)
    out = Outcome(direction=direction, expected=expected,
                  rows_expected=entry.rows_expected(values))
    cache = entry.cache_names(values)
    clear = entry.role_cache_clear
    clear_type = values[clear["record_type"]] if clear else None
    cursor = conn.cursor()
    try:
        cursor.execute("SET XACT_ABORT ON")
        cursor.execute(f"SET LOCK_TIMEOUT {LOCK_TIMEOUT_MS}")
        cursor.execute("BEGIN TRAN")
        try:
            cursor.execute(SET_CONTEXT, (author,))
            out.before = _snapshot(cursor, keys)
            columns_before = {t: _column_count(cursor, t) for t in {s.table for s in steps}}
            roles: list[str] = []
            if clear and direction == "rollback":  # the script deletes the role rows, so read the roles first
                roles = _roles(cursor, clear_type, clear["module_record_type"])
            cursor.execute(sql, bound)
            _run_ddl(cursor, steps, out)
            for call_sql, call_bound in entry.procedure_calls(values, direction):
                cursor.execute(call_sql, call_bound)
            queued_before = _queue_count(cursor) if clear else 0
            if clear:
                if direction == "apply":
                    roles = _roles(cursor, clear_type, clear["module_record_type"])
                if roles:
                    cursor.execute(CLEAR_QUEUE_SQL.format(values=", ".join([CLEAR_QUEUE_ROW] * len(roles))),
                                   tuple(roles))
            if cache:
                cursor.execute(CACHE_SQL.format(values=", ".join(["(%s)"] * len(cache))), tuple(cache))
            out.after = _snapshot(cursor, keys)
            out.observed = {t: out.after[t]["count"] - out.before[t]["count"] for t in out.before}
            out.rows_changed = sum(abs(n) for n in out.observed.values())
            out.problems = _compare(entry, keys, expected, out)
            out.problems += _verify_ddl(cursor, steps, columns_before)
            if clear:
                queued = _queue_count(cursor) - queued_before
                if not roles or queued != len(roles):
                    out.problems.append(f"CACHECLEARQUEUE: {queued} role cache clear rows were added, expected "
                                        f"{len(roles)} (one per role) and at least 1")
            if out.problems:
                _rollback(cursor)
                return out
            # A count the manifest only bounds (a procedure's rows) is now proven to be the key rows; the log's
            # "expected" is what the call was proven to touch.
            out.rows_expected += sum(abs(out.observed[w.table]) - w.minimum for w in entry.writes
                                     if w.minimum is not None)
            cursor.execute(CLEAR_CONTEXT)
            cursor.execute("COMMIT")
            out.committed = True
            return out
        except _Refused as exc:
            _rollback(cursor)
            out.refused = str(exc)
            return out
        except Exception as exc:  # noqa: BLE001 - every database error ends in a rollback
            _rollback(cursor)
            out.refused = _describe(exc)
            _log.warning("epl-config: %s %s rolled back: %s", entry.id, direction, type(exc).__name__)
            return out
    finally:
        cursor.close()


def _roles(cursor: Any, record_type: str, module_record_type: int) -> list[str]:
    cursor.execute(ROLES_SQL, (record_type, module_record_type))
    return sorted(str(r[0]) for r in cursor.fetchall())


def _queue_count(cursor: Any) -> int:
    cursor.execute(CLEAR_QUEUE_COUNT_SQL)
    return int(cursor.fetchall()[0][0])


def _column_count(cursor: Any, table: str) -> int:
    cursor.execute("SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = %s", (table,))
    return int(cursor.fetchall()[0][0])


def _column_info(cursor: Any, table: str, column: str) -> tuple[Any, ...] | None:
    cursor.execute("SELECT DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, IS_NULLABLE FROM INFORMATION_SCHEMA.COLUMNS "
                   "WHERE TABLE_NAME = %s AND COLUMN_NAME = %s", (table, column))
    rows = cursor.fetchall()
    return tuple(rows[0]) if rows else None


def _run_ddl(cursor: Any, steps: list[loader.DdlStep], out: Outcome) -> None:
    """Run the typed DDL steps. Names and types were checked by the loader and `ddl_steps`; nothing here is text from
    an agent. Every step is checked before the first runs, and a drop is refused while any row holds a value, so a
    field's data is never destroyed by an undo."""
    for step in steps:
        info = _column_info(cursor, step.table, step.column)
        if step.kind == "add_column" and info is not None:
            raise _Refused(f"column {step.column} already exists in {step.table}; nothing was changed")
        if step.kind == "drop_column":
            if info is None:
                raise _Refused(f"column {step.column} is not in {step.table}; nothing was changed")
            cursor.execute(f"SELECT COUNT(*) FROM dbo.[{step.table}] WHERE [{step.column}] IS NOT NULL")
            held = int(cursor.fetchall()[0][0])
            if held:
                raise _Refused(f"{held} rows in {step.table} hold a value in column {step.column}; clear the values "
                               "first, the column is not dropped while it holds data")
    for step in steps:
        if step.kind == "add_column":
            cursor.execute(f"ALTER TABLE dbo.[{step.table}] ADD [{step.column}] {step.type} NULL")
            out.ddl.append(f"add_column {step.table}.{step.column} {step.type}")
        else:
            cursor.execute(f"ALTER TABLE dbo.[{step.table}] DROP COLUMN [{step.column}]")
            out.ddl.append(f"drop_column {step.table}.{step.column}")


def _type_matches(info: tuple[Any, ...], wanted: str) -> bool:
    base, _, length = wanted.partition("(")
    return (str(info[0]).lower() == base and (int(length.rstrip(")")) == info[1] if length else True)
            and str(info[2]).upper() == "YES")


def _verify_ddl(cursor: Any, steps: list[loader.DdlStep], columns_before: Mapping[str, int]) -> list[str]:
    """Each table gained or lost exactly the columns the call named, and each added column has the type asked for."""
    problems: list[str] = []
    for table, before in columns_before.items():
        mine = [s for s in steps if s.table == table]
        want = sum(1 if s.kind == "add_column" else -1 for s in mine)
        change = _column_count(cursor, table) - before
        if change != want:
            problems.append(f"{table}: column count changed by {change:+d}, expected {want:+d}")
    for step in steps:
        info = _column_info(cursor, step.table, step.column)
        if step.kind == "add_column" and (info is None or not _type_matches(info, str(step.type))):
            problems.append(f"{step.table}.{step.column}: the column is not {step.type} NULL as asked")
        elif step.kind == "drop_column" and info is not None:
            problems.append(f"{step.table}.{step.column}: the column is still there after the drop")
    return problems


def _rollback(cursor: Any) -> None:
    cursor.execute("IF @@TRANCOUNT > 0 ROLLBACK")
    cursor.execute(CLEAR_CONTEXT)  # CONTEXT_INFO belongs to the session, so a rollback does not undo it


def _check_keys(keys: Mapping[str, tuple[str, list[Any]]]) -> None:
    for table, (column, values) in keys.items():
        if len(values) > MAX_KEYS:
            raise loader.CatalogError(f"{table}: a call may name at most {MAX_KEYS} {column} values, not {len(values)}")
        if len({str(v).lower() for v in values}) != len(values):
            raise loader.CatalogError(f"{table}: a {column} value appears more than once in this call")


def _describe(exc: Exception) -> str:
    """A guard's own message, or the error's class. Server and login details stay in the server's log."""
    args = exc.args
    if args and isinstance(args[0], int) and args[0] in GUARD_CODES and len(args) > 1:
        text = args[1].decode("utf-8", "replace") if isinstance(args[1], bytes) else str(args[1])
        return text.split("\n", 1)[0].strip()
    if args and args[0] == LOCK_TIMEOUT_ERROR:
        return (f"the application held a lock on these rows for more than {LOCK_TIMEOUT_MS // 1000} seconds; "
                "nothing was changed, try again")
    return f"database error ({type(exc).__name__}); the transaction was rolled back"


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    return value


def _snapshot(cursor: Any, keys: Mapping[str, tuple[str, list[Any]]]) -> dict[str, Any]:
    """Per declared table: its row count and the rows holding this call's key values."""
    snap: dict[str, Any] = {}
    for table, (column, values) in keys.items():
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = int(cursor.fetchall()[0][0])
        rows: list[dict[str, Any]] = []
        if values:  # a call with no key values for this table (an empty optional list) holds no rows
            placeholders = ", ".join(["%s"] * len(values))
            cursor.execute(f"SELECT * FROM {table} WHERE {column} IN ({placeholders})", tuple(values))
            names = [d[0] for d in cursor.description or []]
            rows = [{n: _plain(v) for n, v in zip(names, row, strict=True)} for row in cursor.fetchall()]
        snap[table] = {"count": count, "rows": rows}
    return snap


def _key_set(snapshot: Mapping[str, Any], column: str) -> set[str]:
    return {str(r[column]).lower() for r in snapshot["rows"] if column in r}


def _compare(entry: loader.Operation, keys: Mapping[str, tuple[str, list[Any]]], expected: Mapping[str, int],
             out: Outcome) -> list[str]:
    problems: list[str] = []
    for write in entry.writes:
        table = write.table
        column, values = keys[table]
        wanted = {str(v).lower() for v in values}
        if write.minimum is not None:
            problems.extend(_compare_variable(write, column, out))
            continue
        if out.observed[table] != expected[table]:
            problems.append(f"{table}: row count changed by {out.observed[table]:+d}, expected {expected[table]:+d}")
            continue
        before, after = _key_set(out.before[table], column), _key_set(out.after[table], column)
        ops = entry.script_ops.get(out.direction, {}).get(table, frozenset())
        if "insert" in ops:
            ok = before == set() and after == wanted
        elif "delete" in ops:
            ok = before == wanted and after == set()
        else:
            ok = before == wanted and after == wanted
        if not ok:
            problems.append(f"{table}: the key rows do not match the {column} values of this call "
                            f"(before {len(before)}, after {len(after)}, named {len(wanted)})")
    return problems


def _compare_variable(write: loader.Write, column: str, out: Outcome) -> list[str]:
    """A table whose row count the manifest does not fix: the rows are the call's key rows and no others.

    The snapshot's rows are those holding this call's key values, so on apply the table must have none before and at
    least `minimum` after, and the count must have moved by exactly that many (a stray row for another key would make
    it move by more). On rollback every key row must be gone, and the count must have moved by exactly their number.
    """
    table, minimum = write.table, int(write.minimum or 0)
    before, after = len(out.before[table]["rows"]), len(out.after[table]["rows"])
    moved = out.observed[table]
    if out.direction == "apply":
        if before != 0:
            return [f"{table}: {before} rows for this call's key existed before the call"]
        if after < minimum:
            return [f"{table}: {after} rows were added for this call's key, expected at least {minimum}"]
        if moved != after:
            return [f"{table}: row count changed by {moved:+d} but only {after} rows hold this call's key"]
        return []
    if after != 0:
        return [f"{table}: {after} rows for this call's key remain after the call"]
    if moved != -before:
        return [f"{table}: row count changed by {moved:+d}, expected -{before} (the rows for this call's key)"]
    return []
