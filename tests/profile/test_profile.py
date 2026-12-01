"""Phase 8: client profile items, the profile collection in the store, and the profile checks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from epl_delivery.spec import profile
from epl_delivery.spec.models import SpecValidationError
from epl_delivery.spec.store import LifecycleError


def _by_id(items: list[dict], item_id: str) -> dict:
    return next(i for i in items if i["id"] == item_id)


def _errors(data: dict) -> list:
    with pytest.raises(SpecValidationError) as caught:
        profile.parse_profile_item(data)
    return caught.value.errors


# --- models ----------------------------------------------------------------------------------


def test_every_fixture_item_parses(profile_items) -> None:
    kinds = {profile.parse_profile_item(i).kind for i in profile_items}
    assert kinds == {"jurisdiction", "scope_item", "process", "finding", "open_question"}


def test_confidence_is_derived_from_the_evidence_state(profile_items) -> None:
    by_state = {
        profile.parse_profile_item(i).evidence.state: profile.parse_profile_item(i).confidence.value
        for i in profile_items
    }
    assert by_state == {"Confirmed": "high", "Inferred": "medium", "Needs Client Validation": "low"}


def test_a_confidence_that_contradicts_the_evidence_state_is_rejected(profile_items) -> None:
    item = _by_id(profile_items, "proc-building-residential")
    item["confidence"] = "low"
    assert [e.field for e in _errors(item)] == ["confidence"]


def test_inferred_needs_a_rationale(profile_items) -> None:
    item = _by_id(profile_items, "find-building-residential-workflow-steps-routing")
    del item["evidence"]["rationale"]
    assert "rationale" in _errors(item)[0].message


def test_conflicting_sources_needs_two_references(profile_items) -> None:
    item = _by_id(profile_items, "proc-building-residential")
    item["evidence"] = {"state": "Conflicting Sources", "refs": ["SRC-002"]}
    assert "two" in _errors(item)[0].message


def test_confirmed_needs_a_reference(profile_items) -> None:
    item = _by_id(profile_items, "proc-building-residential")
    item["evidence"] = {"state": "Confirmed", "refs": []}
    assert "source" in _errors(item)[0].message


def test_finding_details_must_fit_the_topic(profile_items) -> None:
    item = _by_id(profile_items, "find-building-residential-fees-permit-fee")
    item["attributes"]["details"]["colour"] = "blue"
    assert "colour" in _errors(item)[0].message


def test_spec_kinds_are_not_profile_kinds(profile_items) -> None:
    item = _by_id(profile_items, "proc-building-residential")
    item["kind"] = "permit_type"
    assert [e.field for e in _errors(item)] == ["kind"]


# --- store and lifecycle ---------------------------------------------------------------------


def test_intake_proposes_profile_items_and_they_start_proposed(profile_items, load_profile, profile_as) -> None:
    load_profile(profile_items)
    items = profile_as("observer").list_items()
    assert len(items) == 6 and {i.status.value for i in items} == {"proposed"}


def test_profile_and_spec_live_in_separate_folders(profile_items, load_profile, record: Path) -> None:
    load_profile(profile_items)
    assert (record / "profile" / "draft" / "proc-building-residential.json").exists()
    assert not (record / "spec").exists()


@pytest.mark.parametrize("role", ["assess_define", "configuration", "validation", "observer"])
def test_only_intake_and_people_write_the_profile(profile_items, profile_as, role: str) -> None:
    with pytest.raises(LifecycleError) as caught:
        profile_as(role).propose_item(profile_items[0])
    assert caught.value.rule == "propose"


def test_intake_may_not_write_spec_items(profile_as, record: Path) -> None:
    from epl_delivery.spec.store import FileSpecStore, Role

    fence = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "fence" / "items.json").read_text())
    with pytest.raises(LifecycleError):
        FileSpecStore(record, Role.intake).propose_item(fence[0])


def test_profile_items_are_never_built(profile_items, load_profile, profile_as) -> None:
    load_profile(profile_items)
    with pytest.raises(LifecycleError) as caught:
        profile_as("configuration").set_status("proc-building-residential", "built")
    assert caught.value.rule == "build"


def test_a_person_confirms_profile_items_as_their_owner(profile_items, load_profile, profile_as) -> None:
    load_profile(profile_items)
    confirmed = profile_as("person").confirm(["jur-example-county", "scope-permit"], as_owner="tyler", by="PM")
    assert {c.status.value for c in confirmed} == {"confirmed"}


# --- profile checks --------------------------------------------------------------------------


def _findings(store, check: str) -> list:
    return [f for f in store.validate() if f.check == check]


def test_the_fixture_with_full_coverage_passes(profile_items, load_profile, profile_as, coverage) -> None:
    load_profile(profile_items + coverage)
    assert profile_as("observer").validate() == []


def test_coverage_check_catches_a_missing_domain(profile_items, load_profile, profile_as, coverage) -> None:
    load_profile(profile_items + [c for c in coverage if c["id"] != "cov-fees"])
    findings = _findings(profile_as("observer"), "coverage_complete")
    assert [(f.item_id, f.field) for f in findings] == [("coverage", "fees")]


def test_evidence_check_catches_an_unknown_source(profile_items, load_profile, profile_as, coverage) -> None:
    _by_id(profile_items, "proc-building-residential")["evidence"]["refs"] = ["SRC-999"]
    load_profile(profile_items + coverage)
    findings = _findings(profile_as("observer"), "evidence_sources")
    assert [(f.item_id, f.field) for f in findings] == [("proc-building-residential", "evidence.refs")]


def test_evidence_check_refuses_confirmed_on_a_contextual_source_alone(
    profile_items, load_profile, profile_as, coverage
) -> None:
    _by_id(profile_items, "proc-building-residential")["evidence"]["refs"] = ["SRC-004"]
    load_profile(profile_items + coverage)
    findings = _findings(profile_as("observer"), "evidence_sources")
    assert [(f.item_id, f.field) for f in findings] == [("proc-building-residential", "evidence.state")]
    assert "contextual" in findings[0].message


def test_reference_check_catches_a_finding_for_a_missing_process(
    profile_items, load_profile, profile_as, coverage
) -> None:
    _by_id(profile_items, "find-building-residential-fees-permit-fee")["attributes"]["process"] = "proc-nothing"
    load_profile(profile_items + coverage)
    findings = _findings(profile_as("observer"), "references")
    assert [(f.item_id, f.field) for f in findings] == [
        ("find-building-residential-fees-permit-fee", "attributes.process")
    ]


def test_reference_check_catches_an_open_question_blocking_a_missing_item(
    profile_items, load_profile, profile_as, coverage
) -> None:
    _by_id(profile_items, "oq-building-residential-routing")["attributes"]["blocks"] = ["find-nothing"]
    load_profile(profile_items + coverage)
    findings = _findings(profile_as("observer"), "references")
    assert [(f.item_id, f.field) for f in findings] == [("oq-building-residential-routing", "attributes.blocks")]


def test_duplicate_check_catches_two_processes_with_one_name(profile_items, load_profile, profile_as, coverage) -> None:
    twin = json.loads(json.dumps(_by_id(profile_items, "proc-building-residential")))
    twin["id"] = "proc-building-residential-2"
    twin["attributes"]["process_id"] = "building-residential-2"
    load_profile(profile_items + coverage + [twin])
    assert {f.item_id for f in _findings(profile_as("observer"), "duplicates")} == {"proc-building-residential-2"}
