"""R1 live checks against a registered EPL environment. Opt-in: EPL_LIVE=1, with the environment id in
EPL_LIVE_ENV (default echo-sandbox) and the registry in EPL_REGISTRY or at user level (D28).

These tests read through the real connection layer. One of them (the R1 Done-when line on the test seam)
pushes a write past the lexer and proves the rolled-back transaction leaves the environment unchanged: it
renames one release label on RELEASEHISTORY inside the transaction, sees the change inside it, and after
the rollback compares the table's checksum with the one taken before. It runs only on a sandbox, and only
after checking that RELEASEHISTORY has no triggers.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
import yaml
from epl_delivery.db import allowlist, connection, registry
from epl_delivery.db.reads import ReadRefused, ReadSession
from epl_delivery.read.server import build_server

pytestmark = pytest.mark.skipif(os.environ.get("EPL_LIVE") != "1", reason="live checks run only with EPL_LIVE=1")
ENV_ID = os.environ.get("EPL_LIVE_ENV", "echo-sandbox")


@pytest.fixture(scope="module")
def env() -> tuple[registry.Registry, registry.Environment]:
    reg = registry.load()
    return reg, reg.get(ENV_ID)


@pytest.fixture
def session(env: tuple[registry.Registry, registry.Environment]):
    reg, e = env
    conn = connection.open_connection(e, connection.credentials(e, reg.env_file(e.id)))
    cursor = conn.cursor()
    connection.check_fingerprint(e, cursor)
    cursor.close()
    yield ReadSession(conn, e.id, allowlist.load(), row_budget=200)
    conn.close()


def _scalar(conn, sql: str):
    cursor = conn.cursor()
    try:
        cursor.execute(sql)
        return cursor.fetchone()[0]
    finally:
        cursor.close()


def test_the_fingerprint_matches_and_an_allowlisted_select_returns_rows(session: ReadSession) -> None:
    out = session.query("SELECT TOP (3) NAME FROM PMPERMITTYPE ORDER BY NAME")
    assert out["row_count"] == 3 and _scalar(session.conn, "SELECT @@TRANCOUNT") == 0


def test_settings_and_cross_database_names_are_refused_before_they_run(session: ReadSession) -> None:
    for sql in ("SELECT TOP (1) NAME FROM SETTINGS", "SELECT TOP (1) NAME FROM energov_prod.dbo.PMPERMITTYPE",
                "SELECT TOP (1) name FROM sys.sql_logins"):
        with pytest.raises(ReadRefused):
            session.query(sql)


def test_every_allowlisted_table_exists(session: ReadSession) -> None:
    missing = sorted(t for t in allowlist.load().tables if not _scalar(
        session.conn, f"SELECT COUNT(*) FROM sys.tables WHERE name = N'{t}'"))
    assert missing == []


def test_every_named_query_runs(session: ReadSession) -> None:
    from epl_delivery.db import library

    lib = library.load()
    for query_id, query in lib.queries.items():
        params = {p.name: "Fence" for p in query.parameters if p.default is None}
        sql, values = lib.get(query_id).bind(params)
        assert session.run_named(sql, values, max_rows=20)["result_sets"], query_id


def test_a_write_past_the_lexer_is_rolled_back(env, session: ReadSession) -> None:
    _, e = env
    assert e.kind == "sandbox", "the write seam test runs only on a sandbox"
    conn = session.conn
    assert _scalar(conn, "SELECT COUNT(*) FROM sys.triggers WHERE parent_id = OBJECT_ID(N'dbo.RELEASEHISTORY')") == 0
    checksum = "SELECT CHECKSUM_AGG(BINARY_CHECKSUM(*)) FROM dbo.RELEASEHISTORY"
    marked = "SELECT COUNT(*) FROM dbo.RELEASEHISTORY WHERE VERSIONCHANGEDTO LIKE N'R1~%'"
    before = _scalar(conn, checksum)
    assert _scalar(conn, marked) == 0
    write = (
        "UPDATE dbo.RELEASEHISTORY SET VERSIONCHANGEDTO = N'R1~' + LEFT(VERSIONCHANGEDTO, 20) "
        "WHERE CHANGEDATE = (SELECT MAX(CHANGEDATE) FROM dbo.RELEASEHISTORY); "
        "SELECT COUNT(*) AS changed_inside FROM dbo.RELEASEHISTORY WHERE VERSIONCHANGEDTO LIKE N'R1~%';"
    )
    with pytest.raises(ReadRefused):
        session.query(write)  # the lexer stops it on the normal path
    sets = session._run_rolled_back(write, (), max_rows=5)  # the seam: straight past the lexer
    assert sets[-1]["rows"][0][0] >= 1, "the write ran and was visible inside the transaction"
    assert _scalar(conn, "SELECT @@TRANCOUNT") == 0
    assert _scalar(conn, marked) == 0
    assert _scalar(conn, checksum) == before


def test_a_fingerprint_mismatch_refuses_through_the_server(env, tmp_path: Path) -> None:
    reg, e = env
    data = yaml.safe_load(reg.path.read_text())
    for entry in data["environments"]:
        if entry["id"] == e.id:
            entry["fingerprint"]["server_build"] = "not-this-build"
            entry["env_file"] = str(reg.env_file(e.id))
    wrong = tmp_path / "environments.yaml"
    wrong.write_text(yaml.safe_dump(data))
    wrong.chmod(0o600)
    record = tmp_path / "record"
    record.mkdir()
    (record / "client.json").write_text(json.dumps({"environment_id": e.id}))

    import anyio
    from mcp.client.client import Client

    async def go():
        async with Client(build_server(record, registry_path=wrong)) as client:
            return await client.call_tool("tyl_epl_db_query_search", {"sql": "SELECT TOP (1) NAME FROM PMPERMITTYPE"})

    result = anyio.run(go)
    assert result.is_error and "[fingerprint]" in result.content[0].text and "server_build" in result.content[0].text
