"""O14 spike (R1 step 3): can the default driver (pymssql, D28) serve epl-read and Phase 4?

Runs against the sandbox in the repo's .env (the only target before the registry exists, CLAUDE.md),
through the R1 connection layer, with reads only, each inside a transaction that is rolled back. Prints
facts already in docs/epl-schema-notes.md and pass/fail results; never a server name, login, password,
setting value or row value.

    .tools/bin/uv run python -m scripts.spikes.o14_transport
"""

from __future__ import annotations

import datetime as dt
import decimal
import time
import uuid
from pathlib import Path

from epl_delivery.db import allowlist, connection, dotenv, registry
from epl_delivery.db.reads import RESERVED, ReadSession

REPO = Path(__file__).resolve().parents[2]


def main() -> int:
    env_file = REPO / ".env"
    values = dotenv.load_env_file(env_file)  # in-process only; nothing from it is printed
    server = values["SQLCMD_SERVER"] + (f",{values['SQLCMD_PORT']}" if values.get("SQLCMD_PORT") else "")
    env = registry.Environment(
        id="echo-sandbox", system="epl", kind="sandbox", server=server, database=values["SQLCMD_DATABASE"],
        env_file=str(env_file), fingerprint={"database": "?", "application_url": "?", "server_build": "?"},
        scope_confirmed=True, registered_by="spike", registered_on=dt.date.today().isoformat(),
        allow_draft_scripts=True,
    )
    creds = connection.credentials(env, env_file)
    results: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, note: str = "") -> None:
        results.append((name, bool(ok), note))

    started = time.perf_counter()
    conn = connection.open_connection(env, creds)
    check("connect with TLS settings from the .env", True, f"{time.perf_counter() - started:.2f}s")
    cur = conn.cursor()

    observed, _login = connection.read_fingerprint(cur)
    check("fingerprint read by fixed code", observed["database"] == "energov_prod"
          and observed["server_build"] == "2026.1.1.17" and bool(observed["application_url"]),
          f"database {observed['database']}, build {observed['server_build']}, application URL present: "
          f"{bool(observed['application_url'])}")

    cur.execute("SET NOCOUNT ON; SET XACT_ABORT ON; BEGIN TRAN;")
    cur.execute("SELECT @@TRANCOUNT;")
    inside = cur.fetchone()[0]
    cur.execute("SELECT @@TRANCOUNT;")
    still = cur.fetchone()[0]
    cur.execute("IF @@TRANCOUNT > 0 ROLLBACK TRAN;")
    cur.execute("SELECT @@TRANCOUNT;")
    after = cur.fetchone()[0]
    check("one transaction spans several execute calls (Phase 4 needs this)", (inside, still, after) == (1, 1, 0),
          f"@@TRANCOUNT {inside}, {still}, then {after} after ROLLBACK")

    cur.execute("SELECT N'a|b' + NCHAR(10) + N'c' + NCHAR(31) + N'd' AS v, CAST(75.25 AS money) AS m, "
                "CAST('2026-12-02T09:30:00' AS datetime2) AS t, NEWID() AS g, CAST(0x0102 AS varbinary(2)) AS b, "
                "CAST(NULL AS int) AS n;")
    v, m, t, g, b, n = cur.fetchone()
    check("values with separators and newlines survive", v == "a|b\nc\x1fd")
    check("typed values", isinstance(m, decimal.Decimal) and isinstance(t, dt.datetime)
          and isinstance(g, uuid.UUID | str) and bytes(b) == b"\x01\x02" and n is None,
          f"money {type(m).__name__}, datetime2 {type(t).__name__}, uniqueidentifier {type(g).__name__}")

    cur.execute("SELECT 1 AS a; SELECT 2 AS b, 3 AS c;")
    first = [d[0] for d in cur.description]
    cur.fetchall()
    second = [d[0] for d in cur.description] if cur.nextset() else []
    check("several result sets in one call", (first, second) == (["a"], ["b", "c"]))

    cur.execute("DECLARE @p nvarchar(4000) = %s; SELECT @p AS echoed;", ("x'; DELETE FROM CAFEE --",))
    check("parameters are bound, not spliced", cur.fetchone()[0] == "x'; DELETE FROM CAFEE --")

    cur.execute("SELECT is_hidden, name, source_table, source_column "
                "FROM sys.dm_exec_describe_first_result_set(%s, NULL, 1) ORDER BY column_ordinal;",
                ("SELECT NAME, LASTCHANGEDBY AS who FROM CAFEE",))
    described = [tuple(r) for r in cur.fetchall() if not r[0]]  # browse mode adds hidden key columns
    check("result columns trace to source table and column (masking)",
          [(r[2], r[3]) for r in described] == [("CAFEE", "NAME"), ("CAFEE", "LASTCHANGEDBY")],
          f"{[(r[1], r[2], r[3]) for r in described]}")

    cur.execute("SELECT DISTINCT UPPER(name) FROM sys.all_objects;")
    objects = {r[0] for r in cur.fetchall()}
    clashes = sorted(objects & RESERVED)
    check("object catalog read once", len(objects) > 1000, f"{len(objects)} distinct object names; "
          f"reserved keywords that are also object names: {clashes or 'none'}")
    allowed = allowlist.load()
    missing = sorted(allowed.tables - objects)
    check("every allowlisted table exists", not missing, f"{len(allowed.tables)} tables; missing: {missing or 'none'}")
    cur.close()

    session = ReadSession(conn, env.id, allowed, row_budget=50)
    out = session.query("SELECT TOP (3) NAME FROM PMPERMITTYPE ORDER BY NAME")
    check("an allowlisted SELECT through ReadSession", out["row_count"] == 3 and conn is session.conn,
          f"{out['row_count']} rows, budget left {out['budget_remaining']}")
    masked = session.query("SELECT TOP (2) NAME, LASTCHANGEDBY FROM CAFEE")
    check("masked column comes back masked", masked["masked_columns"] == ["LASTCHANGEDBY"]
          and all(r[1] == "<masked>" for r in masked["rows"]))
    for sql in ("SELECT TOP (1) NAME FROM SETTINGS", "SELECT TOP (1) NAME FROM energov_prod.dbo.PMPERMITTYPE"):
        try:
            session.query(sql)
            check(f"refused: {sql}", False)
        except Exception as exc:  # noqa: BLE001
            check(f"refused: {sql}", True, type(exc).__name__)
    cur = conn.cursor()
    cur.execute("SELECT @@TRANCOUNT;")
    check("no transaction left open", cur.fetchone()[0] == 0)
    conn.close()

    width = max(len(r[0]) for r in results)
    for name, ok, note in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}  {note}")
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
