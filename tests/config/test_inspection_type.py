"""Phase 4d: `inspection-type-create` builds an inspection type with the rows the application writes with it: its
Inspection workflow action and its role security (through the application's own procedure). Offline checks: the
builder and the shipped catalog entry. The live apply and void are in tests/live/test_epl_config_live.py."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest
from epl_delivery.catalog import loader
from epl_delivery.config import builders
from epl_delivery.spec.models import InspectionTypeAttributes

from tests.config.test_builders import AUTHOR, build, record

INSPECTION = "it-final-fence"


def with_inspection(**changes: Any):
    def mutate(items: list[dict[str, Any]]) -> None:
        for item in items:
            if item["id"] == INSPECTION:
                item["attributes"].update(changes)
                for key in [k for k, v in changes.items() if v is None]:
                    item["attributes"].pop(key)

    return mutate


def built(tmp_path: Path, **changes: Any):
    changes = {"department": "Building", **changes}
    return build(record(tmp_path, with_inspection(**changes)), INSPECTION)


def test_an_inspection_type_item_becomes_the_operations_values(tmp_path: Path) -> None:
    result = built(tmp_path, description="Final inspection of a fence")
    assert result.operation == "inspection-type-create"
    values = result.values
    assert (values["Name"], values["ChangedBy"], values["Description"]) == (
        "Final Fence", AUTHOR, "Final inspection of a fence")
    assert (values["DepartmentName"], values["GroupName"]) == ("Building", "Building")
    loader.load().get(result.operation).bind(values, "apply")  # the values satisfy the operation's own types


def test_a_stated_group_replaces_the_department_as_the_group(tmp_path: Path) -> None:
    values = built(tmp_path, department="Building", inspection_group="Electrical").values
    assert (values["DepartmentName"], values["GroupName"]) == ("Building", "Electrical")


def test_a_missing_description_is_passed_as_empty(tmp_path: Path) -> None:
    assert built(tmp_path).values["Description"] == ""


def test_ids_are_stable_and_distinct(tmp_path: Path) -> None:
    first = built(tmp_path).values
    assert first == built(tmp_path / "again").values
    ids = [first["InspectionTypeId"], first["ActionId"]]
    assert len(set(ids)) == 2 and all(str(uuid.UUID(i)) == i for i in ids)
    other = build(record(tmp_path / "other", with_inspection(department="Building")), INSPECTION, env="client-test")
    assert other.values["InspectionTypeId"] != first["InspectionTypeId"]


def test_an_inspection_type_with_no_department_is_refused(tmp_path: Path) -> None:
    with pytest.raises(builders.BuildRefused, match="department"):
        build(record(tmp_path), INSPECTION)  # the shared fixture states none


def test_the_group_text_is_limited_to_one_hundred_characters() -> None:
    InspectionTypeAttributes(name="X", department="D", inspection_group="x" * 100)
    with pytest.raises(ValueError, match="inspection_group"):
        InspectionTypeAttributes(name="X", department="D", inspection_group="x" * 101)


def test_the_shipped_catalog_has_the_operation_as_a_draft() -> None:
    entry = loader.load().get("inspection-type-create")
    assert (entry.kind, entry.status) == ("inspection_type", "draft")
    assert {w.table for w in entry.writes} == {"IMINSPECTIONTYPE", "WFACTION", "ROLERECORDTYPEXREF"}
    assert [(c["name"], c["args"]["@MODULERECORDTYPEID"]) for c in entry.procedures] == [
        ("SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE", 4)]
    assert builders.OPERATIONS["inspection_type"] == "inspection-type-create"
