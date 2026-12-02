"""Phase 8: the source ledger is append-only, idempotent by uri and checksum, and validated by its model."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from epl_delivery.intake import ledger
from pydantic import ValidationError

PAGE = b"<html><body>Fees</body></html>"


def _add_page(record: Path, content: bytes = PAGE, uri: str = "https://example.gov/fees", **extra):
    fields = {
        "title": "Fees",
        "uri": uri,
        "source_class": "official",
        "status": "ingested",
        "content": content,
        "suffix": ".html",
        "text": content.decode(),
        "locator": "retrieved page",
    }
    fields.update(extra)
    return ledger.add_source(record, **fields)


def _valid_row(**overrides) -> dict:
    row = {
        "source_id": "SRC-001",
        "title": "Fees",
        "uri": "https://example.gov/fees",
        "source_class": "official",
        "authority": "primary",
        "retrieved_at": "2026-12-01T12:00:00+00:00",
        "checksum_sha256": "a" * 64,
        "locator": "retrieved page",
        "snapshot_path": "sources/snapshots/SRC-001.html",
        "text_path": "sources/snapshots/SRC-001.extracted.txt",
        "status": "ingested",
        "notes": "",
    }
    row.update(overrides)
    return row


def test_first_source_gets_src_001_and_its_snapshot_and_text(record: Path) -> None:
    row, added = _add_page(record)
    assert added
    assert row.source_id == "SRC-001"
    assert row.authority == "primary"
    assert row.checksum_sha256 == hashlib.sha256(PAGE).hexdigest()
    assert row.snapshot_path == "sources/snapshots/SRC-001.html"
    assert (record / row.snapshot_path).read_bytes() == PAGE
    assert ledger.read_text(record, "SRC-001") == PAGE.decode()
    assert ledger.ledger_path(record) == record / "sources" / "ledger.json"


def test_ids_are_sequential_and_zero_padded(record: Path) -> None:
    ids = [_add_page(record, uri=f"https://example.gov/p{n}")[0].source_id for n in range(3)]
    assert ids == ["SRC-001", "SRC-002", "SRC-003"]


def test_ids_grow_past_three_digits(record: Path) -> None:
    path = ledger.ledger_path(record)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps([_valid_row(source_id="SRC-999", snapshot_path="", text_path="",
                                           status="unavailable", checksum_sha256="")]))
    assert _add_page(record)[0].source_id == "SRC-1000"


def test_same_uri_and_checksum_returns_the_existing_row_and_adds_nothing(record: Path) -> None:
    first, _ = _add_page(record)
    again, added = _add_page(record)
    assert not added
    assert again == first
    assert len(ledger.load_rows(record)) == 1


def test_same_uri_with_new_checksum_adds_a_row_and_leaves_the_old_one_untouched(record: Path) -> None:
    _add_page(record)
    before = ledger.ledger_path(record).read_text()
    newer, added = _add_page(record, content=b"<html><body>Fees changed</body></html>")
    assert added
    assert newer.source_id == "SRC-002"
    assert "SRC-001" in newer.notes
    rows = json.loads(ledger.ledger_path(record).read_text())
    assert rows[0] == json.loads(before)[0]
    assert ledger.read_text(record, "SRC-001") == PAGE.decode()


def test_rows_without_content_are_idempotent_by_uri_and_status(record: Path) -> None:
    fields = {"title": "x", "uri": "https://example.gov/missing", "source_class": "official"}
    ledger.add_source(record, status="unavailable", notes="HTTP 404", **fields)
    _, added = ledger.add_source(record, status="unavailable", notes="HTTP 404", **fields)
    assert not added
    _, added = ledger.add_source(record, status="skipped_robots", **fields)
    assert added


def test_contextual_sources_are_secondary(record: Path) -> None:
    row, _ = _add_page(record, uri="https://state.example.org/rules", source_class="contextual")
    assert row.authority == "secondary"


def test_document_type_is_recorded(record: Path) -> None:
    row, _ = _add_page(record, document_type="fee_schedule")
    assert ledger.get_row(record, row.source_id).document_type == "fee_schedule"


def test_get_row_unknown_id_raises(record: Path) -> None:
    with pytest.raises(KeyError, match="SRC-404"):
        ledger.get_row(record, "SRC-404")


def test_read_text_refuses_a_row_without_text(record: Path) -> None:
    ledger.add_source(record, title="x", uri="https://example.gov/x", source_class="official", status="unavailable")
    with pytest.raises(ValueError, match="no extracted text"):
        ledger.read_text(record, "SRC-001")


def test_ingested_row_needs_content_and_text(record: Path) -> None:
    with pytest.raises(ValueError):
        ledger.add_source(record, title="x", uri="https://example.gov/x", source_class="official", status="ingested")


def test_writes_leave_no_temporary_files(record: Path) -> None:
    _add_page(record)
    _add_page(record, uri="https://example.gov/other")
    leftovers = [p.name for p in (record / "sources").iterdir() if p.name.startswith(".")]
    assert leftovers == []


def test_every_stored_row_validates_against_the_model(record: Path) -> None:
    _add_page(record)
    ledger.add_source(record, title="x", uri="https://example.gov/login", source_class="official",
                      status="skipped_policy", notes="sign-in page")
    for raw in json.loads(ledger.ledger_path(record).read_text()):
        ledger.LedgerRow.model_validate(raw)


@pytest.mark.parametrize(
    "overrides",
    [
        {"unexpected": "field"},
        {"source_id": "SRC-1"},
        {"source_class": "rumor"},
        {"authority": "secondary"},
        {"status": "metadata_only"},
        {"retrieved_at": "2026-12-01T12:00:00"},
        {"retrieved_at": "2026-12-01T07:00:00-05:00"},
        {"checksum_sha256": ""},
        {"text_path": ""},
        {"snapshot_path": "../outside.html"},
        {"text_path": "/etc/passwd"},
        {"document_type": "Fee Schedule"},
        {"status": "unavailable"},
    ],
)
def test_model_rejects_bad_rows(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        ledger.LedgerRow.model_validate(_valid_row(**overrides))


def test_model_accepts_a_good_row_and_tyler_contract_class() -> None:
    ledger.LedgerRow.model_validate(_valid_row())
    ledger.LedgerRow.model_validate(_valid_row(source_class="tyler_contract", document_type="sow"))
    ledger.LedgerRow.model_validate(
        _valid_row(source_class="contextual", authority="secondary", status="skipped_robots",
                   checksum_sha256="", snapshot_path="", text_path="")
    )


# --- document types for sources the crawl found (D31) -------------------------------------------

def _crawled(record: Path, uri: str = "https://www.example.gov/fees.pdf") -> ledger.LedgerRow:
    row, _ = ledger.add_source(record, title="FY 2025 fee schedule", uri=uri, source_class="official",
                               status="ingested", content=b"%PDF", suffix=".pdf", text="Fees")
    return row


def test_a_crawled_source_gets_a_document_type_without_rewriting_the_ledger(record: Path) -> None:
    row = _crawled(record)
    before = ledger.ledger_path(record).read_text()
    entry = ledger.classify(record, row.source_id, "fee_schedule", reason="Adopted FY 2025 fee schedule", by="intake")
    assert ledger.ledger_path(record).read_text() == before
    assert (entry["source_id"], entry["document_type"], entry["by"]) == (row.source_id, "fee_schedule", "intake")
    assert ledger.document_types(record) == {row.source_id: "fee_schedule"}
    rows = ledger.with_classifications(record, [r.model_dump(mode="json") for r in ledger.load_rows(record)])
    assert rows[0]["document_type"] == "fee_schedule"


def test_the_latest_classification_wins_and_every_one_is_kept(record: Path) -> None:
    row = _crawled(record)
    ledger.classify(record, row.source_id, "form", reason="first look", by="intake")
    ledger.classify(record, row.source_id, "fee_schedule", reason="read it", by="intake")
    assert ledger.document_types(record)[row.source_id] == "fee_schedule"
    assert len(json.loads((record / ledger.CLASSIFICATIONS).read_text())) == 2


def test_a_source_that_already_has_a_type_is_not_reclassified(record: Path) -> None:
    row, _ = ledger.add_source(record, title="contract.pdf", uri="contract.pdf", source_class="tyler_contract",
                               status="ingested", content=b"x", suffix=".pdf", text="Contract",
                               document_type="contract")
    with pytest.raises(ValueError, match="already"):
        ledger.classify(record, row.source_id, "fee_schedule", reason="x", by="intake")


@pytest.mark.parametrize("document_type", ["contract", "sow", "legacy_extract", "survey", "Fee Schedule", ""])
def test_only_types_a_public_source_can_be_are_accepted(record: Path, document_type: str) -> None:
    row = _crawled(record)
    with pytest.raises(ValueError):
        ledger.classify(record, row.source_id, document_type, reason="x", by="intake")


def test_an_unknown_or_unread_source_is_refused(record: Path) -> None:
    with pytest.raises(ValueError, match="SRC-404"):
        ledger.classify(record, "SRC-404", "fee_schedule", reason="x", by="intake")
    blocked, _ = ledger.add_source(record, title="x", uri="https://www.example.gov/x", source_class="official",
                                   status="skipped_robots", notes="robots")
    with pytest.raises(ValueError, match="ingested"):
        ledger.classify(record, blocked.source_id, "form", reason="x", by="intake")
