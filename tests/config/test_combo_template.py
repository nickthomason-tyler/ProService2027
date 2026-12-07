"""Phase 4d: `combo-box-template-create` builds a combo box template (the library list of values a combo box field
uses) from a spec pick list item. Offline checks: the builder, the layout builder that now finds the template by name,
and the shipped catalog entry. The live apply and void are in tests/live/test_epl_config_live.py."""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from epl_delivery.catalog import loader
from epl_delivery.config import builders

from tests.config.test_builders import AUTHOR, build, layout_record, record

PICK_LIST = "pl-fence-materials"
LAYOUT = "lay-fence-sample"


def test_a_pick_list_item_becomes_the_templates_values(tmp_path: Path) -> None:
    result = build(record(tmp_path), PICK_LIST)
    assert result.operation == "combo-box-template-create"
    values = result.values
    assert (values["Name"], values["ChangedBy"]) == ("Fence Materials", AUTHOR)
    assert [(i["value"], i["order"]) for i in values["Items"]] == [("Wood", 1), ("Vinyl", 2)]
    loader.load().get(result.operation).bind(values, "apply")  # the values satisfy the operation's own types


def test_values_come_out_in_their_stated_order_whatever_the_item_order(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for item in items:
            if item["id"] == PICK_LIST:
                item["attributes"]["values"] = [{"value": "Vinyl", "order": 2}, {"value": "Wood", "order": 1}]

    values = build(record(tmp_path, mutate), PICK_LIST).values
    assert [i["value"] for i in values["Items"]] == ["Wood", "Vinyl"]


def test_ids_are_stable_distinct_and_differ_by_environment(tmp_path: Path) -> None:
    store = record(tmp_path)
    first, second = build(store, PICK_LIST).values, build(store, PICK_LIST).values
    assert first == second
    ids = [first["TemplateId"]] + [i["id"] for i in first["Items"]]
    assert len(set(ids)) == len(ids) == 3 and all(str(uuid.UUID(i)) == i for i in ids)
    other = build(store, PICK_LIST, env="client-test").values
    assert other["TemplateId"] != first["TemplateId"]


def test_the_shipped_catalog_has_the_operation_as_a_draft() -> None:
    entry = loader.load().get("combo-box-template-create")
    assert (entry.kind, entry.status) == ("pick_list", "draft")
    assert {w.table for w in entry.writes} == {"CUSTOMFIELDTEMPLATE", "CUSTOMFIELDTEMPLATEITEM"}
    assert builders.OPERATIONS["pick_list"] == "combo-box-template-create"


# --- a layout finds a created template by the pick list item's name -----------------------------------

def test_a_combo_box_over_a_pick_list_item_uses_the_items_name_as_its_template(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for item in items:
            if item["id"] == "cf-fence-material":
                item["attributes"].pop("pick_list_existing")
                item["attributes"]["pick_list"] = PICK_LIST

    built = build(layout_record(tmp_path, mutate), LAYOUT)
    combo = [f for f in built.values["Fields"] if f["control_type"] == 2]
    assert [f["template"] for f in combo] == ["Fence Materials"]


class _Store:
    """A store holding one item, for the builder's own guards (the spec refuses these before approval)."""

    def __init__(self, kind: str) -> None:
        self.item = SimpleNamespace(kind=kind, attributes=SimpleNamespace(name="A List"))

    def get_item(self, item_id: str, version: int) -> SimpleNamespace:
        if item_id != "pl-here":
            raise KeyError(item_id)
        return self.item


def test_a_missing_pick_list_item_is_refused_by_the_builder_itself() -> None:
    with pytest.raises(builders.BuildRefused, match="pl-gone"):
        builders._pick_list_name(_Store("pick_list"), "pl-gone", 1, "cf-x")


def test_an_item_that_is_not_a_pick_list_is_refused_by_the_builder_itself() -> None:
    with pytest.raises(builders.BuildRefused, match="not a pick_list"):
        builders._pick_list_name(_Store("workflow"), "pl-here", 1, "cf-x")
    assert builders._pick_list_name(_Store("pick_list"), "pl-here", 1, "cf-x") == "A List"


def test_a_combo_box_naming_both_an_item_and_an_existing_template_is_refused(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for item in items:
            if item["id"] == "cf-fence-material":
                item["attributes"]["pick_list"] = PICK_LIST  # pick_list_existing is also set

    with pytest.raises(builders.BuildRefused, match="both"):
        build(layout_record(tmp_path, mutate), LAYOUT)
