"""Phase 4d: `review-type-create` builds a review (submittal) type with the rows the application writes with it: its
Receive Submittal workflow action, two system task rows and its links to existing item review types. Offline checks:
the builder and the shipped catalog entry. The live apply and void are in tests/live/test_epl_config_live.py."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from epl_delivery.catalog import loader
from epl_delivery.config import builders
from epl_delivery.spec.models import ReviewTypeAttributes

from tests.config.test_builders import AUTHOR, build, record

REVIEW = "rt-fence-plan-review"


def with_review(**changes: Any):
    def mutate(items: list[dict[str, Any]]) -> None:
        for item in items:
            if item["id"] == REVIEW:
                item["attributes"].update(changes)

    return mutate


def built(tmp_path: Path, **changes: Any):
    return build(record(tmp_path, with_review(**changes)), REVIEW)


def test_a_review_type_item_becomes_the_operations_values(tmp_path: Path) -> None:
    result = built(tmp_path)
    assert result.operation == "review-type-create"
    values = result.values
    assert (values["Name"], values["ChangedBy"], values["Description"], values["DaysUntilDue"]) == (
        "Fence Plan Review", AUTHOR, "", "")
    assert [(t["task_type"]) for t in values["SystemTasks"]] == [2, 3]
    assert [(r["name"], r["auto_add"], r["priority"]) for r in values["ItemReviews"]] == [("Zoning", 1, 1)]
    loader.load().get(result.operation).bind(values, "apply")  # the values satisfy the operation's own types


def test_description_days_and_item_review_order_are_carried(tmp_path: Path) -> None:
    result = built(tmp_path, description="Reviews a fence plan", days_until_due=15,
                   item_reviews=[{"name": "Zoning", "auto_add": True}, {"name": "Building", "auto_add": False}])
    values = result.values
    assert (values["Description"], values["DaysUntilDue"]) == ("Reviews a fence plan", "15")
    assert [(r["name"], r["auto_add"], r["priority"]) for r in values["ItemReviews"]] == [
        ("Zoning", 1, 1), ("Building", 0, 2)]


def test_ids_are_stable_and_distinct(tmp_path: Path) -> None:
    first = built(tmp_path).values
    store = record(tmp_path / "again", with_review())
    assert first == build(store, REVIEW).values
    ids = [first["ReviewTypeId"], first["ActionId"]] + [t["id"] for t in first["SystemTasks"]] + [
        r["bridge_id"] for r in first["ItemReviews"]]
    assert len(set(ids)) == len(ids) and all(str(uuid.UUID(i)) == i for i in ids)
    assert build(store, REVIEW, env="client-test").values["ReviewTypeId"] != first["ReviewTypeId"]


def test_a_review_type_with_no_item_review_is_refused(tmp_path: Path) -> None:
    with pytest.raises(builders.BuildRefused, match="item review"):
        built(tmp_path, item_reviews=[])


def test_two_item_reviews_with_the_same_name_are_refused(tmp_path: Path) -> None:
    with pytest.raises(builders.BuildRefused, match="same name"):
        built(tmp_path, item_reviews=[{"name": "Zoning", "auto_add": True}, {"name": "ZONING", "auto_add": False}])


def test_days_until_due_must_be_a_whole_number_of_days_from_zero() -> None:
    ReviewTypeAttributes(name="X", days_until_due=0)
    with pytest.raises(ValueError, match="days_until_due"):
        ReviewTypeAttributes(name="X", days_until_due=-1)


def test_the_shipped_catalog_has_the_operation_as_a_draft() -> None:
    entry = loader.load().get("review-type-create")
    assert (entry.kind, entry.status) == ("review_type", "draft")
    assert {w.table for w in entry.writes} == {
        "PLSUBMITTALTYPE", "WFACTION", "SYSTEMTASKTYPESUBMITTALTYPE", "PLSUBMITTALTYPEITEMREVIEWTYPEX"}
    assert builders.OPERATIONS["review_type"] == "review-type-create"
