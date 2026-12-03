"""Phase 9 (D34, docs/design/spec-authoring.md sections 3 to 7): spec items carry evidence, the profile items
they came from, fit-gap and notes; values the sources do not give are TBD only while a decision blocks
them; decisions are a spec kind; findings have a severity; and the six model gaps are filled."""

from __future__ import annotations

import copy

import pytest
from epl_delivery.spec.models import SpecValidationError, parse_item
from epl_delivery.spec.store import FileSpecStore, LifecycleError, Role
from epl_delivery.spec.validate import validate_spec


def _by_kind(items: list[dict], kind: str) -> dict:
    return copy.deepcopy(next(i for i in items if i["kind"] == kind))


def _decision(item_id: str = "dec-fee-rate", blocks: list[str] | None = None, **attributes: object) -> dict:
    return {
        "id": item_id, "kind": "decision", "owner": "client", "process": "Fence permitting",
        "confidence": "low", "source": {"type": "document", "reference": "SRC-008 p.4", "captured": "2026-12-02"},
        "attributes": {"question": "What is the fence permit fee in FY 2027?", "decision_kind": "missing_value",
                       "party": "client", "blocks": blocks or [], **attributes},
    }


def _errors(findings: list) -> list:
    return [f for f in findings if f.severity == "error"]


# --- traceability --------------------------------------------------------------------------------

def test_a_spec_item_carries_evidence_derived_from_fit_gap_and_notes(fence_items) -> None:
    item = _by_kind(fence_items, "permit_type")
    item.update(evidence={"state": "Inferred", "refs": ["SRC-008"], "rationale": "fee line 12 names it"},
                confidence="medium", derived_from=["find-fence-permit-type"], notes="Asked in workshop 1",
                fit_gap={"status": "need", "reason": "No fence permit type in the baseline"})
    parsed = parse_item(item)
    assert parsed.evidence.state == "Inferred" and parsed.derived_from == ["find-fence-permit-type"]
    assert parsed.fit_gap.status == "need" and parsed.notes == "Asked in workshop 1"


def test_confidence_follows_the_evidence_state_when_evidence_is_given(fence_items) -> None:
    item = _by_kind(fence_items, "permit_type")
    item.update(evidence={"state": "Inferred", "refs": ["SRC-008"], "rationale": "x"}, confidence="high")
    with pytest.raises(SpecValidationError, match="confidence"):
        parse_item(item)


def test_a_value_read_from_an_environment_has_source_type_epl(fence_items) -> None:
    item = _by_kind(fence_items, "inspection_type")
    item["source"] = {"type": "epl", "reference": "echo-sandbox IMINSPECTIONTYPE", "captured": "2026-12-02"}
    assert parse_item(item).source.type.value == "epl"


@pytest.mark.parametrize("fit_gap, match", [
    ({"status": "gap"}, "reason"),
    ({"status": "have", "baseline_ref": "baseline PMPERMITTYPE Fence", "baseline_value": "FNC",
      "client_value": "FEN"}, "reason"),
    ({"status": "departed"}, "status"),
])
def test_a_gap_or_a_departure_needs_its_reason(fence_items, fit_gap: dict, match: str) -> None:
    item = _by_kind(fence_items, "permit_type")
    item["fit_gap"] = fit_gap
    with pytest.raises(SpecValidationError, match=match):
        parse_item(item)


# --- TBD and decisions ---------------------------------------------------------------------------

def test_a_missing_rate_is_an_error_unless_it_is_marked_tbd(fence_items) -> None:
    fee = _by_kind(fence_items, "fee")
    fee["attributes"]["rate"] = None
    items = [i for i in fence_items if i["id"] != fee["id"]] + [fee]
    assert any(f.check == "required_values" and f.severity == "error" for f in validate_spec(items))
    fee["tbd"] = ["attributes.rate"]
    found = {f.check: f for f in validate_spec(items)}
    assert found["tbd_needs_decision"].severity == "error"


def test_a_tbd_value_blocked_by_an_open_decision_is_a_warning_only(fence_items) -> None:
    fee = _by_kind(fence_items, "fee")
    fee["attributes"]["rate"] = None
    fee["tbd"] = ["attributes.rate"]
    items = [i for i in fence_items if i["id"] != fee["id"]] + [fee, _decision(blocks=[fee["id"]])]
    findings = validate_spec(items)
    assert _errors(findings) == []
    assert [f.check for f in findings if f.item_id == fee["id"]] == ["tbd"]


def test_tbd_must_name_an_empty_field(fence_items) -> None:
    fee = _by_kind(fence_items, "fee")
    fee["tbd"] = ["attributes.rate"]
    items = [i for i in fence_items if i["id"] != fee["id"]] + [fee, _decision(blocks=[fee["id"]])]
    assert any(f.check == "tbd" and f.severity == "error" for f in validate_spec(items))


@pytest.mark.parametrize("attributes, match", [
    ({"state": "answered"}, "answer"),
    ({"state": "deferred"}, "defer_reason"),
    ({"state": "open", "answer": "75 dollars"}, "open"),
    ({"party": "everyone"}, "party"),
])
def test_a_decision_states_its_answer_or_its_reason(attributes: dict, match: str) -> None:
    with pytest.raises(SpecValidationError, match=match):
        parse_item(_decision(**attributes))


def test_a_decision_blocks_only_items_in_the_spec(fence_items) -> None:
    findings = validate_spec(fence_items + [_decision(blocks=["no-such-item"])])
    assert any(f.check == "references" and f.item_id == "dec-fee-rate" for f in findings)


def test_an_answered_decision_needs_a_persons_confirmation(fence_items) -> None:
    decision = _decision(state="answered", answer="75 dollars")
    findings = validate_spec(fence_items + [decision])
    assert any(f.check == "decision_answered_by_person" for f in _errors(findings))


def test_an_item_an_open_decision_blocks_cannot_be_confirmed(fence_items, load, store_as) -> None:
    load(fence_items)
    fee_id = _by_kind(fence_items, "fee")["id"]
    FileSpecStore(store_as("person").record, Role.assess_define).propose_item(_decision(blocks=[fee_id]))
    person = store_as("person")
    with pytest.raises(LifecycleError, match="dec-fee-rate"):
        person.confirm([fee_id], as_owner=_by_kind(fence_items, "fee")["owner"], by="Client SME")


def test_a_person_answers_a_decision_and_then_the_item_can_be_confirmed(fence_items, load, store_as) -> None:
    load(fence_items)
    fee = _by_kind(fence_items, "fee")
    FileSpecStore(store_as("person").record, Role.assess_define).propose_item(_decision(blocks=[fee["id"]]))
    person = store_as("person")
    person.answer_decision("dec-fee-rate", answer="75 dollars, adopted FY 2027", by="Client SME")
    decision = person.get_item("dec-fee-rate")
    assert (decision.status.value, decision.attributes.state) == ("confirmed", "answered")
    assert decision.confirmation.by == "Client SME"
    person.confirm([fee["id"]], as_owner=fee["owner"], by="Client SME")


def test_only_a_person_answers_or_defers_a_decision(fence_items, load, store_as) -> None:
    load(fence_items)
    agent = FileSpecStore(store_as("person").record, Role.assess_define)
    agent.propose_item(_decision())
    with pytest.raises(LifecycleError, match="person"):
        agent.answer_decision("dec-fee-rate", answer="x", by="agent")
    with pytest.raises(LifecycleError, match="person"):
        agent.defer_decision("dec-fee-rate", reason="x", by="agent")


# --- severity and Gate 2 ---------------------------------------------------------------------------

def test_the_fence_spec_has_no_errors(fence_items) -> None:
    assert _errors(validate_spec(fence_items)) == []


def test_approval_refuses_a_spec_that_still_holds_a_tbd(fence_items, load, store_as) -> None:
    fee = _by_kind(fence_items, "fee")
    fee["attributes"]["rate"] = None
    fee["tbd"] = ["attributes.rate"]
    load([i for i in fence_items if i["id"] != fee["id"]] + [fee])
    person = store_as("person")
    person.confirm([i["id"] for i in fence_items if i["owner"] == "tyler"], as_owner="tyler", by="PM")
    person.confirm([i["id"] for i in fence_items if i["owner"] == "client"], as_owner="client", by="SME")
    with pytest.raises(LifecycleError, match="TBD"):
        person.approve(by="Nick")


# --- the profile the spec came from --------------------------------------------------------------

def test_process_and_derived_from_are_checked_against_the_profile(fence_items) -> None:
    item = _by_kind(fence_items, "permit_type")
    item["derived_from"] = ["find-missing"]
    profile = {"process_ids": {"fence"}, "item_ids": {"find-fence"}}
    findings = validate_spec([item], profile=profile)
    checks = {(f.check, f.field) for f in _errors(findings)}
    assert ("process", "process") in checks and ("derived_from", "derived_from") in checks
    item["process"], item["derived_from"] = "fence", ["find-fence"]
    assert not [f for f in validate_spec([item], profile=profile) if f.check in ("process", "derived_from")]


# --- model gaps (design section 7) ---------------------------------------------------------------

def test_a_permit_type_has_default_statuses_and_required_documents(fence_items) -> None:
    item = _by_kind(fence_items, "permit_type")
    item["attributes"].update(default_status_existing="Submitted", default_online_status_existing="Pending",
                              required_documents=["Site plan", "Property survey"])
    attributes = parse_item(item).attributes
    assert attributes.default_status_existing == "Submitted" and attributes.required_documents == [
        "Site plan", "Property survey"]


def test_a_label_control_holds_no_data(fence_items) -> None:
    field = _by_kind(fence_items, "custom_field")
    field["attributes"].update(control_type="Label", label="Fence details", field_type=None, required=False,
                               pick_list=None, pick_list_existing=None, feeds_fee=False)
    assert parse_item(field).attributes.control_type == "Label"
    field["attributes"]["required"] = True
    with pytest.raises(SpecValidationError, match="Label"):
        parse_item(field)


def test_a_sub_permit_action_names_its_target_work_class(fence_items) -> None:
    workflow = _by_kind(fence_items, "workflow")
    action = workflow["attributes"]["steps"][0]["actions"][0]
    action.update(action_type="Create Sub Permit", sub_record=None, sub_record_existing="Electrical",
                  sub_permit_work_class="wc-missing")
    findings = validate_spec([i for i in fence_items if i["id"] != workflow["id"]] + [workflow])
    assert any(f.check == "references" and "sub_permit_work_class" in f.field for f in findings)


def test_a_target_work_class_is_only_for_a_sub_permit_action(fence_items) -> None:
    workflow = _by_kind(fence_items, "workflow")
    workflow["attributes"]["steps"][0]["actions"][0]["sub_permit_work_class"] = "wc-x"
    with pytest.raises(SpecValidationError, match="Create Sub Permit"):
        parse_item(workflow)
