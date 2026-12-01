"""Phase 8: the captured Lake County, FL pages replay offline, and two runs give the same sources and items.

The capture (tests/fixtures/lake-county/README.md) holds a site behind a bot challenge, so it also
proves the crawler stops at a refused robots.txt and says why.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import anyio
import pytest
from epl_delivery.intake import ledger
from epl_delivery.intake.crawler import ReplayFetcher
from epl_delivery.intake.server import build_server
from epl_delivery.spec.profile import CATALOG_DOMAINS
from epl_delivery.spec.store import FileSpecStore, Role
from mcp.client.client import Client

PAGES = Path(__file__).resolve().parents[1] / "fixtures" / "lake-county" / "pages"
SEEDS = [
    "https://www.lakecountyfl.gov/",
    "https://lakecountyfl.gov/building-services",
    "https://lakecountyfl.gov/building-services/permitting-process",
    "https://lakecountyfl.gov/building-services/forms",
    "https://www.lakecountyfl.gov/building-services/contractors",
    "https://lakecountyfl.gov/board-of-county-commissioners/fee-schedules",
    "https://lakecountyfl.gov/planning-and-zoning/impact-fees",
    "https://cdn.lakecountyfl.gov/media/h5xfzksj/fy-2025-adopted-fee-schedule.pdf",
    "https://cdn.lakecountyfl.gov/media/zqsc1ek5/bf03-building-application-ada.pdf",
]
FEES = "https://cdn.lakecountyfl.gov/media/h5xfzksj/fy-2025-adopted-fee-schedule.pdf"
APPLICATION = "https://cdn.lakecountyfl.gov/media/zqsc1ek5/bf03-building-application-ada.pdf"
JURISDICTION = {
    "id": "jur-lake-county-fl", "kind": "jurisdiction",
    "source": {"type": "web", "reference": "https://www.lakecountyfl.gov/", "captured": "2026-12-01"},
    "owner": "tyler", "process": "Onboarding",
    "evidence": {"state": "Needs Client Validation", "refs": []},
    "attributes": {"name": "Lake County", "state": "FL", "jurisdiction_type": "County",
                   "base_url": "https://www.lakecountyfl.gov/", "official_domains": ["lakecountyfl.gov"]},
}


def _call(server, tool: str, args: dict[str, Any] | None = None) -> Any:
    async def go() -> Any:
        async with Client(server) as client:
            result = await client.call_tool(tool, args or {})
            assert not result.is_error, result.content[0].text
            return json.loads(result.content[0].text)

    return anyio.run(go)


def _onboarded(record: Path) -> Path:
    FileSpecStore(record, Role.intake, collection="profile").propose_item(JURISDICTION)
    FileSpecStore(record, Role.person, collection="profile").confirm([JURISDICTION["id"]], as_owner="tyler", by="PM")
    return record


def _sync(record: Path) -> dict[str, Any]:
    server = build_server(record, Role.intake, fetcher_factory=lambda: ReplayFetcher(PAGES))
    out = _call(server, "tyl_epl_intake_site_sync", {"seed_urls": SEEDS, "max_pages": len(SEEDS), "max_depth": 0})
    _call(server, "tyl_epl_intake_coverage_refresh")
    return out


@pytest.fixture
def synced(tmp_path: Path) -> Path:
    record = _onboarded(tmp_path / "lake" / "record")
    _sync(record)
    return record


def test_the_capture_is_in_the_repo() -> None:
    assert (PAGES / "index.json").is_file()


def test_the_bot_challenged_site_is_skipped_with_the_reason(synced: Path) -> None:
    www = [r for r in ledger.load_rows(synced) if "cdn." not in r.uri]
    assert len(www) == 7
    assert {r.status.value for r in www} == {"skipped_robots"}
    assert all("HTTP 403" in r.notes and "inbox" in r.notes for r in www)


def test_the_official_pdfs_are_ingested_with_citable_text(synced: Path) -> None:
    rows = {r.uri: r for r in ledger.load_rows(synced)}
    fees, application = rows[FEES], rows[APPLICATION]
    assert (fees.status.value, fees.source_class.value) == ("ingested", "official")
    fee_text = ledger.read_text(synced, fees.source_id)
    assert "--- page 1 ---" in fee_text
    assert "Residential Permits Minimum Permit Fee $100.00" in fee_text
    assert "Residential Walls and Fences" in fee_text
    app_text = ledger.read_text(synced, application.source_id)
    assert "One half of the Building Permit fee is due at time of submittal." in app_text


def test_two_runs_on_the_fixture_produce_the_same_sources_and_items(tmp_path: Path) -> None:
    runs = []
    for n in (1, 2):
        record = _onboarded(tmp_path / f"run-{n}" / "record")
        _sync(record)
        rows = [(r.source_id, r.uri, r.status.value, r.checksum_sha256, r.notes) for r in ledger.load_rows(record)]
        items = sorted(
            (i.id, i.kind, i.status.value)
            for i in FileSpecStore(record, Role.observer, collection="profile").list_items()
        )
        runs.append((rows, items))
    assert runs[0] == runs[1]
    assert len(runs[0][1]) == len(CATALOG_DOMAINS) + 1


def test_a_second_sync_adds_nothing(synced: Path) -> None:
    before = ledger.load_rows(synced)
    assert _sync(synced)["added"] == []
    assert ledger.load_rows(synced) == before
