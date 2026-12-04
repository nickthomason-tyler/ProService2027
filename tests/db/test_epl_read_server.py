"""R1: the epl-read MCP server. Every check a hook performs on its tools is also enforced here, so these
tests call the server directly with no hooks at all (D20)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

import anyio
import pytest
import yaml
from epl_delivery.db import library
from epl_delivery.read import server as read_server
from epl_delivery.read.server import TOOL_NAMES, build_server
from fake_db import FakeConnection
from mcp.client.client import Client

TYLER_NAME = re.compile(
    r"^tyl_[a-z0-9]{1,5}_[a-z0-9]+(_[a-z0-9]+)*_"
    r"(get|create|update|delete|search|export|refresh|sync|calculate|submit|approve|void)$"
)
CLAUDE_PREFIX = "mcp__plugin_epl-delivery_epl-read__"
ENV = ('export SQLCMD_SERVER="db.example.com"\nexport SQLCMD_PORT=1433\nexport SQLCMD_DATABASE="energov_prod"\n'
       'export SQLCMD_USER="svc_reader"\nexport SQLCMD_PASSWORD="pw-1234"\n')


class Connector:
    def __init__(self) -> None:
        self.connections: list[FakeConnection] = []
        self.prepare = lambda conn: None

    def __call__(self, env, creds) -> FakeConnection:
        assert env.id == "echo-sandbox" and creds.user == "svc_reader"
        conn = FakeConnection()
        self.prepare(conn)
        self.connections.append(conn)
        return conn


@pytest.fixture
def world(tmp_path: Path) -> dict[str, Any]:
    (tmp_path / "sandbox.env").write_text(ENV)
    reg = tmp_path / "environments.yaml"
    reg.write_text(yaml.safe_dump({"environments": [{
        "id": "echo-sandbox", "system": "epl", "kind": "sandbox", "server": "db.example.com,1433",
        "database": "energov_prod", "env_file": "sandbox.env", "allow_draft_scripts": True,
        "fingerprint": {"database": "energov_prod", "application_url": "https://epl.example.com/",
                        "server_build": "2026.1.1.17"},
        "scope_confirmed": True, "registered_by": "Lead", "registered_on": "2026-12-02"}]}))
    record = tmp_path / "clients" / "example" / "record"
    record.mkdir(parents=True)
    (record / "client.json").write_text(json.dumps({"client_id": "example", "environment_id": "echo-sandbox"}))
    return {"record": record, "registry": reg, "connect": Connector(), "tmp": tmp_path}


def _server(world: dict[str, Any], **over: Any):
    kwargs = dict(record=world["record"], registry_path=world["registry"], connect=world["connect"])
    kwargs.update(over)
    return build_server(**kwargs)


def _call(server, tool: str, args: dict[str, Any] | None = None) -> tuple[bool, Any]:
    async def go() -> tuple[bool, Any]:
        async with Client(server) as client:
            result = await client.call_tool(tool, args or {})
            text = result.content[0].text if result.content else ""
            try:
                return result.is_error, json.loads(text)
            except json.JSONDecodeError:
                return result.is_error, text

    return anyio.run(go)


def _calls(server, calls: list[tuple[str, dict[str, Any]]]) -> list[tuple[bool, Any]]:
    async def go() -> list[tuple[bool, Any]]:
        out = []
        async with Client(server) as client:
            for tool, args in calls:
                result = await client.call_tool(tool, args)
                text = result.content[0].text if result.content else ""
                try:
                    out.append((result.is_error, json.loads(text)))
                except json.JSONDecodeError:
                    out.append((result.is_error, text))
        return out

    return anyio.run(go)


def _tools(server) -> list[Any]:
    async def go() -> list[Any]:
        async with Client(server) as client:
            return (await client.list_tools()).tools

    return anyio.run(go)


def _log(world: dict[str, Any]) -> list[dict[str, Any]]:
    path = world["record"] / "audit" / "epl-read.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


# --- the tool list ----------------------------------------------------------------------------------

def test_the_server_lists_exactly_the_epl_read_tools(world: dict[str, Any]) -> None:
    tools = _tools(_server(world))
    assert {t.name for t in tools} == set(TOOL_NAMES)
    for tool in tools:
        assert TYLER_NAME.match(tool.name) and len(tool.name) <= 50, tool.name
        assert len(CLAUDE_PREFIX + tool.name) <= 64, tool.name
        assert "Side effects" in tool.description, tool.name
        assert tool.annotations.read_only_hint is True
        assert "ctx" not in json.dumps(tool.input_schema), tool.name


# --- binding, registry and fingerprint ---------------------------------------------------------------

def test_without_a_record_every_tool_refuses(world: dict[str, Any]) -> None:
    server = build_server(None)
    for tool in TOOL_NAMES:
        is_error, text = _call(server, tool, {"sql": "SELECT 1", "query_id": "epl-release", "table": "CAFEE",
                                   "kind": "fee_template", "key": "x"})
        assert is_error and "[record]" in text, tool


def test_an_unbound_record_says_how_to_bind_it(world: dict[str, Any]) -> None:
    (world["record"] / "client.json").unlink()
    is_error, text = _call(_server(world), "tyl_epl_db_environment_get")
    assert is_error and "[record]" in text and "epl client init" in text


def test_an_environment_missing_from_the_registry_is_refused(world: dict[str, Any]) -> None:
    (world["record"] / "client.json").write_text(json.dumps({"environment_id": "client-prod"}))
    is_error, text = _call(_server(world), "tyl_epl_db_query_search", {"sql": "SELECT NAME FROM CAFEE"})
    assert is_error and "[registry]" in text and "client-prod" in text
    assert world["connect"].connections == []


def test_a_fingerprint_mismatch_refuses_before_anything_runs(world: dict[str, Any]) -> None:
    def other(conn: FakeConnection) -> None:
        conn.fingerprint = ("energov_prod", "https://prod.example.com/", "2026.1.1.17", "svc_reader")

    world["connect"].prepare = other
    is_error, text = _call(_server(world), "tyl_epl_db_query_search", {"sql": "SELECT NAME FROM CAFEE"})
    assert is_error and "[fingerprint]" in text and "application_url" in text
    assert "prod.example.com" not in text
    conn = world["connect"].connections[0]
    assert conn.closed and conn.user_sql() == [] and len(conn.executed) == 1
    # The Phase 3 write hook reads this line (guard/write.py) to refuse a write to an environment that failed its check.
    (line,) = [json.loads(x) for x in (world["record"] / "audit" / "epl-read.jsonl").read_text().splitlines()]
    assert (line["environment_id"], line["outcome"], line["tag"]) == ("echo-sandbox", "refused", "fingerprint")


def test_an_env_file_pointing_elsewhere_is_refused(world: dict[str, Any]) -> None:
    (world["tmp"] / "sandbox.env").write_text(ENV.replace("db.example.com", "other.example.com"))
    is_error, text = _call(_server(world), "tyl_epl_db_environment_get")
    assert is_error and "[connection]" in text and world["connect"].connections == []


def test_environment_get_shows_the_binding_without_server_names(world: dict[str, Any]) -> None:
    is_error, out = _call(_server(world), "tyl_epl_db_environment_get")
    assert not is_error
    assert (out["environment_id"], out["kind"], out["fingerprint_matched"]) == ("echo-sandbox", "sandbox", True)
    assert "example.com" not in json.dumps(out) and "svc_reader" not in json.dumps(out)


# --- the twins of the hook checks ---------------------------------------------------------------------

@pytest.mark.parametrize("sql", [
    "DELETE FROM PMPERMITTYPE",
    "INSERT INTO CAFEE (NAME) VALUES ('x')",
    "UPDATE CAFEE SET NAME = 'x'",
    "DROP TABLE CAFEE",
    "SELECT 1; SELECT 2",
    "SELECT NAME FROM energov_prod.dbo.PMPERMITTYPE",
    "SELECT NAME, STRINGVALUE FROM SETTINGS",
])
def test_the_server_refuses_what_the_hook_refuses_with_no_hook_present(world: dict[str, Any], sql: str) -> None:
    is_error, text = _call(_server(world), "tyl_epl_db_query_search", {"sql": sql})
    assert is_error and "[read]" in text
    assert all(c.user_sql() == [] for c in world["connect"].connections)


@pytest.mark.parametrize("query_id", ["../etc/passwd", "Permit-Type-List", "x" * 70, ""])
def test_a_malformed_query_id_is_refused(world: dict[str, Any], query_id: str) -> None:
    is_error, text = _call(_server(world), "tyl_epl_db_named_query_get", {"query_id": query_id})
    assert is_error and "[read]" in text


# --- reads ------------------------------------------------------------------------------------------

def test_a_select_returns_rows_and_an_audit_object(world: dict[str, Any]) -> None:
    def rows(conn: FakeConnection) -> None:
        conn.results["SELECT TOP 2 NAME FROM PMPERMITTYPE"] = [(["NAME"], [("Fence",), ("Pool",)])]

    world["connect"].prepare = rows
    is_error, out = _call(_server(world), "tyl_epl_db_query_search", {"sql": "SELECT TOP 2 NAME FROM PMPERMITTYPE"})
    assert not is_error and out["rows"] == [["Fence"], ["Pool"]]
    assert out["audit"]["environment_id"] == "echo-sandbox" and out["audit"]["row_count"] == 2
    assert world["connect"].connections[0].trancount == 0


def test_the_server_log_has_login_inputs_and_a_result_hash_but_no_rows(world: dict[str, Any]) -> None:
    def rows(conn: FakeConnection) -> None:
        conn.results["SELECT NAME FROM CAFEE"] = [(["NAME"], [("Distinctive Fee Name",)])]

    world["connect"].prepare = rows
    _, out = _call(_server(world), "tyl_epl_db_query_search", {"sql": "SELECT NAME FROM CAFEE"})
    line = _log(world)[-1]
    assert line["login"] == "svc_reader" and line["environment_id"] == "echo-sandbox"
    assert line["inputs"]["sql"] == "SELECT NAME FROM CAFEE" and line["row_count"] == 1
    assert line["correlation_id"] == out["audit"]["correlation_id"] and len(line["result_sha256"]) == 64
    assert "Distinctive Fee Name" not in json.dumps(line)


def test_refusals_are_logged_too(world: dict[str, Any]) -> None:
    _call(_server(world), "tyl_epl_db_query_search", {"sql": "DELETE FROM CAFEE"})
    assert _log(world)[-1]["outcome"] == "refused"


def test_one_connection_and_one_fingerprint_check_serve_the_session(world: dict[str, Any]) -> None:
    server = _server(world)
    _calls(server, [("tyl_epl_db_query_search", {"sql": "SELECT NAME FROM CAFEE"}),
                    ("tyl_epl_db_query_search", {"sql": "SELECT NAME FROM PMPERMITTYPE"})])
    assert len(world["connect"].connections) == 1


def test_a_database_error_is_scrubbed_and_the_next_call_reconnects_and_rechecks(world: dict[str, Any]) -> None:
    def fail_first(conn: FakeConnection) -> None:
        if len(world["connect"].connections) == 0:
            conn.fail_on = "FROM CAFEE"

    world["connect"].prepare = fail_first
    server = _server(world)

    class Boom(Exception):
        pass

    results = _calls(server, [("tyl_epl_db_query_search", {"sql": "SELECT NAME FROM CAFEE"}),
                              ("tyl_epl_db_query_search", {"sql": "SELECT NAME FROM CAFEE"})])
    assert results[0][0] and "[database]" in results[0][1]
    assert not results[1][0]
    assert len(world["connect"].connections) == 2
    assert all("ENERGOVENTERPRISESERVERBUILD" in c.executed[0][0].upper() for c in world["connect"].connections)


def test_database_errors_never_show_the_server_or_login(world: dict[str, Any]) -> None:
    class Leaky(FakeConnection):
        def cursor(self):
            cur = super().cursor()
            original = cur.execute

            def execute(sql, params=None):
                if "FROM CAFEE" in sql:
                    raise RuntimeError("Login failed for user 'svc_reader' on db.example.com")
                return original(sql, params)

            cur.execute = execute
            return cur

    world["connect"] = lambda env, creds: Leaky()
    is_error, text = _call(_server(world), "tyl_epl_db_query_search", {"sql": "SELECT NAME FROM CAFEE"})
    assert is_error and "svc_reader" not in text and "db.example.com" not in text and "<redacted>" in text


def test_the_row_budget_survives_a_reconnect(world: dict[str, Any]) -> None:
    reg = yaml.safe_load(world["registry"].read_text())
    reg["environments"][0]["row_budget"] = 3
    world["registry"].write_text(yaml.safe_dump(reg))

    def prepare(conn: FakeConnection) -> None:
        conn.default_result = [(["n"], [(1,), (2,)])]
        if len(world["connect"].connections) == 0:
            conn.fail_on = "FROM PMPERMITWORKCLASS"

    world["connect"].prepare = prepare
    results = _calls(_server(world), [
        ("tyl_epl_db_query_search", {"sql": "SELECT NAME FROM CAFEE"}),
        ("tyl_epl_db_query_search", {"sql": "SELECT NAME FROM PMPERMITWORKCLASS"}),
        ("tyl_epl_db_query_search", {"sql": "SELECT NAME FROM PMPERMITTYPE"}),
        ("tyl_epl_db_query_search", {"sql": "SELECT NAME FROM PMPERMITTYPE"}),
    ])
    assert [r[0] for r in results] == [False, True, False, True]
    assert results[2][1]["budget_remaining"] == 0 and "budget" in results[3][1]


def test_named_queries_are_listed_and_run_with_bound_parameters(world: dict[str, Any]) -> None:
    server = _server(world)
    (_, listing), (is_error, out) = _calls(server, [
        ("tyl_epl_db_named_query_search", {}),
        ("tyl_epl_db_named_query_get", {"query_id": "permit-type-list", "parameters": {"NameLike": "F%"}}),
    ])
    assert "permit-type-list" in {q["id"] for q in listing["queries"]}
    assert not is_error and out["query_id"] == "permit-type-list"
    sent = [(s, p) for s, p in world["connect"].connections[0].executed if "PMPERMITTYPE" in s]
    assert sent[-1][0].startswith("DECLARE @NameLike nvarchar(4000) = %s;") and sent[-1][1] == ("F%",)


def test_a_named_query_whose_file_changed_is_refused(world: dict[str, Any]) -> None:
    root = world["tmp"] / "queries"
    shutil.copytree(library.DEFAULT_ROOT, root)
    with open(root / "epl-release.sql", "a") as fh:
        fh.write("SELECT STRINGVALUE FROM SETTINGS;\n")
    is_error, text = _call(_server(world, library_root=root), "tyl_epl_db_named_query_get", {"query_id": "epl-release"})
    assert is_error and "[read]" in text and "hash" in text
    assert all(c.user_sql() == [] for c in world["connect"].connections)
    assert hashlib.sha256((root / "epl-release.sql").read_bytes()).hexdigest() != hashlib.sha256(
        (library.DEFAULT_ROOT / "epl-release.sql").read_bytes()).hexdigest()


def test_table_get_describes_columns(world: dict[str, Any]) -> None:
    def columns(conn: FakeConnection) -> None:
        conn.columns["CAFEE"] = [("NAME", "nvarchar", 50, "NO")]

    world["connect"].prepare = columns
    is_error, out = _call(_server(world), "tyl_epl_db_table_get", {"table": "CAFEE"})
    assert not is_error and out["columns"][0]["name"] == "NAME" and out["ad_hoc_allowed"] is True


def test_the_server_never_runs_as_a_person(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EPL_ROLE", "person")
    assert read_server.main([]) == 2


def test_concurrent_calls_never_share_the_connection_at_the_same_time(world: dict[str, Any]) -> None:
    # Found live in R1: an agent sent two epl-read calls in parallel, the server ran them in two threads on
    # one connection, and the driver (FreeTDS) took the process down. Calls must use the connection one at
    # a time.
    import threading
    import time

    class Exclusive(FakeConnection):
        def __init__(self) -> None:
            super().__init__()
            self.busy = threading.Lock()
            self.overlaps = 0

        def cursor(self):
            cur = super().cursor()
            original = cur.execute

            def execute(sql, params=None):
                if not self.busy.acquire(blocking=False):
                    self.overlaps += 1
                    raise RuntimeError("two threads used the connection at once")
                try:
                    time.sleep(0.02)
                    return original(sql, params)
                finally:
                    self.busy.release()

            cur.execute = execute
            return cur

    conns: list[Exclusive] = []

    def connect(env, creds) -> Exclusive:
        conns.append(Exclusive())
        return conns[-1]

    server = _server(world, connect=connect)

    async def go() -> list[bool]:
        async with Client(server) as client:
            await client.call_tool("tyl_epl_db_environment_get", {})
            results: list[bool] = []

            async def one(sql: str) -> None:
                results.append((await client.call_tool("tyl_epl_db_query_search", {"sql": sql})).is_error)

            async with anyio.create_task_group() as tg:
                for sql in ("SELECT NAME FROM CAFEE", "SELECT NAME FROM PMPERMITTYPE", "SELECT NAME FROM CAFEE"):
                    tg.start_soon(one, sql)
            return results

    results = anyio.run(go)
    assert results == [False, False, False]
    assert len(conns) == 1 and conns[0].overlaps == 0


# --- Phase 4: get_object_state ----------------------------------------------------------------------

def test_object_get_returns_the_fee_template_in_spec_shape_through_the_pinned_query(world: dict[str, Any]) -> None:
    columns = ["TemplateId", "TemplateName", "FeeOrder", "FeeName", "LibraryFee", "Hidden", "Online"]

    def rows(conn: FakeConnection) -> None:
        conn.answer = lambda sql: (columns, [("T-1", "Fence Permit", 1, "Fence Permit Fee", "Fence Permit Fee", 0, 1)])

    world["connect"].prepare = rows
    is_error, out = _call(_server(world), "tyl_epl_db_object_get", {"kind": "fee_template", "key": "Fence Permit"})
    assert not is_error and out["found"] is True and out["kind"] == "fee_template"
    assert out["objects"][0]["attributes"] == {"name": "Fence Permit"}
    assert out["objects"][0]["fees"][0]["library_fee_existing"] == "Fence Permit Fee"
    sent = [(s, p) for s, p in world["connect"].connections[0].executed if "CAFEETEMPLATE" in s]
    assert sent[-1][0].startswith("DECLARE @Key nvarchar(4000) = %s;") and sent[-1][1] == ("Fence Permit",)
    assert world["connect"].connections[0].trancount == 0


def test_object_get_refuses_an_unknown_kind_before_any_read(world: dict[str, Any]) -> None:
    is_error, text = _call(_server(world), "tyl_epl_db_object_get", {"kind": "inspection_type", "key": "x"})
    assert is_error and "fee_template" in text
    assert all(c.user_sql() == [] for c in world["connect"].connections)
