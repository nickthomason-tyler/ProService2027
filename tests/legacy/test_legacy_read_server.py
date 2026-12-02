"""Phase 8b: the legacy-read MCP server runs a legacy adapter as fixed server code and files what it finds:
CSVs and a workbook under the client's out/ folder, the extract in the source ledger, and one proposed
legacy_profile item per legacy record type. Tests use a fake adapter and a fake connection."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anyio
import pytest
import yaml
from epl_delivery.intake import ledger
from epl_delivery.legacy.server import TOOL_NAMES, build_server
from epl_delivery.spec.store import FileSpecStore, Role
from mcp.client.client import Client

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "db"))
from fake_db import FakeConnection  # noqa: E402

TYLER_NAME = re.compile(
    r"^tyl_[a-z0-9]{1,5}_[a-z0-9]+(_[a-z0-9]+)*_"
    r"(get|create|update|delete|search|export|refresh|sync|calculate|submit|approve|void)$"
)
PREFIX = "mcp__plugin_epl-delivery_legacy-read__"
ENV = ('export SQLCMD_SERVER="legacy.example.com"\nexport SQLCMD_DATABASE="cityview_example"\n'
       'export SQLCMD_USER="svc_reader"\nexport SQLCMD_PASSWORD="pw-1234"\nexport SQLCMD_TRUST_SERVER_CERT=true\n')


def _records(count: int = 1520) -> list[dict]:
    return [
        {"code": "BLD-RES", "name": "Residential Building", "catalog_status": "Active", "permit_count": count,
         "first_entered": "2012-03-01 08:00:00.000", "last_entered": "2026-11-30 16:12:44.000",
         "subtypes": [{"code": "NEW", "name": "New", "count": 812}], "work_classes": [], "fees": [],
         "inspections": [], "fields_in_use": [], "issues": []},
        {"code": "(blank)", "name": "Missing permit type code", "catalog_status": "Not in catalog",
         "permit_count": 4, "first_entered": None, "last_entered": None, "subtypes": [], "work_classes": [],
         "fees": [], "inspections": [], "fields_in_use": [],
         "issues": [{"sheet": "Usage Combinations", "issue": "Permit type absent from catalog", "count": 4}]},
    ]


class FakeAdapter:
    """Stands in for epl_delivery.legacy.cityview with the same four functions."""

    def __init__(self, sql: str = "SELECT Code, [Desc] FROM LookupPRTypePermit", count: int = 1520) -> None:
        self.sql, self.count, self.calls = sql, count, []

    def extract(self, run):
        self.calls.append(run(self.sql))
        return SimpleNamespace(files={"1_permit_types.csv": (["Code"], [["BLD-RES"]])},
                               prepared={"control": {"rows": 1, "permits": self.count + 4}, "issues": [["x"]]},
                               count=self.count)

    def write_csvs(self, extract, folder: Path) -> list[Path]:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "1_permit_types.csv"
        path.write_text(f"Code,Count\nBLD-RES,{extract.count}\n")
        return [path]

    def write_workbook(self, extract, path: Path) -> Path:
        path.write_bytes(b"workbook")
        return path

    def profile_records(self, extract) -> list[dict]:
        return _records(extract.count)


class Connector:
    def __init__(self) -> None:
        self.connections: list[FakeConnection] = []
        self.prepare = lambda conn: None

    def __call__(self, env, creds) -> FakeConnection:
        conn = FakeConnection()
        conn.default_result = [(["Code", "Desc"], [("BLD-RES", "Residential Building")])]
        self.prepare(conn)
        self.connections.append(conn)
        return conn


@pytest.fixture
def world(tmp_path: Path) -> dict[str, Any]:
    (tmp_path / "cityview.env").write_text(ENV)
    reg = tmp_path / "environments.yaml"
    reg.write_text(yaml.safe_dump({"environments": [
        {"id": "example-cityview", "system": "legacy_cityview", "kind": "implementation",
         "server": "legacy.example.com,1433", "database": "cityview_example", "env_file": "cityview.env",
         "fingerprint": {"database": "cityview_example", "server_name": "LEGACYSQL01", "marker": "LookupPRTypePermit"},
         "scope_confirmed": True, "registered_by": "Lead", "registered_on": "2026-12-02"},
        {"id": "echo-sandbox", "system": "epl", "kind": "sandbox", "server": "db.example.com,1433",
         "database": "energov_prod", "env_file": "cityview.env", "allow_draft_scripts": True,
         "fingerprint": {"database": "energov_prod", "application_url": "https://epl.example.com/",
                         "server_build": "2026.1.1.17"},
         "scope_confirmed": True, "registered_by": "Lead", "registered_on": "2026-12-02"}]}))
    record = tmp_path / "clients" / "example-county" / "record"
    record.mkdir(parents=True)
    (record / "client.json").write_text(json.dumps({"client_id": "example-county", "environment_id": "echo-sandbox",
                                                     "legacy_environments": ["example-cityview"]}))
    return {"record": record, "registry": reg, "connect": Connector(), "adapter": FakeAdapter(), "tmp": tmp_path}


def _server(world: dict[str, Any], role: str = "intake", **over: Any):
    kwargs = dict(record=world["record"], role=role, registry_path=world["registry"], connect=world["connect"],
                  adapters={"cityview": world["adapter"]}, today=lambda: "2026-12-02")
    kwargs.update(over)
    return build_server(**kwargs)


def _call(server, args: dict[str, Any] | None = None) -> tuple[bool, Any]:
    async def go() -> tuple[bool, Any]:
        async with Client(server) as client:
            result = await client.call_tool("tyl_epl_legacy_config_sync", args or {})
            text = result.content[0].text if result.content else ""
            try:
                return result.is_error, json.loads(text)
            except json.JSONDecodeError:
                return result.is_error, text

    return anyio.run(go)


def _profile(world: dict[str, Any]) -> FileSpecStore:
    return FileSpecStore(world["record"], Role.observer, collection="profile")


def test_the_server_offers_one_tool_with_a_tyler_name_that_fits(world: dict[str, Any]) -> None:
    async def go():
        async with Client(_server(world)) as client:
            return (await client.list_tools()).tools

    tools = anyio.run(go)
    assert [t.name for t in tools] == list(TOOL_NAMES) == ["tyl_epl_legacy_config_sync"]
    tool = tools[0]
    assert TYLER_NAME.match(tool.name) and len(tool.name) <= 50 and len(PREFIX + tool.name) <= 64
    assert "Side effects" in tool.description and tool.annotations.read_only_hint is False
    assert "ctx" not in json.dumps(tool.input_schema)


def test_without_a_record_the_tool_refuses(world: dict[str, Any]) -> None:
    is_error, text = _call(_server(world, record=None))
    assert is_error and "[record]" in text


def test_only_intake_may_run_it(world: dict[str, Any]) -> None:
    is_error, text = _call(_server(world, role="observer"))
    assert is_error and "[role]" in text and world["connect"].connections == []


def test_a_record_without_a_legacy_binding_says_how_to_add_one(world: dict[str, Any]) -> None:
    (world["record"] / "client.json").write_text(json.dumps({"environment_id": "echo-sandbox"}))
    is_error, text = _call(_server(world))
    assert is_error and "[record]" in text and "--legacy" in text


@pytest.mark.parametrize("env_id, tag", [("other-cityview", "[record]"), ("Bad Id", "[record]")])
def test_an_environment_that_is_not_bound_is_refused(world: dict[str, Any], env_id: str, tag: str) -> None:
    is_error, text = _call(_server(world), {"environment_id": env_id})
    assert is_error and tag in text and world["connect"].connections == []


def test_an_epl_environment_is_not_a_legacy_source(world: dict[str, Any]) -> None:
    binding = json.loads((world["record"] / "client.json").read_text())
    binding["legacy_environments"] = ["echo-sandbox"]
    (world["record"] / "client.json").write_text(json.dumps(binding))
    is_error, text = _call(_server(world))
    assert is_error and "[registry]" in text and world["connect"].connections == []


def test_a_fingerprint_mismatch_refuses_before_the_adapter_runs(world: dict[str, Any]) -> None:
    def other(conn: FakeConnection) -> None:
        conn.legacy_fingerprint = ("cityview_example", "OTHERSQL", 1, "svc_reader")

    world["connect"].prepare = other
    is_error, text = _call(_server(world))
    assert is_error and "[fingerprint]" in text and "server_name" in text and "OTHERSQL" not in text
    assert world["adapter"].calls == [] and world["connect"].connections[0].closed


def test_an_unknown_adapter_is_refused(world: dict[str, Any]) -> None:
    is_error, _ = _call(_server(world), {"adapter": "tidemark"})
    assert is_error and world["connect"].connections == []


def test_a_sync_files_outputs_the_extract_and_proposed_items(world: dict[str, Any]) -> None:
    is_error, out = _call(_server(world))
    assert not is_error, out
    folder = world["record"].parent / "out" / "legacy" / "example-cityview" / "2026-12-02"
    assert (folder / "1_permit_types.csv").is_file() and (folder / "cityview-profile.xlsx").is_file()
    row = ledger.get_row(world["record"], out["ledger"]["source_id"])
    assert (row.source_class.value, row.document_type, row.status.value) == ("client_provided", "legacy_extract",
                                                                              "ingested")
    assert "--- 1_permit_types.csv ---" in ledger.read_text(world["record"], row.source_id)
    items = {i.id: i for i in _profile(world).list_items(kind="legacy_profile")}
    assert set(items) == {"legacy-example-cityview-bld-res", "legacy-example-cityview-blank"}
    item = items["legacy-example-cityview-bld-res"]
    assert (item.status.value, item.owner.value, item.evidence.state, item.evidence.refs) == (
        "proposed", "client", "Confirmed", [row.source_id])
    assert item.source.type.value == "legacy" and item.attributes.permit_count == 1520
    assert out["items"] == {"created": 2, "updated": 0, "unchanged": 0}
    assert out["control"] == {"rows": 1, "permits": 1524} and out["issues"] == 1


def test_every_adapter_query_goes_through_the_lexer_and_a_rolled_back_transaction(world: dict[str, Any]) -> None:
    _call(_server(world))
    conn = world["connect"].connections[0]
    assert conn.user_sql() == ["SELECT Code, [Desc] FROM LookupPRTypePermit"] and conn.trancount == 0
    world["adapter"] = FakeAdapter(sql="DELETE FROM LookupPRTypePermit")
    is_error, text = _call(_server(world))
    assert is_error and "[read]" in text
    assert world["connect"].connections[-1].user_sql() == []


def test_running_again_on_unchanged_data_changes_nothing(world: dict[str, Any]) -> None:
    _call(_server(world))
    FileSpecStore(world["record"], Role.person, collection="profile").confirm(
        ["legacy-example-cityview-bld-res"], as_owner="client", by="Client SME")
    is_error, out = _call(_server(world))
    assert not is_error and out["ledger"]["added"] is False
    assert out["items"] == {"created": 0, "updated": 0, "unchanged": 2}
    assert _profile(world).get_item("legacy-example-cityview-bld-res").status.value == "confirmed"


def test_changed_data_adds_a_ledger_row_and_returns_the_item_to_proposed(world: dict[str, Any]) -> None:
    _, first = _call(_server(world))
    FileSpecStore(world["record"], Role.person, collection="profile").confirm(
        ["legacy-example-cityview-bld-res"], as_owner="client", by="Client SME")
    world["adapter"] = FakeAdapter(count=1600)
    _, second = _call(_server(world))
    assert second["ledger"]["added"] is True and second["ledger"]["source_id"] != first["ledger"]["source_id"]
    item = _profile(world).get_item("legacy-example-cityview-bld-res")
    assert item.status.value == "proposed" and item.attributes.permit_count == 1600
    assert item.evidence.refs == [second["ledger"]["source_id"]]


def test_the_server_log_records_the_login_but_the_result_never_shows_it(world: dict[str, Any]) -> None:
    _, out = _call(_server(world))
    assert "svc_reader" not in json.dumps(out) and "legacy.example.com" not in json.dumps(out)
    line = json.loads((world["record"] / "audit" / "legacy-read.jsonl").read_text().splitlines()[-1])
    assert line["login"] == "svc_reader" and line["environment_id"] == "example-cityview"
    assert line["outcome"] == "ok" and line["correlation_id"] == out["audit"]["correlation_id"]


def test_the_real_cityview_adapter_runs_end_to_end_through_the_server(world: dict[str, Any]) -> None:
    # The synthetic CityView database from the adapter's golden test, served through a fake connection, so
    # every adapter query passes the server's lexer and rolled-back transaction.
    import csv

    from epl_delivery.legacy import cityview
    from test_cityview_adapter import FakeCityView, load_results

    fake = FakeCityView(load_results())

    def prepare(conn: FakeConnection) -> None:
        conn.answer = fake

    world["connect"].prepare = prepare
    is_error, out = _call(_server(world, adapters=None))
    assert not is_error, out
    conn = world["connect"].connections[0]
    sent = set(fake.sent)
    assert [s for s, _ in conn.executed if s in sent] == fake.sent and conn.trancount == 0
    assert conn.rollbacks == len(fake.sent)  # one rolled-back transaction per adapter read
    folder = world["record"].parent / "out" / "legacy" / "example-cityview" / "2026-12-02"
    expected = Path(__file__).resolve().parents[1] / "fixtures" / "cityview" / "expected"
    for name, _, _ in cityview.FILES:
        with (folder / name).open(encoding="utf-8-sig", newline="") as a, \
                (expected / name).open(encoding="utf-8-sig", newline="") as b:
            assert list(csv.reader(a)) == list(csv.reader(b)), name
    golden = json.loads((expected / "profile_records.json").read_text())
    items = _profile(world).list_items(kind="legacy_profile")
    assert len(items) == len(golden) == out["record_types"] == out["items"]["created"]
    assert {i.attributes.record_type_code for i in items} == {r["code"] for r in golden}
    assert out["control"] == cityview.extract(FakeCityView(load_results())).prepared["control"]
    text = ledger.read_text(world["record"], out["ledger"]["source_id"])
    assert all(f"--- {name} ---" in text for name, _, _ in cityview.FILES)


def test_rows_returned_in_another_order_are_the_same_extract(world: dict[str, Any]) -> None:
    # Found live in Phase 8b: an ORDER BY with ties returned the inspection catalog in another order on a
    # re-run, so the ledger saw a changed source and every item went back to proposed.
    class Reordered(FakeAdapter):
        def __init__(self, rows: list[str]) -> None:
            super().__init__()
            self.rows = rows

        def write_csvs(self, extract, folder: Path) -> list[Path]:
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "8_inspection_catalog.csv"
            path.write_text("Code,Desc\n" + "".join(f"{r}\n" for r in self.rows))
            return [path]

    world["adapter"] = Reordered(["FTG,Footing", "FRM,Framing"])
    _, first = _call(_server(world))
    world["adapter"] = Reordered(["FRM,Framing", "FTG,Footing"])
    _, second = _call(_server(world))
    assert second["ledger"] == {"source_id": first["ledger"]["source_id"], "added": False}
    assert second["items"] == {"created": 0, "updated": 0, "unchanged": 2}
