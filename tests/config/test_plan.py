"""Phase 5: `change-planning` orders a change set. It takes the items of an approved spec version and returns the
order to build them in, from the build tiers (docs: build-sequence) refined by each item's `depends_on`. It stops with
a clear message on a cycle, a dependency the tiers contradict, or a dependency that is not in the spec."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from epl_delivery.config import plan as planner

from tests.config.test_builders import record


def item(item_id: str, kind: str, depends_on: tuple[str, ...] = (), status: str = "confirmed", **attrs: Any):
    attributes = SimpleNamespace(**attrs)
    return SimpleNamespace(id=item_id, kind=kind, depends_on=list(depends_on),
                           status=SimpleNamespace(value=status), attributes=attributes)


def fee(item_id: str, **changes: Any):
    return item(item_id, "fee", library_fee_existing=None, library_fee_name="New fee", **changes)


def ids(result: planner.Plan) -> list[str]:
    return [step.item_id for step in result.steps]


def test_the_fence_spec_builds_in_the_tier_order(tmp_path: Path) -> None:
    def new_library_fees(items: list[dict[str, Any]]) -> None:
        for i in items:  # the shared record names existing library fees; this one names new ones, as the fixture does
            if i["kind"] == "fee":
                i["attributes"].pop("library_fee_existing", None)
                i["attributes"]["library_fee_name"] = f"New {i['id']}"[:50]

    store = record(tmp_path, new_library_fees)
    result = planner.plan(store.list_items(version=1))
    assert result.problems == []
    kinds = [s.kind for s in result.steps]
    tiers = [planner.TIER[k] for k in kinds]
    assert tiers == sorted(tiers)  # a library object before its template, the permit type last
    assert kinds[-1] == "permit_type" and kinds.count("fee") == 4 and kinds.count("fee_template") == 2


def test_items_with_no_operation_are_listed_as_skipped_with_the_reason(tmp_path: Path) -> None:
    result = planner.plan(record(tmp_path).list_items(version=1))
    reasons = dict(result.skipped)
    assert "wc-fence-sample-residential" in reasons and "built with" in reasons["wc-fence-sample-residential"]
    assert "cf-fence-material" in reasons
    # every fence fee names an existing library fee in the shared record, so none has a library fee to create
    assert "fee-fence-sample-permit" in reasons and "existing library fee" in reasons["fee-fence-sample-permit"]
    assert "ft-fence-sample-fees" in ids(result)


def test_an_item_already_built_is_skipped_so_a_second_run_writes_nothing() -> None:
    built = item("it-a", "inspection_type", status="built")
    todo = item("it-b", "inspection_type")
    result = planner.plan([built, todo])
    assert ids(result) == ["it-b"]
    assert dict(result.skipped)["it-a"] == "already built"


def test_only_confirmed_items_are_planned() -> None:
    result = planner.plan([item("it-a", "inspection_type", status="proposed")])
    assert ids(result) == [] and "not confirmed" in dict(result.skipped)["it-a"]


def test_depends_on_orders_items_inside_a_tier() -> None:
    result = planner.plan([item("it-1", "inspection_type", depends_on=("it-2",)), item("it-2", "inspection_type")])
    assert ids(result) == ["it-2", "it-1"]
    assert result.steps[0].after == [] and result.steps[1].after == ["it-2"]


def test_an_unrelated_item_keeps_the_spec_order() -> None:
    result = planner.plan([item("it-c", "inspection_type"), item("it-a", "inspection_type"),
                           item("it-b", "inspection_type")])
    assert ids(result) == ["it-c", "it-a", "it-b"]


def test_a_cycle_is_named_and_nothing_is_planned() -> None:
    result = planner.plan([item("it-1", "inspection_type", depends_on=("it-2",)),
                           item("it-2", "inspection_type", depends_on=("it-1",))])
    assert result.steps == [] and len(result.problems) == 1
    assert "cycle" in result.problems[0] and "it-1" in result.problems[0] and "it-2" in result.problems[0]


def test_a_dependency_the_build_order_contradicts_is_refused() -> None:
    result = planner.plan([item("ft-1", "fee_template"), item("it-1", "inspection_type", depends_on=("ft-1",))])
    assert result.steps == []
    assert "it-1" in result.problems[0] and "ft-1" in result.problems[0] and "before" in result.problems[0]


def test_a_dependency_missing_from_the_spec_is_refused() -> None:
    result = planner.plan([item("it-1", "inspection_type", depends_on=("it-gone",))])
    assert result.steps == [] and "it-gone" in result.problems[0] and "not in the spec" in result.problems[0]


def test_a_dependency_on_an_item_that_is_not_built_by_an_operation_is_noted_not_refused() -> None:
    result = planner.plan([item("wc-1", "work_class", permit_type="pt-1"),
                           item("it-1", "inspection_type", depends_on=("wc-1",))])
    assert result.problems == [] and ids(result) == ["it-1"]


def test_a_dependency_on_a_skipped_item_does_not_block() -> None:
    result = planner.plan([item("it-1", "inspection_type", status="built"),
                           item("it-2", "inspection_type", depends_on=("it-1",))])
    assert ids(result) == ["it-2"] and result.steps[0].after == []


def test_a_fee_template_that_is_not_new_is_skipped() -> None:
    result = planner.plan([item("ft-1", "fee_template", action="existing", name="Existing")])
    assert ids(result) == [] and "not new" in dict(result.skipped)["ft-1"]


def test_each_step_names_its_operation() -> None:
    result = planner.plan([fee("fee-1"), item("it-1", "inspection_type"), item("rt-1", "review_type"),
                           item("pl-1", "pick_list")])
    assert {s.item_id: s.operation for s in result.steps} == {
        "fee-1": "library-fee-create", "it-1": "inspection-type-create", "rt-1": "review-type-create",
        "pl-1": "combo-box-template-create"}


def test_a_decision_item_is_not_a_configuration_change() -> None:
    result = planner.plan([item("dec-1", "decision")])
    assert ids(result) == [] and dict(result.skipped)["dec-1"]


@pytest.mark.parametrize("kind", ["permit_type", "workflow", "custom_field_layout", "fee_template"])
def test_every_kind_with_an_operation_has_a_tier(kind: str) -> None:
    assert kind in planner.TIER


def test_a_validated_item_is_already_built() -> None:
    result = planner.plan([item("it-1", "inspection_type", status="validated")])
    assert result.steps == [] and result.skipped == [("it-1", "already built")]


def test_a_change_logged_for_an_unbuilt_item_is_reported_and_not_planned_again() -> None:
    result = planner.plan([item("it-1", "inspection_type"), item("it-2", "inspection_type")],
                          logged={"it-1": "cs-0001"})
    assert ids(result) == ["it-2"]
    (skipped,) = result.skipped
    assert skipped[0] == "it-1"
    assert "cs-0001" in skipped[1] and "mark it built" in skipped[1] and "do not rebuild" in skipped[1]
