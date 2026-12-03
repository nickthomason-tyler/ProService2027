"""Phase 9 (D34): a person answers or defers A&D decisions with `epl decision`, and only then can the items
they block be confirmed."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from epl_delivery.spec.store import FileSpecStore, Role
from epl_orchestrator import cli

FENCE = Path(__file__).resolve().parent / "fixtures" / "fence" / "items.json"


def _decision(blocks: list[str]) -> dict:
    return {"id": "dec-fee-rate", "kind": "decision", "owner": "client", "process": "Fence permitting",
            "confidence": "low", "source": {"type": "document", "reference": "SRC-008 p.4", "captured": "2026-12-02"},
            "attributes": {"question": "What is the fence permit fee in FY 2027?", "decision_kind": "missing_value",
                           "party": "client", "blocks": blocks, "proposed": "75 dollars, as in FY 2025"}}


@pytest.fixture
def record(tmp_path: Path) -> Path:
    path = tmp_path / "record"
    items = json.loads(FENCE.read_text())
    person = FileSpecStore(path, Role.person)
    for item in items:
        person.propose_item(item)
    fee = next(i for i in items if i["kind"] == "fee")
    FileSpecStore(path, Role.assess_define).propose_item(_decision([fee["id"]]))
    return path


def test_list_shows_open_decisions_with_what_they_block(record: Path, capsys) -> None:
    assert cli.main(["decision", "list", "--record", str(record)]) == 0
    out = capsys.readouterr().out
    assert "dec-fee-rate" in out and "open" in out and "fee-" in out and "What is the fence permit fee" in out


def test_answer_records_the_person_and_unblocks_the_item(record: Path, capsys) -> None:
    code = cli.main(["decision", "answer", "--record", str(record), "--id", "dec-fee-rate",
                     "--answer", "75 dollars, adopted FY 2027", "--by", "Client SME"])
    assert code == 0
    item = FileSpecStore(record, Role.observer).get_item("dec-fee-rate")
    assert (item.attributes.state, item.attributes.answer, item.confirmation.by) == (
        "answered", "75 dollars, adopted FY 2027", "Client SME")


def test_defer_needs_a_reason(record: Path, capsys) -> None:
    code = cli.main(["decision", "defer", "--record", str(record), "--id", "dec-fee-rate",
                     "--reason", "Fee study due in March", "--by", "PM"])
    assert code == 0
    assert FileSpecStore(record, Role.observer).get_item("dec-fee-rate").attributes.state == "deferred"


def test_confirming_a_blocked_item_names_the_decision(record: Path, capsys) -> None:
    fee = next(i for i in json.loads(FENCE.read_text()) if i["kind"] == "fee")
    code = cli.main(["spec", "confirm", "--record", str(record), "--as", fee["owner"], "--by", "SME", fee["id"]])
    assert code == 2 and "dec-fee-rate" in capsys.readouterr().err


def test_a_decision_cannot_be_answered_twice(record: Path, capsys) -> None:
    args = ["decision", "answer", "--record", str(record), "--id", "dec-fee-rate", "--answer", "75", "--by", "SME"]
    assert cli.main(args) == 0
    assert cli.main(args) == 2 and "already" in capsys.readouterr().err
