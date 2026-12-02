"""Phase 8: the intake MCP server gives the Intake agent the crawler, ingest, ledger, coverage and readiness.

Every test is offline: the crawl replays a captured folder (intake_helpers.site_pages). Tool names
follow the Tyler MCP namespace and fit inside Claude Code's 64-character limit with the plugin
prefix (D20).
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import anyio
import pytest
import yaml
from epl_delivery.intake import ledger
from epl_delivery.intake.crawler import ReplayFetcher
from epl_delivery.intake.server import TOOL_NAMES, build_server
from epl_delivery.spec.profile import CATALOG_DOMAINS
from epl_delivery.spec.store import FileSpecStore, Role
from mcp.client.client import Client

TYLER_NAME = re.compile(
    r"^tyl_[a-z0-9]{1,5}_[a-z0-9]+(_[a-z0-9]+)*_"
    r"(get|create|update|delete|search|export|refresh|sync|calculate|submit|approve|void)$"
)
CLAUDE_PREFIX = "mcp__plugin_epl-delivery_intake__"
EXPECTED = {
    "tyl_epl_intake_site_sync", "tyl_epl_intake_file_sync", "tyl_epl_intake_source_search",
    "tyl_epl_intake_source_get", "tyl_epl_intake_coverage_refresh", "tyl_epl_intake_ready_calculate",
    "tyl_epl_intake_source_update",
}
FIXTURE_ITEMS = Path(__file__).resolve().parents[1] / "fixtures" / "profile" / "items.json"


def _fixture(item_id: str) -> dict[str, Any]:
    return copy.deepcopy(next(i for i in json.loads(FIXTURE_ITEMS.read_text()) if i["id"] == item_id))


def _jurisdiction() -> dict[str, Any]:
    item = _fixture("jur-example-county")
    item["attributes"]["base_url"] = "https://example.gov/"
    return item


@pytest.fixture
def ready_record(record: Path) -> Path:
    """A record whose jurisdiction (on example.gov) and Permit scope a person has confirmed."""
    intake = FileSpecStore(record, Role.intake, collection="profile")
    intake.propose_item(_jurisdiction())
    intake.propose_item(_fixture("scope-permit"))
    FileSpecStore(record, Role.person, collection="profile").confirm(
        ["jur-example-county", "scope-permit"], as_owner="tyler", by="PM"
    )
    return record


@pytest.fixture
def checklists(tmp_path: Path) -> Path:
    folder = tmp_path / "readiness"
    folder.mkdir()
    shared = {"module": "shared", "title": "Every project", "inputs": [
        {"id": "shared-contract", "input": "Contract", "needed_for": "Scope", "owner": "tyler", "comes_from": "Tyler",
         "required": True, "satisfied_by": [{"ledger": {"document_type": "contract"}}], "basis": "test"},
    ]}
    (folder / "shared.yaml").write_text(yaml.safe_dump(shared))
    return folder


def _server(record: Path | None, role: str, site: Path | None = None, checklists: Path | None = None):
    fetcher = (lambda: ReplayFetcher(site)) if site else None
    return build_server(record, Role(role), fetcher_factory=fetcher, checklist_dir=checklists)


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


def _tools(server) -> list[Any]:
    async def go() -> list[Any]:
        async with Client(server) as client:
            return (await client.list_tools()).tools

    return anyio.run(go)


# --- the tool list --------------------------------------------------------------------------


def test_the_server_lists_exactly_the_intake_tools(record: Path) -> None:
    tools = _tools(_server(record, "observer"))
    assert {t.name for t in tools} == EXPECTED == set(TOOL_NAMES)
    for tool in tools:
        assert TYLER_NAME.match(tool.name), tool.name
        assert len(tool.name) <= 50 and len(CLAUDE_PREFIX + tool.name) <= 64, tool.name
        assert "Side effects:" in tool.description, tool.name


def test_without_a_record_every_tool_refuses(tmp_path: Path) -> None:
    error, message = _call(build_server(None, Role.intake), "tyl_epl_intake_source_search")
    assert error and "[record]" in message


# --- site_sync ------------------------------------------------------------------------------


def test_site_sync_needs_a_confirmed_jurisdiction(record: Path, site: Path) -> None:
    FileSpecStore(record, Role.intake, collection="profile").propose_item(_jurisdiction())  # proposed only
    error, message = _call(_server(record, "intake", site), "tyl_epl_intake_site_sync")
    assert error and "[intake]" in message and "confirm" in message
    assert ledger.load_rows(record) == []


def test_site_sync_crawls_only_the_confirmed_official_domains(ready_record: Path, site: Path) -> None:
    error, out = _call(_server(ready_record, "intake", site), "tyl_epl_intake_site_sync")
    assert not error, out
    rows = ledger.load_rows(ready_record)
    assert out["added"] == [r.source_id for r in rows]
    ingested = {r.uri for r in rows if r.status == "ingested"}
    assert "https://example.gov/fees" in ingested
    assert not any("other.org" in uri for uri in ingested)
    assert {r.source_class for r in rows if r.status == "ingested"} == {"official"}
    assert out["counts"]["ingested"] == len(ingested)


def test_site_sync_refuses_a_seed_off_the_official_domains(ready_record: Path, site: Path) -> None:
    error, message = _call(_server(ready_record, "intake", site), "tyl_epl_intake_site_sync",
                           {"seed_urls": ["https://other.org/news"]})
    assert error and "other.org" in message


def test_contextual_urls_are_marked_contextual(ready_record: Path, site: Path) -> None:
    error, out = _call(_server(ready_record, "intake", site), "tyl_epl_intake_site_sync",
                       {"contextual_urls": ["https://state.example.org/licensing"]})
    assert not error, out
    row = next(r for r in ledger.load_rows(ready_record) if r.uri == "https://state.example.org/licensing")
    assert (row.source_class, row.authority) == ("contextual", "secondary")


@pytest.mark.parametrize("tool", ["tyl_epl_intake_site_sync", "tyl_epl_intake_file_sync",
                                  "tyl_epl_intake_coverage_refresh"])
def test_only_the_intake_role_may_write(ready_record: Path, site: Path, tool: str) -> None:
    (ready_record.parent / "inbox").mkdir(exist_ok=True)
    error, message = _call(_server(ready_record, "assess_define", site), tool)
    assert error and "[role]" in message


# --- file_sync ------------------------------------------------------------------------------


def test_file_sync_reads_the_client_inbox_beside_the_record(ready_record: Path) -> None:
    inbox = ready_record.parent / "inbox"
    inbox.mkdir()
    (inbox / "contract.txt").write_text("Exhibit A: Permit Management.")
    (inbox / "fees.txt").write_text("Fence permit: 75 dollars.")
    error, out = _call(_server(ready_record, "intake"), "tyl_epl_intake_file_sync",
                       {"document_types": {"contract.txt": "contract", "fees.txt": "fee_schedule"}})
    assert not error, out
    rows = {r.title: r for r in ledger.load_rows(ready_record)}
    assert rows["contract.txt"].source_class == "tyler_contract"
    assert rows["fees.txt"].document_type == "fee_schedule"
    again = _call(_server(ready_record, "intake"), "tyl_epl_intake_file_sync",
                  {"document_types": {"contract.txt": "contract", "fees.txt": "fee_schedule"}})[1]
    assert again["added"] == []  # a re-run over the same files adds nothing


def test_file_sync_files_saved_pages_as_official_on_the_confirmed_domains(ready_record: Path) -> None:
    inbox = ready_record.parent / "inbox"
    inbox.mkdir()
    (inbox / "fees.html").write_text("<html><body><p>Fence permit fee: 75 dollars.</p></body></html>")
    error, out = _call(_server(ready_record, "intake"), "tyl_epl_intake_file_sync",
                       {"official_pages": {"fees.html": "https://www.example.gov/fees"},
                        "document_types": {"fees.html": "fee_schedule"}})
    assert not error, out
    row = ledger.load_rows(ready_record)[0]
    expected = ("official", "https://www.example.gov/fees", "fee_schedule")
    assert (row.source_class, row.uri, row.document_type) == expected


def test_a_saved_page_from_the_confirmed_code_library_is_official(record: Path) -> None:
    library = "https://library.example-codes.com/fl/example_county"
    jurisdiction = _jurisdiction()
    jurisdiction["attributes"]["code_library_urls"] = [library]
    FileSpecStore(record, Role.intake, collection="profile").propose_item(jurisdiction)
    FileSpecStore(record, Role.person, collection="profile").confirm(["jur-example-county"], as_owner="tyler", by="PM")
    inbox = record.parent / "inbox"
    inbox.mkdir()
    (inbox / "chapter6.html").write_text("<html><body><p>Chapter 6. Building permits are required.</p></body></html>")
    (inbox / "other.html").write_text("<html><body><p>Another county.</p></body></html>")
    error, text = _call(_server(record, "intake"), "tyl_epl_intake_file_sync",
                        {"official_pages": {"other.html": "https://library.example-codes.com/fl/other_county/x"}})
    assert error and "code library" in text
    (inbox / "other.html").unlink()
    error, out = _call(_server(record, "intake"), "tyl_epl_intake_file_sync",
                       {"official_pages": {"chapter6.html": f"{library}/codes/code_of_ordinances?nodeId=CH6"},
                        "document_types": {"chapter6.html": "ordinance"}})
    assert not error, out
    row = ledger.load_rows(record)[0]
    assert (row.source_class.value, row.document_type) == ("official", "ordinance")


def test_file_sync_refuses_a_saved_page_off_the_official_domains(ready_record: Path) -> None:
    inbox = ready_record.parent / "inbox"
    inbox.mkdir()
    (inbox / "news.html").write_text("<html><body><p>News.</p></body></html>")
    error, message = _call(_server(ready_record, "intake"), "tyl_epl_intake_file_sync",
                           {"official_pages": {"news.html": "https://other.org/news"}})
    assert error and "[intake]" in message and "other.org" in message
    assert ledger.load_rows(ready_record) == []


def test_saved_official_pages_need_a_confirmed_jurisdiction(record: Path) -> None:
    FileSpecStore(record, Role.intake, collection="profile").propose_item(_jurisdiction())  # proposed only
    inbox = record.parent / "inbox"
    inbox.mkdir()
    (inbox / "fees.html").write_text("<html><body><p>Fees.</p></body></html>")
    error, message = _call(_server(record, "intake"), "tyl_epl_intake_file_sync",
                           {"official_pages": {"fees.html": "https://example.gov/fees"}})
    assert error and "[intake]" in message and "confirm" in message


def test_file_sync_without_an_inbox_says_where_to_put_files(ready_record: Path) -> None:
    error, message = _call(_server(ready_record, "intake"), "tyl_epl_intake_file_sync")
    assert error and "inbox" in message


# --- source_search and source_get -----------------------------------------------------------


def test_source_search_filters_and_source_get_returns_numbered_lines(ready_record: Path, site: Path) -> None:
    _call(_server(ready_record, "intake", site), "tyl_epl_intake_site_sync")
    observer = _server(ready_record, "observer")
    _, found = _call(observer, "tyl_epl_intake_source_search", {"query": "fees", "status": "ingested"})
    assert [s["uri"] for s in found["sources"]] == ["https://example.gov/fees"]
    source_id = found["sources"][0]["source_id"]
    error, got = _call(observer, "tyl_epl_intake_source_get", {"source_id": source_id})
    assert not error, got
    assert got["source"]["source_id"] == source_id
    assert re.search(r"^\s*\d+: Building permit fee is 100 dollars\.$", got["text"], re.M)
    assert got["total_lines"] >= 1 and got["next_start_line"] is None


def test_source_get_pages_long_text(ready_record: Path) -> None:
    inbox = ready_record.parent / "inbox"
    inbox.mkdir()
    (inbox / "long.txt").write_text("\n".join(f"line {n}" for n in range(1, 31)))
    _call(_server(ready_record, "intake"), "tyl_epl_intake_file_sync")
    _, got = _call(_server(ready_record, "observer"), "tyl_epl_intake_source_get",
                   {"source_id": "SRC-001", "start_line": 11, "max_lines": 10})
    lines = got["text"].splitlines()
    assert lines[0].endswith("11: line 11") and lines[-1].endswith("20: line 20")
    assert got["next_start_line"] == 21


def test_source_get_of_an_unknown_id_is_an_error(ready_record: Path) -> None:
    error, message = _call(_server(ready_record, "observer"), "tyl_epl_intake_source_get", {"source_id": "SRC-999"})
    assert error and "SRC-999" in message


# --- coverage_refresh -----------------------------------------------------------------------


def test_coverage_refresh_seeds_one_proposed_row_per_domain_once(ready_record: Path) -> None:
    error, out = _call(_server(ready_record, "intake"), "tyl_epl_intake_coverage_refresh")
    assert not error, out
    assert len(out["created"]) == len(CATALOG_DOMAINS)
    profile = FileSpecStore(ready_record, Role.observer, collection="profile")
    coverage = profile.list_items(kind="coverage")
    assert {c.attributes.domain for c in coverage} == {d for d, _ in CATALOG_DOMAINS}
    assert {(c.status.value, c.attributes.status) for c in coverage} == {("proposed", "needs manual follow-up")}
    assert not [f for f in profile.validate() if f.check == "coverage_complete"]
    again = _call(_server(ready_record, "intake"), "tyl_epl_intake_coverage_refresh")[1]
    assert again["created"] == [] and len(again["existing"]) == len(CATALOG_DOMAINS)


# --- ready_calculate ------------------------------------------------------------------------


def test_ready_calculate_reports_missing_inputs_by_owner(ready_record: Path, checklists: Path) -> None:
    error, report = _call(_server(ready_record, "observer", checklists=checklists), "tyl_epl_intake_ready_calculate")
    assert not error, report
    assert report["missing_by_owner"] == {"tyler": ["shared-contract"]} and report["gate1_ready"] is False
    inbox = ready_record.parent / "inbox"
    inbox.mkdir()
    (inbox / "contract.txt").write_text("Exhibit A")
    _call(_server(ready_record, "intake"), "tyl_epl_intake_file_sync", {"document_types": {"contract.txt": "contract"}})
    after = _call(_server(ready_record, "observer", checklists=checklists), "tyl_epl_intake_ready_calculate")[1]
    assert after["gate1_ready"] is True and after["score"] > report["score"]


# --- document types for crawled sources (D31) ------------------------------------------------


def _crawled_fee_schedule(record: Path) -> str:
    row, _ = ledger.add_source(record, title="FY 2025 adopted fee schedule", uri="https://example.gov/fees.pdf",
                               source_class="official", status="ingested", content=b"%PDF", suffix=".pdf",
                               text="--- page 1 ---\nAdopted fee schedule")
    return row.source_id


def test_a_crawled_fee_schedule_classified_by_intake_closes_the_fee_schedule_input(ready_record: Path) -> None:
    folder = ready_record.parent / "readiness"
    folder.mkdir()
    (folder / "permit.yaml").write_text(yaml.safe_dump({"module": "permit", "title": "Permit", "inputs": [
        {"id": "permit-fee-schedule", "input": "Fee schedule", "needed_for": "Fees", "owner": "client",
         "comes_from": "Client", "required": True, "satisfied_by": [{"ledger": {"document_type": "fee_schedule"}}],
         "basis": "test"}]}))
    source_id = _crawled_fee_schedule(ready_record)
    before = _call(_server(ready_record, "observer", checklists=folder), "tyl_epl_intake_ready_calculate")[1]
    assert before["missing_by_owner"] == {"client": ["permit-fee-schedule"]}
    error, out = _call(_server(ready_record, "intake"), "tyl_epl_intake_source_update",
                       {"source_id": source_id, "document_type": "fee_schedule",
                        "reason": "Page 1 is titled Adopted FY 2025 Fee Schedule"})
    assert not error, out
    assert out["source_id"] == source_id and out["document_type"] == "fee_schedule"
    after = _call(_server(ready_record, "observer", checklists=folder), "tyl_epl_intake_ready_calculate")[1]
    assert after["missing_by_owner"] == {} and after["gate1_ready"] is True
    found = _call(_server(ready_record, "observer"), "tyl_epl_intake_source_search",
                  {"document_type": "fee_schedule"})[1]
    assert [s["source_id"] for s in found["sources"]] == [source_id]
    assert found["sources"][0]["document_type"] == "fee_schedule"


def test_only_intake_may_classify_a_source(ready_record: Path) -> None:
    source_id = _crawled_fee_schedule(ready_record)
    error, text = _call(_server(ready_record, "observer"), "tyl_epl_intake_source_update",
                        {"source_id": source_id, "document_type": "fee_schedule", "reason": "x"})
    assert error and "[role]" in text


def test_classifying_a_contract_type_is_refused(ready_record: Path) -> None:
    source_id = _crawled_fee_schedule(ready_record)
    error, text = _call(_server(ready_record, "intake"), "tyl_epl_intake_source_update",
                        {"source_id": source_id, "document_type": "contract", "reason": "x"})
    assert error and "document_type" in text


# --- determinism (Phase 8 Done when: two runs on the fixture produce the same item set) -------


def _run_deterministic_layer(record: Path, site: Path) -> tuple[list[tuple], list[str]]:
    intake = _server(record, "intake", site)
    _call(intake, "tyl_epl_intake_site_sync")
    _call(intake, "tyl_epl_intake_coverage_refresh")
    rows = [(r.source_id, r.uri, r.status.value, r.checksum_sha256, r.source_class.value)
            for r in ledger.load_rows(record)]
    items = sorted(i.id for i in FileSpecStore(record, Role.observer, collection="profile").list_items())
    return rows, items


def test_two_runs_on_the_fixture_produce_the_same_sources_and_items(tmp_path: Path, site: Path) -> None:
    results = []
    for n in (1, 2):
        record = tmp_path / f"client-{n}" / "record"
        intake = FileSpecStore(record, Role.intake, collection="profile")
        intake.propose_item(_jurisdiction())
        FileSpecStore(record, Role.person, collection="profile").confirm(
            ["jur-example-county"], as_owner="tyler", by="PM"
        )
        results.append(_run_deterministic_layer(record, site))
    assert results[0] == results[1]
    assert results[0][0] and len(results[0][1]) == len(CATALOG_DOMAINS) + 1
