"""Phase 8: readiness-check scores a client profile against the per-module checklists."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from epl_delivery import readiness
from epl_delivery.spec.store import FileSpecStore, Role

CHECKLIST_PERMIT = {
    "module": "permit",
    "title": "Permit Management",
    "inputs": [
        {"id": "permit-scope", "input": "Permit scope confirmed", "needed_for": "Scope", "owner": "tyler",
         "comes_from": "Tyler", "required": True,
         "satisfied_by": [{"profile": "scope_item", "where": {"module": "permit"}}], "basis": "test"},
        {"id": "permit-fee-schedule", "input": "Fee schedule", "needed_for": "Fees", "owner": "client",
         "comes_from": "Client", "required": True,
         "satisfied_by": [{"profile": "finding", "where": {"topic": "fees"}},
                          {"ledger": {"document_type": "fee_schedule"}}], "basis": "test"},
        {"id": "permit-inspection-list", "input": "Inspection list", "needed_for": "Inspections", "owner": "client",
         "comes_from": "Client", "required": True,
         "satisfied_by": [{"profile": "finding", "where": {"topic": "inspections"}}], "basis": "test"},
        {"id": "permit-sample-reports", "input": "Sample permit cards", "needed_for": "Reports", "owner": "client",
         "comes_from": "Client", "required": False,
         "satisfied_by": [{"ledger": {"document_type": "form"}}], "basis": "test"},
    ],
}
CHECKLIST_SHARED = {
    "module": "shared",
    "title": "Every project",
    "inputs": [
        {"id": "shared-contract", "input": "Contract", "needed_for": "Scope", "owner": "tyler", "comes_from": "Tyler",
         "required": True, "satisfied_by": [{"ledger": {"document_type": "contract"}}], "basis": "test"},
    ],
}


@pytest.fixture
def checklists(tmp_path: Path) -> Path:
    folder = tmp_path / "readiness"
    folder.mkdir()
    (folder / "permit.yaml").write_text(yaml.safe_dump(CHECKLIST_PERMIT))
    (folder / "shared.yaml").write_text(yaml.safe_dump(CHECKLIST_SHARED))
    return folder


@pytest.fixture
def confirmed_profile(profile_items, load_profile, profile_as) -> FileSpecStore:
    load_profile(profile_items)
    person = profile_as("person")
    person.confirm(["jur-example-county", "scope-permit"], as_owner="tyler", by="PM")
    return person


def _rows(report: readiness.Report, module: str) -> dict[str, str]:
    return {r.id: r.status for r in report.modules[module]}


def test_inputs_are_reported_by_module_with_their_status(confirmed_profile, record: Path, checklists: Path) -> None:
    report = readiness.calculate(record, checklists)
    assert set(report.modules) == {"permit", "shared"}
    assert _rows(report, "permit") == {
        "permit-scope": "provided",            # the scope item is confirmed
        "permit-fee-schedule": "provided",     # the ledger holds an official fee schedule
        "permit-inspection-list": "missing",
        "permit-sample-reports": "missing",
    }
    assert _rows(report, "shared") == {"shared-contract": "provided"}


def test_missing_required_inputs_are_listed_by_owner(confirmed_profile, record: Path, checklists: Path) -> None:
    report = readiness.calculate(record, checklists)
    assert report.missing_by_owner == {"client": ["permit-inspection-list"]}
    assert not report.gate1_ready


def test_the_score_moves_when_an_input_arrives(confirmed_profile, record: Path, checklists: Path,
                                               profile_as) -> None:
    before = readiness.calculate(record, checklists).score
    finding = {
        "id": "find-building-residential-inspections-final", "kind": "finding",
        "source": {"type": "document", "reference": "SRC-001", "captured": "2026-12-01"},
        "owner": "client", "process": "Building permitting", "evidence": {"state": "Confirmed", "refs": ["SRC-001"]},
        "attributes": {"process": "proc-building-residential", "topic": "inspections", "name": "Final inspection"},
    }
    profile_as("intake").propose_item(finding)
    assert readiness.calculate(record, checklists).score == before  # proposed items do not count
    profile_as("person").confirm([finding["id"]], as_owner="client", by="Client lead")
    after = readiness.calculate(record, checklists)
    assert after.score > before
    assert after.gate1_ready


def test_a_finding_counts_only_for_the_module_of_its_process(confirmed_profile, record: Path, checklists: Path,
                                                            profile_as) -> None:
    code_process = {
        "id": "proc-code-nuisance", "kind": "process",
        "source": {"type": "web", "reference": "SRC-002", "captured": "2026-12-01"},
        "owner": "client", "process": "Code enforcement", "evidence": {"state": "Confirmed", "refs": ["SRC-002"]},
        "attributes": {"process_id": "code-nuisance", "module": "code", "name": "Nuisance complaints"},
    }
    finding = {
        "id": "find-code-nuisance-inspections-site", "kind": "finding",
        "source": {"type": "web", "reference": "SRC-002", "captured": "2026-12-01"},
        "owner": "client", "process": "Code enforcement", "evidence": {"state": "Confirmed", "refs": ["SRC-002"]},
        "attributes": {"process": "proc-code-nuisance", "topic": "inspections", "name": "Site inspection"},
    }
    profile_as("intake").propose_item(code_process)
    profile_as("intake").propose_item(finding)
    profile_as("person").confirm([code_process["id"], finding["id"]], as_owner="client", by="Client lead")
    report = readiness.calculate(record, checklists)
    assert _rows(report, "permit")["permit-inspection-list"] == "missing"  # a Code inspection is not a Permit one


def test_a_deferral_by_a_person_turns_missing_into_deferred(confirmed_profile, record: Path, checklists: Path) -> None:
    readiness.defer(record, "permit-inspection-list", owner="client", reason="Arrives at the inspection workshop",
                    by="PM", checklist_dir=checklists)
    report = readiness.calculate(record, checklists)
    assert _rows(report, "permit")["permit-inspection-list"] == "deferred"
    assert report.gate1_ready
    assert report.deferred["permit-inspection-list"].reason == "Arrives at the inspection workshop"


def test_deferring_an_unknown_input_is_refused(record: Path, checklists: Path) -> None:
    with pytest.raises(KeyError):
        readiness.defer(record, "no-such-input", owner="client", reason="x", by="PM", checklist_dir=checklists)


def test_only_modules_in_confirmed_scope_are_scored(profile_items, load_profile, record: Path,
                                                    checklists: Path) -> None:
    load_profile(profile_items)  # scope item is still proposed
    assert set(readiness.calculate(record, checklists).modules) == {"shared"}


def test_the_shipped_checklists_follow_the_schema() -> None:
    lists = readiness.load_checklists()
    assert lists, "plugin/epl-delivery/data/readiness/ must hold checklists"
    ids = [i.id for c in lists.values() for i in c.inputs]
    assert len(ids) == len(set(ids))
    assert "shared" in lists


def test_readiness_needs_the_record(tmp_path: Path, checklists: Path) -> None:
    FileSpecStore(tmp_path / "r", Role.observer, collection="profile")
    report = readiness.calculate(tmp_path / "r", checklists)
    assert set(report.modules) == {"shared"} and report.missing_by_owner == {"tyler": ["shared-contract"]}


def _process(item_id: str, scope_status: str = "in_scope") -> dict:
    return {
        "id": item_id, "kind": "process", "owner": "client", "process": "Building permitting",
        "source": {"type": "web", "reference": "SRC-002", "captured": "2026-12-02"},
        "evidence": {"state": "Confirmed", "refs": ["SRC-002"]},
        "attributes": {"process_id": item_id.removeprefix("proc-"), "module": "permit", "name": item_id,
                       "scope_status": scope_status},
    }


def test_every_in_scope_process_must_be_confirmed_for_process_owners(record: Path, tmp_path: Path, profile_as,
                                                                      load_profile, profile_items) -> None:
    # D32 question 1 (Nick, 2026-12-02): all in-scope processes, not just one.
    folder = tmp_path / "every"
    folder.mkdir()
    (folder / "permit.yaml").write_text(yaml.safe_dump({"module": "permit", "title": "Permit", "inputs": [
        {"id": "permit-process-owners", "input": "Owners", "needed_for": "Owners", "owner": "client",
         "comes_from": "Client", "required": True, "basis": "test",
         "satisfied_by": [{"profile": "process", "where": {"module": "permit", "scope_status": "in_scope"},
                           "every": True}]}]}))
    load_profile([i for i in profile_items if i["kind"] in ("jurisdiction", "scope_item")])
    person = profile_as("person")
    person.confirm(["jur-example-county", "scope-permit"], as_owner="tyler", by="PM")
    intake = profile_as("intake")
    for item in (_process("proc-fence"), _process("proc-pool"), _process("proc-sign", "out_of_scope")):
        intake.propose_item(item)
    status = lambda: _rows(readiness.calculate(record, folder), "permit")["permit-process-owners"]  # noqa: E731
    assert status() == "missing"
    person.confirm(["proc-fence"], as_owner="client", by="Client SME")
    assert status() == "missing"  # one of two in-scope processes is not enough any more
    person.confirm(["proc-pool"], as_owner="client", by="Client SME")
    assert status() == "provided"  # the out-of-scope process does not count


def test_an_every_rule_with_nothing_to_confirm_is_missing(record: Path, tmp_path: Path, profile_as, load_profile,
                                                         profile_items) -> None:
    folder = tmp_path / "none"
    folder.mkdir()
    (folder / "permit.yaml").write_text(yaml.safe_dump({"module": "permit", "title": "Permit", "inputs": [
        {"id": "permit-process-owners", "input": "Owners", "needed_for": "Owners", "owner": "client",
         "comes_from": "Client", "required": True, "basis": "test",
         "satisfied_by": [{"profile": "process", "where": {"module": "permit", "scope_status": "in_scope"},
                           "every": True}]}]}))
    load_profile([i for i in profile_items if i["kind"] in ("jurisdiction", "scope_item")])
    profile_as("person").confirm(["jur-example-county", "scope-permit"], as_owner="tyler", by="PM")
    assert _rows(readiness.calculate(record, folder), "permit")["permit-process-owners"] == "missing"


def test_the_shipped_checklists_carry_the_readiness_answers() -> None:
    # D32: Nick's answers to the eight readiness questions (docs/evidence/phase-8/readiness-questions.md).
    lists = readiness.load_checklists()
    owners = [i for c in lists.values() for i in c.inputs if i.id.endswith("-process-owners")]
    assert owners and all(r.every and r.where.get("scope_status") == "in_scope" for i in owners
                          for r in i.satisfied_by)
    pm = {i.id: i.required for i in lists["project-management"].inputs}
    assert not pm["project-management-fee-schedule"] and not pm["project-management-forms"]
    assert not pm["project-management-codes"]
    eh = {i.id: i.required for i in lists["environmental-health"].inputs}
    assert eh["environmental-health-reports"] is False
