"""Shared fixtures for the client profile tests (PLAN.md Phase 8, docs/design/epl-discovery.md)."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from epl_delivery.spec.profile import CATALOG_DOMAINS
from epl_delivery.spec.store import FileSpecStore, Role

PROFILE_ITEMS = Path(__file__).resolve().parents[1] / "fixtures" / "profile" / "items.json"

LEDGER = [
    {"source_id": "SRC-001", "title": "Executed contract", "uri": "contract.pdf", "source_class": "tyler_contract",
     "authority": "primary", "document_type": "contract", "status": "ingested"},
    {"source_id": "SRC-002", "title": "Residential permits", "uri": "https://www.example.gov/permits",
     "source_class": "official", "authority": "primary", "status": "ingested"},
    {"source_id": "SRC-003", "title": "Fee schedule", "uri": "https://www.example.gov/fees",
     "source_class": "official", "authority": "primary", "document_type": "fee_schedule", "status": "ingested"},
    {"source_id": "SRC-004", "title": "A blog post", "uri": "https://blog.example.com/permits",
     "source_class": "contextual", "authority": "secondary", "status": "ingested"},
]


@pytest.fixture
def coverage() -> list[dict]:
    """One coverage row per catalog domain, so the coverage gate passes."""
    items = []
    for domain, domain_type in CATALOG_DOMAINS:
        items.append({
            "id": f"cov-{domain}", "kind": "coverage",
            "source": {"type": "web", "reference": "SRC-002", "captured": "2026-12-01"},
            "owner": "tyler", "process": "Discovery",
            "evidence": {"state": "Not Explicitly Stated", "refs": []},
            "attributes": {"domain": domain, "domain_type": domain_type, "status": "not found"},
        })
    return items


@pytest.fixture
def profile_items() -> list[dict]:
    return copy.deepcopy(json.loads(PROFILE_ITEMS.read_text()))


@pytest.fixture
def record(tmp_path: Path) -> Path:
    path = tmp_path / "record"
    (path / "sources").mkdir(parents=True)
    (path / "sources" / "ledger.json").write_text(json.dumps(LEDGER))
    return path


@pytest.fixture
def profile_as(record: Path) -> Callable[[str], FileSpecStore]:
    def make(role: str) -> FileSpecStore:
        return FileSpecStore(record, Role(role), collection="profile")

    return make


@pytest.fixture
def load_profile(profile_as) -> Callable[[list[dict]], None]:
    def do(items: list[dict]) -> None:
        intake = profile_as("intake")
        for item in items:
            intake.propose_item(item)

    return do
