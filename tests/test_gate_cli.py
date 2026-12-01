"""Phase 8: `epl profile` and Gate 1 (`epl gate approve --gate 1`), for people only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from epl_delivery.spec.profile import CATALOG_DOMAINS
from epl_orchestrator import cli

FIXTURES = Path(__file__).resolve().parent / "fixtures"
LEDGER = [
    {
        "source_id": "SRC-001",
        "title": "Executed contract",
        "uri": "contract.pdf",
        "source_class": "tyler_contract",
        "authority": "primary",
        "document_type": "contract",
        "status": "ingested",
    },
    {
        "source_id": "SRC-002",
        "title": "Residential permits",
        "uri": "https://www.example.gov/permits",
        "source_class": "official",
        "authority": "primary",
        "status": "ingested",
    },
    {
        "source_id": "SRC-003",
        "title": "Fee schedule",
        "uri": "https://www.example.gov/fees",
        "source_class": "official",
        "authority": "primary",
        "document_type": "fee_schedule",
        "status": "ingested",
    },
]
CHECKLIST = {
    "module": "permit",
    "title": "Permit Management",
    "inputs": [
        {
            "id": "permit-scope",
            "input": "Permit scope confirmed",
            "needed_for": "Scope",
            "owner": "tyler",
            "comes_from": "Tyler",
            "required": True,
            "satisfied_by": [{"profile": "scope_item", "where": {"module": "permit"}}],
            "basis": "test",
        },
        {
            "id": "permit-inspection-list",
            "input": "Inspection list",
            "needed_for": "Inspections",
            "owner": "client",
            "comes_from": "Client",
            "required": True,
            "satisfied_by": [{"profile": "finding", "where": {"topic": "inspections"}}],
            "basis": "test",
        },
    ],
}


def _run(*args: str) -> int:
    return cli.main(list(args))


@pytest.fixture
def setup(tmp_path: Path) -> tuple[Path, Path]:
    record = tmp_path / "record"
    (record / "sources").mkdir(parents=True)
    (record / "sources" / "ledger.json").write_text(json.dumps(LEDGER))
    checklists = tmp_path / "readiness"
    checklists.mkdir()
    (checklists / "permit.yaml").write_text(yaml.safe_dump(CHECKLIST))
    (checklists / "shared.yaml").write_text(
        yaml.safe_dump({"module": "shared", "title": "Every project", "inputs": []})
    )
    items = json.loads((FIXTURES / "profile" / "items.json").read_text())
    for domain, domain_type in CATALOG_DOMAINS:
        items.append(
            {
                "id": f"cov-{domain}",
                "kind": "coverage",
                "source": {"type": "web", "reference": "SRC-002", "captured": "2026-12-01"},
                "owner": "tyler",
                "process": "Discovery",
                "evidence": {"state": "Not Explicitly Stated", "refs": []},
                "attributes": {"domain": domain, "domain_type": domain_type, "status": "not found"},
            }
        )
    items_file = tmp_path / "profile-items.json"
    items_file.write_text(json.dumps(items))
    assert _run("profile", "propose", "--record", str(record), "--file", str(items_file)) == 0
    return record, checklists


def _approve(record: Path, checklists: Path, monkeypatch, phrase: str = "approve gate 1") -> int:
    monkeypatch.setattr(cli, "_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": phrase)
    return _run(
        "gate", "approve", "--gate", "1", "--record", str(record), "--by", "PM", "--checklists", str(checklists)
    )


def _confirm_scope(record: Path) -> None:
    assert (
        _run(
            "profile",
            "confirm",
            "--record",
            str(record),
            "--as",
            "tyler",
            "--by",
            "PM",
            "jur-example-county",
            "scope-permit",
        )
        == 0
    )


def test_profile_validates_with_full_coverage(setup, capsys) -> None:
    record, _ = setup
    assert _run("profile", "validate", "--record", str(record)) == 0
    assert "0 finding(s)" in capsys.readouterr().out


def test_gate_status_starts_unapproved(setup, capsys) -> None:
    record, checklists = setup
    assert _run("gate", "status", "--record", str(record), "--checklists", str(checklists)) == 0
    out = capsys.readouterr().out
    assert "Gate 1: not approved" in out and "permit-inspection-list" not in out  # permit not in confirmed scope yet


def test_gate_1_refuses_without_an_interactive_terminal(setup, monkeypatch, capsys) -> None:
    record, checklists = setup
    _confirm_scope(record)
    monkeypatch.setattr(cli, "_interactive", lambda: False)
    code = _run(
        "gate", "approve", "--gate", "1", "--record", str(record), "--by", "PM", "--checklists", str(checklists)
    )
    assert code == 2 and "interactive terminal" in capsys.readouterr().err


def test_gate_1_needs_the_jurisdiction_and_scope_confirmed(setup, monkeypatch, capsys) -> None:
    record, checklists = setup
    assert _approve(record, checklists, monkeypatch) == 2
    err = capsys.readouterr().err
    assert "[gate]" in err and "jur-example-county" in err and "scope-permit" in err


def test_gate_1_needs_every_required_input_provided_or_deferred(setup, monkeypatch, capsys) -> None:
    record, checklists = setup
    _confirm_scope(record)
    assert _approve(record, checklists, monkeypatch) == 2
    assert "permit-inspection-list" in capsys.readouterr().err


def test_gate_1_records_the_approval_after_a_deferral(setup, monkeypatch, capsys) -> None:
    record, checklists = setup
    _confirm_scope(record)
    assert (
        _run(
            "gate",
            "defer",
            "--record",
            str(record),
            "--input",
            "permit-inspection-list",
            "--owner",
            "client",
            "--reason",
            "Inspection list arrives at the inspections workshop",
            "--by",
            "PM",
            "--checklists",
            str(checklists),
        )
        == 0
    )
    assert _approve(record, checklists, monkeypatch) == 0
    gates = json.loads((record / "gates.json").read_text())
    assert gates["1"]["approved_by"] == "PM" and gates["1"]["profile_version"] == 1
    assert gates["1"]["readiness"]["deferred"] == ["permit-inspection-list"]
    assert (record / "profile" / "versions" / "1" / "manifest.json").exists()
    capsys.readouterr()
    assert _run("gate", "status", "--record", str(record), "--checklists", str(checklists)) == 0
    assert "Gate 1: approved by PM" in capsys.readouterr().out


def test_gate_1_needs_the_exact_phrase(setup, monkeypatch) -> None:
    record, checklists = setup
    _confirm_scope(record)
    _run(
        "gate",
        "defer",
        "--record",
        str(record),
        "--input",
        "permit-inspection-list",
        "--owner",
        "client",
        "--reason",
        "Later",
        "--by",
        "PM",
        "--checklists",
        str(checklists),
    )
    assert _approve(record, checklists, monkeypatch, phrase="yes") == 2
    assert not (record / "gates.json").exists()
