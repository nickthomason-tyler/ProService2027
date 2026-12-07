"""Phase 4: the `epl-config` server, offline.

A real client record with an approved spec, a real registry file and `.env`, the shipped catalog, and an in-memory
database standing in for EPL. It checks that the server repeats the hook checks, builds values from the item, runs
the engine, writes the change log only after a commit, and never lets an agent supply a value.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

import anyio
import pytest
import yaml
from epl_delivery.config import server as config_server
from epl_delivery.spec.store import FileSpecStore, Role
from fake_write_db import FakeWriteDb, ScriptError
from mcp import Client

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests" / "fixtures" / "fence" / "items.json"
ACTIONS = "get|create|update|delete|search|export|refresh|sync|calculate|submit|approve|void"
TYLER_NAME = re.compile(rf"^tyl_epl_[a-z]+_[a-z_]+_({ACTIONS})$")
CREATE, VOID = config_server.TOOL_NAMES
ITEM = "ft-fence-sample-fees"
AUTHOR = str(uuid.UUID(int=0xB2))
LIBRARY = {"fee-fence-sample-permit": "Library Permit Fee", "fee-fence-sample-plan-review": "Library Plan Review",
           "fee-fence-sample-technology": "Library Technology"}


class Connector:
    def __init__(self, db: FakeWriteDb) -> None:
        self.db, self.calls = db, 0

    def __call__(self, env: Any, creds: Any) -> FakeWriteDb:
        self.calls += 1
        return self.db


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    return make_world(tmp_path, monkeypatch, LIBRARY)


def make_world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, library: dict[str, str]) -> dict[str, Any]:
    for var in ("EPL_SPEC_VERSION", "EPL_ROLE", "EPL_CLIENT_RECORD"):
        monkeypatch.delenv(var, raising=False)
    record = tmp_path / "record"
    items = json.loads(FIXTURE.read_text())
    for item in items:
        item["attributes"].pop("library_fee_name", None)  # these tests name existing library fees, or none
        if item["id"] in library:
            item["attributes"]["library_fee_existing"] = library[item["id"]]
    person = FileSpecStore(record, Role.person)
    for item in items:
        person.propose_item(item)
    for owner in ("tyler", "client"):
        ids = [i.id for i in person.list_items() if i.owner.value == owner and i.status.value == "proposed"]
        if ids:
            person.confirm(ids, as_owner=owner, by="Test Person")
    person.approve(by="Test Person")
    (record / "client.json").write_text(json.dumps({
        "client_id": "test-client", "environment_id": "echo-sandbox", "environment_kind": "sandbox",
        "output_root": "clients/test-client/out"}))
    env_file = tmp_path / "sandbox.env"
    env_file.write_text('export SQLCMD_USER="svc_writer"\nexport SQLCMD_PASSWORD="pw-1234"\n'
                        'export SQLCMD_TRUST_SERVER_CERTIFICATE=true\n')
    reg = tmp_path / "environments.yaml"
    entry = {"id": "echo-sandbox", "system": "epl", "kind": "sandbox", "server": "db.example.com,1433",
             "database": "energov_prod", "env_file": str(env_file), "allow_draft_scripts": True,
             "fingerprint": {"database": "energov_prod", "application_url": "https://epl.example.com/",
                             "server_build": "2026.1.1.17"},
             "scope_confirmed": True, "registered_by": "Lead", "registered_on": "2026-12-04",
             "changed_by_login": "epl.delivery"}
    reg.write_text(yaml.safe_dump({"environments": [entry]}))
    reg.chmod(0o644)
    db = FakeWriteDb()
    db.users = [(AUTHOR, "epl.delivery")]
    return {"record": record, "registry": reg, "db": db, "connect": Connector(db), "tmp": tmp_path, "entry": entry}


def server(world: dict[str, Any], role: str = "configuration") -> Any:
    return config_server.build_server(world["record"], role, world["registry"], world["connect"])


def call(srv: Any, tool: str, args: dict[str, Any]) -> tuple[bool, Any]:
    async def go() -> tuple[bool, Any]:
        async with Client(srv) as client:
            result = await client.call_tool(tool, args)
            text = result.content[0].text
            try:
                return result.is_error, json.loads(text)
            except ValueError:
                return result.is_error, text

    return anyio.run(go)


def create_args(**over: Any) -> dict[str, Any]:
    return {"environment_id": "echo-sandbox", "spec_item_id": ITEM, "spec_version": 1, **over}


def audit(world: dict[str, Any]) -> list[dict[str, Any]]:
    path = world["record"] / "audit" / "epl-config.jsonl"
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def changes(world: dict[str, Any]) -> list[dict[str, Any]]:
    path = world["record"] / "change-log.jsonl"
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


# --- the tool list ---------------------------------------------------------------------------

def test_the_server_lists_exactly_the_two_write_tools_and_none_takes_a_value() -> None:
    async def go() -> list[Any]:
        async with Client(config_server.build_server(None, "configuration")) as client:
            return (await client.list_tools()).tools

    tools = anyio.run(go)
    assert {t.name for t in tools} == set(config_server.TOOL_NAMES)
    for tool in tools:
        assert TYLER_NAME.match(tool.name) and len(tool.name) <= 50, tool.name
        assert "Side effects" in tool.description and tool.annotations.read_only_hint is False
        names = set(tool.input_schema["properties"])
        assert names <= {"environment_id", "spec_item_id", "spec_version", "change_set_id"}, names
    create = next(t for t in tools if t.name == CREATE)
    assert set(create.input_schema["required"]) == {"environment_id", "spec_item_id", "spec_version"}


# --- a good create ---------------------------------------------------------------------------

def test_create_builds_the_values_from_the_item_runs_the_script_and_logs_after_the_commit(world) -> None:
    is_error, out = call(server(world), CREATE, create_args())
    assert not is_error and out["committed"] is True and out["logged"] is True
    assert (out["rows_expected"], out["rows_changed"]) == (7, 7)
    db = world["db"]
    assert (db.count("CAFEETEMPLATE"), db.count("CACONDITIONGROUP"), db.count("CAFEETEMPLATEFEE")) == (1, 3, 3)
    (entry,) = changes(world)
    assert entry["change_set_id"] == out["change_set_id"] and entry["tool"] == CREATE
    assert (entry["script_id"], entry["script_version"], entry["environment"]) == ("fee-template-create", "1",
                                                                                    "echo-sandbox")
    assert entry["parameters"]["Name"] == "Fence (Sample) Fees" and entry["parameters"]["ChangedBy"] == AUTHOR
    assert entry["before_snapshot"]["CAFEETEMPLATE"]["count"] == 0
    assert entry["after_snapshot"]["CAFEETEMPLATE"]["count"] == 1
    assert entry["rows_expected"] == entry["rows_changed"] == 7
    (line,) = audit(world)
    assert (line["tool"], line["outcome"], line["committed"]) == (CREATE, "ok", True)
    assert "rows" not in json.dumps(line).lower().replace("rows_", "")


def test_a_write_to_a_fresh_environment_logs_nothing_when_the_item_is_denied(world) -> None:
    is_error, text = call(server(world), CREATE, create_args(spec_item_id="ft-not-there"))
    assert is_error and "[denied]" in text and world["connect"].calls == 0 and changes(world) == []


# --- the hook checks, repeated (D20) ---------------------------------------------------------

@pytest.mark.parametrize(("role", "text"), [("validation", "validation"), ("observer", "observer"),
                                            ("assess_define", "assess_define")])
def test_only_a_configuration_session_may_write(world, role: str, text: str) -> None:
    is_error, out = call(server(world, role), CREATE, create_args())
    assert is_error and "[denied]" in out and text in out
    assert world["connect"].calls == 0 and world["db"].log == [] and changes(world) == []


@pytest.mark.parametrize(("args", "text"), [
    (create_args(environment_id="other-env"), "not the environment this client record is bound to"),
    (create_args(spec_version=2), "not an approved version"),
])
def test_the_target_and_the_approved_item_are_checked_again_inside_the_server(world, args, text) -> None:
    is_error, out = call(server(world), CREATE, args)
    assert is_error and "[denied]" in out
    assert world["connect"].calls == 0 and world["db"].log == []


def test_an_approved_item_of_a_kind_with_no_operation_is_refused_by_the_builder(world) -> None:
    is_error, out = call(server(world), CREATE, create_args(spec_item_id="wc-fence-sample-residential"))
    assert is_error and "[build]" in out and "no catalog operation builds a work_class" in out
    assert world["db"].scripts == [] and changes(world) == []


def test_an_item_changed_after_approval_is_refused(world) -> None:
    folder = world["record"] / "spec" / "versions" / "1" / "items"
    path = next(folder.glob("*.json"))
    path.chmod(0o644)
    path.write_text(path.read_text().replace('"high"', '"low"', 1) + " ")
    is_error, out = call(server(world), CREATE, create_args())
    assert is_error and "content hash" in out and world["connect"].calls == 0


def test_a_production_kind_environment_is_refused(world) -> None:
    client = json.loads((world["record"] / "client.json").read_text())
    (world["record"] / "client.json").write_text(json.dumps({**client, "environment_kind": "production"}))
    is_error, out = call(server(world), CREATE, create_args())
    assert is_error and "production" in out and world["connect"].calls == 0


# --- what the server adds: registry, fingerprint, author, catalog ----------------------------

def test_an_unregistered_environment_is_refused_before_any_connection(world) -> None:
    world["registry"].write_text(yaml.safe_dump({"environments": []}))
    is_error, out = call(server(world), CREATE, create_args())
    assert is_error and "[registry]" in out and world["connect"].calls == 0


def test_a_fingerprint_mismatch_refuses_and_is_recorded_for_the_hook(world) -> None:
    world["db"].fingerprint = ("energov_prod", "https://epl.example.com/", "2027.0.0.1", "svc_writer")
    is_error, out = call(server(world), CREATE, create_args())
    assert is_error and "[fingerprint]" in out and "server_build" in out and "2027" not in out
    assert world["db"].scripts == [] and world["db"].closed
    (line,) = audit(world)
    assert (line["outcome"], line["tag"], line["environment_id"]) == ("refused", "fingerprint", "echo-sandbox")


def test_an_environment_without_a_changed_by_login_is_refused_with_the_fix(world) -> None:
    world["entry"].pop("changed_by_login")
    world["registry"].write_text(yaml.safe_dump({"environments": [world["entry"]]}))
    is_error, out = call(server(world), CREATE, create_args())
    assert is_error and "[author]" in out and "changed_by_login" in out
    assert world["db"].scripts == [] and changes(world) == []


def test_a_draft_script_is_refused_where_the_environment_does_not_allow_drafts(world) -> None:
    world["entry"]["allow_draft_scripts"] = False
    world["entry"]["kind"] = "test"
    world["registry"].write_text(yaml.safe_dump({"environments": [world["entry"]]}))
    client = json.loads((world["record"] / "client.json").read_text())
    (world["record"] / "client.json").write_text(json.dumps({**client, "environment_kind": "test"}))
    is_error, out = call(server(world), CREATE, create_args())
    assert is_error and "[catalog]" in out and "draft" in out
    assert world["db"].scripts == [] and changes(world) == []


def test_a_fee_without_a_library_fee_is_refused_by_the_builder(tmp_path, monkeypatch) -> None:
    world = make_world(tmp_path, monkeypatch, {k: v for k, v in LIBRARY.items() if k != "fee-fence-sample-plan-review"})
    is_error, out = call(server(world), CREATE, create_args())
    assert is_error and "[build]" in out and "fee-fence-sample-plan-review" in out and "library_fee_existing" in out
    assert world["db"].scripts == [] and changes(world) == []


# --- results the agent must not treat as done ------------------------------------------------

def _extra_row(db: FakeWriteDb, sql: str, params: tuple) -> None:
    from fake_write_db import fee_template_effect

    fee_template_effect(db, sql, params)
    db.tables["CAFEETEMPLATEFEE"].append({"CAFEETEMPLATEFEEID": "stray", "CAFEETEMPLATEID": "stray"})


def test_a_forced_row_mismatch_rolls_back_and_leaves_no_change_log_entry(world) -> None:
    world["db"].effect = _extra_row
    is_error, out = call(server(world), CREATE, create_args())
    assert not is_error and out["committed"] is False and out["rolled_back"] is True
    assert (out["rows_expected"], out["rows_changed"]) == (7, 0)
    assert any("CAFEETEMPLATEFEE" in d for d in out["difference"])
    assert world["db"].count("CAFEETEMPLATE") == 0 and world["db"].commits == 0
    assert changes(world) == []
    (line,) = audit(world)
    assert (line["outcome"], line["committed"]) == ("rolled_back", False)


def test_a_failing_guard_says_why_and_leaves_no_change_log_entry(world) -> None:
    def guard(db: FakeWriteDb, sql: str, params: tuple) -> None:
        raise ScriptError(52803, "A library fee named in the list is missing or ambiguous")

    world["db"].effect = guard
    is_error, out = call(server(world), CREATE, create_args())
    assert not is_error and out["committed"] is False and "library fee" in out["message"]
    assert changes(world) == [] and world["db"].commits == 0


def test_a_commit_whose_change_log_entry_fails_says_so_loudly(world, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(self: Any, data: dict[str, Any]) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(FileSpecStore, "log_change", boom)
    is_error, out = call(server(world), CREATE, create_args())
    assert not is_error and out["committed"] is True and out["logged"] is False
    assert "COMMITTED BUT NOT LOGGED" in out["message"] and world["db"].count("CAFEETEMPLATE") == 1


def test_a_driver_error_is_reported_without_the_server_or_the_password(world) -> None:
    def boom(db: FakeWriteDb, sql: str, params: tuple) -> None:
        raise RuntimeError("login failed for svc_writer on db.example.com password pw-1234")

    world["db"].effect = boom
    is_error, out = call(server(world), CREATE, create_args())
    # the engine turns a script error into a refusal naming only the class; nothing it says holds a secret
    assert not is_error and out["committed"] is False
    assert "pw-1234" not in json.dumps(out) and "db.example.com" not in json.dumps(out)


# --- void ------------------------------------------------------------------------------------

def _created(world: dict[str, Any]) -> str:
    _, out = call(server(world), CREATE, create_args())
    return out["change_set_id"]


def test_void_undoes_the_change_set_with_the_stored_values_and_logs_a_second_entry(world) -> None:
    cs = _created(world)
    is_error, out = call(server(world), VOID, {**create_args(), "change_set_id": cs})
    assert not is_error and out["committed"] is True and out["voids"] == cs
    db = world["db"]
    assert (db.count("CAFEETEMPLATE"), db.count("CACONDITIONGROUP"), db.count("CAFEETEMPLATEFEE")) == (0, 0, 0)
    first, second = changes(world)
    assert second["tool"] == VOID and second["parameters"]["voids"] == cs and second["change_set_id"] != cs
    assert second["before_snapshot"]["CAFEETEMPLATE"]["count"] == 1 and second["after_snapshot"][
        "CAFEETEMPLATE"]["count"] == 0
    assert first["change_set_id"] == cs


def test_a_change_set_cannot_be_voided_twice(world) -> None:
    cs = _created(world)
    call(server(world), VOID, {**create_args(), "change_set_id": cs})
    is_error, out = call(server(world), VOID, {**create_args(), "change_set_id": cs})
    assert is_error and "already voided" in out


@pytest.mark.parametrize(("args", "text"), [
    ({"change_set_id": "cs-nope"}, "no change set"),
    ({"change_set_id": "{cs}", "spec_item_id": "ft-fence-sample-commercial-fees"}, "was not made for"),
])
def test_void_refuses_an_unknown_or_foreign_change_set(world, args, text) -> None:
    cs = _created(world)
    merged = {**create_args(), **{k: v.replace("{cs}", cs) if isinstance(v, str) else v for k, v in args.items()}}
    is_error, out = call(server(world), VOID, merged)
    assert is_error and text in out and world["db"].count("CAFEETEMPLATE") == 1


def test_void_refuses_when_something_depends_on_the_object_and_changes_nothing(world) -> None:
    cs = _created(world)

    def blocked(db: FakeWriteDb, sql: str, params: tuple) -> None:
        raise ScriptError(52851, "A work class still uses this fee template")

    world["db"].effect = blocked
    is_error, out = call(server(world), VOID, {**create_args(), "change_set_id": cs})
    assert not is_error and out["committed"] is False and "work class" in out["message"]
    assert world["db"].count("CAFEETEMPLATE") == 1 and len(changes(world)) == 1


def test_void_refuses_when_the_operation_changed_since_the_change_set(world) -> None:
    cs = _created(world)
    path = world["record"] / "change-log.jsonl"
    entry = json.loads(path.read_text())
    entry["script_version"] = "0"
    path.write_text(json.dumps(entry) + "\n")
    is_error, out = call(server(world), VOID, {**create_args(), "change_set_id": cs})
    assert is_error and "[catalog]" in out and "a person decides" in out and world["db"].count("CAFEETEMPLATE") == 1


def test_without_a_record_every_tool_refuses() -> None:
    srv = config_server.build_server(None, "configuration")
    for tool, args in ((CREATE, create_args()), (VOID, {**create_args(), "change_set_id": "x"})):
        is_error, out = call(srv, tool, args)
        assert is_error and "[record]" in out


def test_the_server_never_runs_as_a_person(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EPL_ROLE", "person")
    assert config_server.main([]) == 2
