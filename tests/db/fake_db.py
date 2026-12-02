"""A fake DB-API connection that behaves like SQL Server for the read path's tests.

It tracks @@TRANCOUNT across calls, answers the fixed catalog and describe queries, and returns scripted
result sets for user SQL. It never touches a network.
"""

from __future__ import annotations

OBJECT_NAMES = ["PMPERMITTYPE", "PMPERMITWORKCLASS", "CAFEE", "SETTINGS", "USERS", "PMPERMIT", "COLUMNS", "TABLES"]


class FakeCursor:
    def __init__(self, conn: FakeConnection) -> None:
        self.conn = conn
        self.description: list[tuple] | None = None
        self._sets: list[tuple[list[str], list[tuple]]] = []
        self._rows: list[tuple] = []

    def _load(self, sets: list[tuple[list[str], list[tuple]]]) -> None:
        self._sets = list(sets)
        self._next()

    def _next(self) -> bool:
        if not self._sets:
            self.description, self._rows = None, []
            return False
        columns, rows = self._sets.pop(0)
        self.description = [(c, None, None, None, None, None, None) for c in columns]
        self._rows = list(rows)
        return True

    def execute(self, sql: str, params: tuple | None = None) -> FakeCursor:
        conn = self.conn
        params = tuple(params or ())
        conn.executed.append((sql, params))
        if conn.fail_on and conn.fail_on in sql:
            raise RuntimeError(f"simulated failure on {conn.fail_on}")
        text = sql.upper()
        if "ENERGOVENTERPRISESERVERBUILD" in text:
            self._load([(["database_name", "application_url", "server_build", "login"], [conn.fingerprint])])
        elif "@@SERVERNAME" in text:
            self._load([(["database_name", "server_name", "marker_present", "login"], [conn.legacy_fingerprint])])
        elif "BEGIN TRAN" in text:
            conn.trancount += 1
            self._load([])
        elif "ROLLBACK" in text:
            if "@@TRANCOUNT > 0" in text and conn.trancount > 0:
                conn.trancount = 0
                conn.rollbacks += 1
            self._load([])
        elif "@@TRANCOUNT" in text:
            self._load([(["trancount"], [(conn.trancount,)])])
        elif conn.answer is not None:  # a scripted database answers every other read
            columns, rows = conn.answer(sql)
            self._load([(columns, rows)])
        elif "SYS.ALL_OBJECTS" in text:
            self._load([(["name"], [(n,) for n in conn.object_names])])
        elif "DESCRIBE_FIRST_RESULT_SET" in text:
            self._load([(["is_hidden", "name", "source_table", "source_column"], conn.describe_rows)])
        elif "INFORMATION_SCHEMA.COLUMNS" in text:
            self._load([(["COLUMN_NAME", "DATA_TYPE", "CHARACTER_MAXIMUM_LENGTH", "IS_NULLABLE"],
                         conn.columns.get(params[0], []))])
        else:
            if conn.trancount and conn.writes_in_tran is not None:
                conn.writes_in_tran.append(sql)
            self._load(conn.results.get(sql.strip(), conn.default_result))
        return self

    def fetchmany(self, size: int) -> list[tuple]:
        out, self._rows = self._rows[:size], self._rows[size:]
        return out

    def fetchall(self) -> list[tuple]:
        out, self._rows = self._rows, []
        return out

    def fetchone(self) -> tuple | None:
        return self._rows.pop(0) if self._rows else None

    def nextset(self) -> bool:
        return self._next()

    def close(self) -> None:
        pass


class FakeConnection:
    def __init__(self) -> None:
        self.trancount = 0
        self.rollbacks = 0
        self.executed: list[tuple[str, tuple]] = []
        self.results: dict[str, list[tuple[list[str], list[tuple]]]] = {}
        self.default_result: list[tuple[list[str], list[tuple]]] = [(["one"], [(1,)])]
        self.object_names = list(OBJECT_NAMES)
        self.describe_rows: list[tuple] = []
        self.columns: dict[str, list[tuple]] = {}
        self.fail_on: str | None = None
        self.writes_in_tran: list[str] | None = None
        self.answer = None  # optional callable(sql) -> (columns, rows), such as a scripted legacy database
        self.closed = False
        self.fingerprint = ("energov_prod", "https://epl.example.com/", "2026.1.1.17", "svc_reader")
        self.legacy_fingerprint = ("cityview_example", "LEGACYSQL01", 1, "svc_reader")

    def cursor(self) -> FakeCursor:
        return FakeCursor(self)

    def close(self) -> None:
        self.closed = True

    def user_sql(self) -> list[str]:
        fixed = ("ENERGOVENTERPRISESERVERBUILD", "@@SERVERNAME", "BEGIN TRAN", "ROLLBACK", "@@TRANCOUNT",
                 "SYS.ALL_OBJECTS", "DESCRIBE_FIRST_RESULT_SET", "INFORMATION_SCHEMA", "SET NOCOUNT")
        return [s for s, _ in self.executed if not any(f in s.upper() for f in fixed)]
