"""Phase 2: the store enforces the lifecycle table in docs/ARCHITECTURE.md by role.

Every refusal names the rule it applied, so an agent knows why it was stopped.
"""

from __future__ import annotations

import pytest
from epl_delivery.spec.store import LifecycleError

ITEM = "it-final-fence"


def _change(item_id: str = ITEM, version: int = 1) -> dict:
    return {
        "change_set_id": "cs-0001", "spec_item_id": item_id, "spec_version": version,
        "tool": "tyl_epl_config_inspection_type_create", "parameters": {"name": "Final Fence"},
        "environment": "echo-sandbox", "before_snapshot": {"rows": 0}, "after_snapshot": {"rows": 1},
        "rows_expected": 1, "rows_changed": 1, "timestamp": "2026-12-01T10:00:00Z",
        "agent_role": "configuration",
    }


def _result(passed: bool = True, evidence: bool = True, item_id: str = ITEM, version: int = 1) -> dict:
    return {
        "spec_item_id": item_id, "spec_version": version, "check": "state",
        "expected": {"name": "Final Fence"}, "observed": {"name": "Final Fence"}, "passed": passed,
        "evidence": [{"kind": "query", "reference": "IN-1 run 2026-12-01"}] if evidence else [],
        "attempt": 1, "timestamp": "2026-12-01T11:00:00Z",
    }


def _refused(rule: str, call) -> None:
    with pytest.raises(LifecycleError) as caught:
        call()
    assert caught.value.rule == rule, str(caught.value)
    assert rule in str(caught.value)


# --- proposing and editing -------------------------------------------------------------------

def test_intake_may_not_propose_a_spec_item(fence_items, store_as) -> None:
    _refused("propose", lambda: store_as("intake").propose_item(fence_items[0]))


def test_observer_may_not_propose(fence_items, store_as) -> None:
    _refused("propose", lambda: store_as("observer").propose_item(fence_items[0]))


def test_assess_define_may_propose(fence_items, store_as) -> None:
    item = store_as("assess_define").propose_item(fence_items[0])
    assert item.status.value == "proposed"


@pytest.mark.parametrize("role", ["configuration", "validation", "intake", "observer"])
def test_only_assess_define_and_people_may_edit(loaded, store_as, role: str) -> None:
    item = store_as("observer").get_item(ITEM).model_dump(mode="json")
    item["attributes"]["description"] = "edited"
    _refused("edit", lambda: store_as(role).update_item(item))


def test_proposing_an_existing_id_is_refused(loaded, fence_items, store_as) -> None:
    _refused("propose", lambda: store_as("person").propose_item(fence_items[0]))


# --- confirming ------------------------------------------------------------------------------

def test_only_a_person_may_confirm(loaded, store_as) -> None:
    _refused("confirm", lambda: store_as("assess_define").confirm([ITEM], as_owner="client", by="Agent"))


def test_the_owner_must_confirm(loaded, store_as) -> None:
    _refused("confirm", lambda: store_as("person").confirm([ITEM], as_owner="tyler", by="Test Person"))


def test_set_status_cannot_confirm(loaded, store_as) -> None:
    _refused("confirm", lambda: store_as("assess_define").set_status(ITEM, "confirmed"))


def test_set_status_cannot_return_an_item_to_proposed(approved, store_as) -> None:
    _refused("edit", lambda: store_as("assess_define").set_status(ITEM, "proposed"))


# --- approving -------------------------------------------------------------------------------

def test_approval_needs_every_item_confirmed(loaded, store_as) -> None:
    _refused("approve", lambda: store_as("person").approve(by="Test Person"))


@pytest.mark.parametrize("role", ["assess_define", "configuration", "validation", "intake", "observer"])
def test_only_a_person_may_approve(loaded, confirm_all, store_as, role: str) -> None:
    confirm_all()
    _refused("approve", lambda: store_as(role).approve(by="Agent"))


# --- building --------------------------------------------------------------------------------

def test_only_configuration_may_mark_built(approved, store_as) -> None:
    store_as("configuration").log_change(_change())
    _refused("build", lambda: store_as("validation").set_status(ITEM, "built"))


def test_built_needs_a_change_log_entry_at_the_approved_version(approved, store_as) -> None:
    _refused("build", lambda: store_as("configuration").set_status(ITEM, "built"))


def test_built_needs_the_item_in_an_approved_version(loaded, confirm_all, store_as) -> None:
    confirm_all()
    _refused("build", lambda: store_as("configuration").set_status(ITEM, "built"))


def test_change_log_must_name_the_latest_approved_version(approved, store_as) -> None:
    _refused("log_change", lambda: store_as("configuration").log_change(_change(version=2)))


def test_only_configuration_may_log_a_change(approved, store_as) -> None:
    _refused("log_change", lambda: store_as("validation").log_change(_change()))


def test_configuration_builds_after_logging_a_change(approved, store_as) -> None:
    store_as("configuration").log_change(_change())
    assert store_as("configuration").set_status(ITEM, "built").status.value == "built"


# --- validating ------------------------------------------------------------------------------

@pytest.fixture
def built(approved, store_as) -> None:
    store_as("configuration").log_change(_change())
    store_as("configuration").set_status(ITEM, "built")


def test_only_validation_may_record_a_result(built, store_as) -> None:
    _refused("record_result", lambda: store_as("configuration").record_result(_result()))


def test_only_validation_may_mark_validated(built, store_as) -> None:
    store_as("validation").record_result(_result())
    _refused("validate", lambda: store_as("configuration").set_status(ITEM, "validated"))


def test_validated_needs_a_result(built, store_as) -> None:
    _refused("validate", lambda: store_as("validation").set_status(ITEM, "validated"))


def test_validated_needs_every_result_passed(built, store_as) -> None:
    store_as("validation").record_result(_result())
    store_as("validation").record_result(_result(passed=False))
    _refused("validate", lambda: store_as("validation").set_status(ITEM, "validated"))


def test_validated_needs_evidence(built, store_as) -> None:
    store_as("validation").record_result(_result(evidence=False))
    _refused("validate", lambda: store_as("validation").set_status(ITEM, "validated"))


def test_validated_cannot_skip_built(approved, store_as) -> None:
    store_as("validation").record_result(_result())
    _refused("validate", lambda: store_as("validation").set_status(ITEM, "validated"))


def test_validation_marks_validated_with_passing_evidence(built, store_as) -> None:
    store_as("validation").record_result(_result())
    assert store_as("validation").set_status(ITEM, "validated").status.value == "validated"


def test_editing_a_built_item_returns_it_to_proposed(built, store_as) -> None:
    item = store_as("observer").get_item(ITEM).model_dump(mode="json")
    item["attributes"]["description"] = "edited after build"
    updated = store_as("assess_define").update_item(item)
    assert updated.status.value == "proposed"
    assert updated.version == 2
