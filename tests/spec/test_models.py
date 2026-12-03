"""Phase 2: spec records are validated against their models, with field-level messages."""

from __future__ import annotations

from decimal import Decimal

import pytest
from epl_delivery.spec import models


def _errors(data: dict) -> list[models.FieldError]:
    with pytest.raises(models.SpecValidationError) as caught:
        models.parse_item(data)
    return caught.value.errors


def _by_id(items: list[dict], item_id: str) -> dict:
    return next(i for i in items if i["id"] == item_id)


def test_every_fence_item_parses(fence_items: list[dict]) -> None:
    parsed = [models.parse_item(item) for item in fence_items]
    # The fence fixture covers every configuration kind; decisions are A&D items (Phase 9), not configuration.
    assert {p.kind for p in parsed} == set(models.CONFIGURATION_KINDS) == set(models.KINDS) - {"decision"}


def test_fee_template_name_over_30_characters_is_rejected_with_the_field(fence_items: list[dict]) -> None:
    item = _by_id(fence_items, "ft-fence-sample-fees")
    item["attributes"]["name"] = "F" * 31
    errors = _errors(item)
    assert [e.field for e in errors] == ["attributes.name"]
    assert "30" in errors[0].message


def test_unknown_kind_is_rejected(fence_items: list[dict]) -> None:
    item = _by_id(fence_items, "it-final-fence")
    item["kind"] = "parcel"
    assert [e.field for e in _errors(item)] == ["kind"]


def test_bad_id_is_rejected(fence_items: list[dict]) -> None:
    item = _by_id(fence_items, "it-final-fence")
    item["id"] = "Final Fence!"
    assert "id" in [e.field for e in _errors(item)]


def test_unknown_field_is_rejected(fence_items: list[dict]) -> None:
    item = _by_id(fence_items, "it-final-fence")
    item["attributes"]["colour"] = "blue"
    assert [e.field for e in _errors(item)] == ["attributes.colour"]


def test_currency_rate_is_parsed(fence_items: list[dict]) -> None:
    fee = models.parse_item(_by_id(fence_items, "fee-fence-sample-plan-review"))
    assert fee.attributes.rate == Decimal("25.00")


def test_combo_box_needs_a_pick_list(fence_items: list[dict]) -> None:
    item = _by_id(fence_items, "cf-fence-material")
    del item["attributes"]["pick_list"]
    errors = _errors(item)
    assert errors and errors[0].field.startswith("attributes")
    assert "pick list" in errors[0].message


def test_sub_record_is_refused_on_a_generic_action(fence_items: list[dict]) -> None:
    item = _by_id(fence_items, "wf-fence-sample")
    action = item["attributes"]["steps"][0]["actions"][0]
    action["action_type"] = "Generic Action"
    errors = _errors(item)
    assert errors and "sub_record" in errors[0].message


def test_duplicate_step_orders_are_rejected(fence_items: list[dict]) -> None:
    item = _by_id(fence_items, "wf-fence-sample")
    item["attributes"]["steps"][1]["order"] = 1
    assert "order" in _errors(item)[0].message


def test_change_log_entry_requires_non_negative_row_counts() -> None:
    with pytest.raises(models.SpecValidationError) as caught:
        models.parse_change_entry({
            "change_set_id": "cs-1", "spec_item_id": "it-final-fence", "spec_version": 1, "tool": "t",
            "parameters": {}, "environment": "echo-sandbox", "before_snapshot": {}, "after_snapshot": {},
            "rows_expected": 1, "rows_changed": -1, "timestamp": "2026-12-01T00:00:00Z",
            "agent_role": "configuration",
        })
    assert [e.field for e in caught.value.errors] == ["rows_changed"]


def test_test_result_check_must_be_state_or_e2e() -> None:
    with pytest.raises(models.SpecValidationError) as caught:
        models.parse_test_result({
            "spec_item_id": "it-final-fence", "spec_version": 1, "check": "vibes", "expected": "x",
            "observed": "x", "passed": True, "evidence": [{"kind": "query", "reference": "q1"}],
            "attempt": 1, "timestamp": "2026-12-01T00:00:00Z",
        })
    assert [e.field for e in caught.value.errors] == ["check"]
