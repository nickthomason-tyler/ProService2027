"""Phase 4d: `library-fee-create` builds a library fee (CAFEE and the rows the application writes with it) from a
spec fee item that names a new library fee. Offline checks: the builder and the shipped catalog entry. The live
apply and void are in tests/live/test_epl_config_live.py."""

from __future__ import annotations

import uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from epl_delivery.catalog import loader
from epl_delivery.config import builders
from epl_delivery.spec.models import FeeAttributes

from tests.config.test_builders import AUTHOR, build, record

FEE = "fee-fence-sample-permit"


def with_new_library_fee(**changes: Any):
    """The fixture fee with a new library fee name (and any other change) instead of an existing one."""

    def mutate(items: list[dict[str, Any]]) -> None:
        for item in items:
            if item["id"] == FEE:
                attrs = item["attributes"]
                attrs.pop("library_fee_existing", None)
                attrs["library_fee_name"] = "Fence Permit Fee (Sample)"
                attrs.update(changes)
                for key in [k for k, v in changes.items() if v is None]:
                    attrs.pop(key)

    return mutate


def built(tmp_path: Path, **changes: Any) -> dict[str, Any]:
    return build(record(tmp_path, with_new_library_fee(**changes)), FEE).values


def test_a_fee_item_naming_a_new_library_fee_becomes_the_operations_values(tmp_path: Path) -> None:
    result = build(record(tmp_path, with_new_library_fee(gl_debit="100-4100", gl_credit="100-2100")), FEE)
    assert result.operation == "library-fee-create"
    values = result.values
    assert values["Name"] == "Fence Permit Fee (Sample)"
    assert values["ChangedBy"] == AUTHOR
    assert values["ComputationType"] == 3  # Fixed, CACOMPUTATIONTYPE 3 (FE-3)
    assert values["Amount"] == "75.00" and values["Minimum"] == "0.00" and values["Maximum"] == "0.00"
    assert values["EffectiveDate"] == "2026-01-01"
    assert (values["GlDebit"], values["GlCredit"]) == ("100-4100", "100-2100")
    assert [m["module"] for m in values["Modules"]] == [2]  # Permit, as the fence-1 fees (CAMODULE 2)
    loader.load().get(result.operation).bind(values, "apply")  # the values satisfy the operation's own types


def test_ids_are_stable_and_distinct(tmp_path: Path) -> None:
    store = record(tmp_path, with_new_library_fee())
    first, second = build(store, FEE).values, build(store, FEE).values
    assert first == second
    ids = [first["FeeId"], first["SetupId"]] + [m["id"] for m in first["Modules"]]
    assert len(set(ids)) == len(ids) and all(str(uuid.UUID(i)) == i for i in ids)
    assert build(store, FEE, env="client-test").values["FeeId"] != first["FeeId"]


def test_a_missing_gl_account_is_passed_as_empty_so_the_script_uses_the_placeholder(tmp_path: Path) -> None:
    values = built(tmp_path)  # the fence fixture states no GL account (the sandbox has none to name)
    assert (values["GlDebit"], values["GlCredit"]) == ("", "")


def item_with(**changes: Any) -> SimpleNamespace:
    """A fee item as the builder sees it, without the spec store (an approved spec cannot lack a rate or a date)."""
    attrs = {"library_fee_existing": None, "library_fee_name": "N", "fee_type": "Fixed", "per_n_units": None,
             "rate": Decimal("5"), "minimum": None, "maximum": None, "effective_date": None, "gl_debit": None,
             "gl_credit": None, **changes}
    return SimpleNamespace(id="fee-x", attributes=SimpleNamespace(**attrs))


def test_a_missing_effective_date_is_passed_as_empty() -> None:
    result = builders._library_fee(None, item_with(), 1, "echo-sandbox", AUTHOR)
    assert result.values["EffectiveDate"] == ""


def test_a_fee_with_no_rate_is_refused_by_the_builder_itself() -> None:
    with pytest.raises(builders.BuildRefused, match="rate"):
        builders._library_fee(None, item_with(rate=None), 1, "echo-sandbox", AUTHOR)


def test_minimum_and_maximum_are_carried(tmp_path: Path) -> None:
    values = built(tmp_path, minimum="10", maximum="500")
    assert (values["Minimum"], values["Maximum"]) == ("10.00", "500.00")


@pytest.mark.parametrize("changes, text", [
    ({"fee_type": "Calculated"}, "fee_type"),
    ({"fee_type": "Percentage"}, "fee_type"),
    ({"per_n_units": "1"}, "per_n_units"),
])
def test_what_the_operation_cannot_express_is_refused_with_the_reason(tmp_path: Path, changes: dict, text: str) -> None:
    with pytest.raises(builders.BuildRefused) as caught:
        built(tmp_path, **changes)
    assert text in str(caught.value)


def test_a_fee_without_a_new_library_fee_name_is_refused(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for item in items:
            if item["id"] == FEE:
                item["attributes"].pop("library_fee_existing", None)

    with pytest.raises(builders.BuildRefused) as caught:
        build(record(tmp_path, mutate), FEE)
    assert "library_fee_name" in str(caught.value)


def test_a_fee_that_names_an_existing_library_fee_has_nothing_to_create(tmp_path: Path) -> None:
    with pytest.raises(builders.BuildRefused) as caught:
        build(record(tmp_path), FEE)  # the shared record gives it library_fee_existing
    assert "library_fee_existing" in str(caught.value) and "nothing to create" in str(caught.value)


def test_naming_both_an_existing_and_a_new_library_fee_is_refused_by_the_spec() -> None:
    FeeAttributes(fee_template="ft-x", order=1, display_name="X", fee_type="Fixed", rate="1", library_fee_name="B")
    with pytest.raises(ValueError, match="library_fee"):
        FeeAttributes(fee_template="ft-x", order=1, display_name="X", fee_type="Fixed", rate="1",
                      library_fee_existing="A", library_fee_name="B")


def test_the_new_library_fee_name_is_limited_to_fifty_characters() -> None:
    FeeAttributes(fee_template="ft-x", order=1, display_name="X", fee_type="Fixed", rate="1",
                  library_fee_name="x" * 50)
    with pytest.raises(ValueError, match="library_fee_name"):
        FeeAttributes(fee_template="ft-x", order=1, display_name="X", fee_type="Fixed", rate="1",
                      library_fee_name="x" * 51)


def test_a_fee_template_finds_a_library_fee_created_by_name(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        with_new_library_fee()(items)

    store = record(tmp_path, mutate)
    fees = build(store).values["Fees"]
    assert fees[0]["library_fee"] == "Fence Permit Fee (Sample)"


def test_the_shipped_catalog_has_the_operation_as_a_draft() -> None:
    entry = loader.load().get("library-fee-create")
    assert (entry.kind, entry.status) == ("fee", "draft")
    tables = {w.table for w in entry.writes}
    assert tables == {"CAFEE", "CAFEESETUP", "CAMODULEFEEXREF", "CAFEEGLACCOUNTXREF"}
    assert builders.OPERATIONS["fee"] == "library-fee-create"


# --- the modules a library fee applies to ------------------------------------------------------------

def test_a_fee_applies_to_the_permit_module_unless_the_spec_says_more(tmp_path: Path) -> None:
    values = built(tmp_path)
    assert [m["module"] for m in values["Modules"]] == [2]


def test_an_inspection_fee_names_its_parent_record_and_the_inspection_module(tmp_path: Path) -> None:
    values = built(tmp_path, modules=["Permit", "Inspection"])
    assert [m["module"] for m in values["Modules"]] == [2, 10]
    ids = [m["id"] for m in values["Modules"]]
    assert len(set(ids)) == 2 and all(str(uuid.UUID(i)) == i for i in ids)
    loader.load().get("library-fee-create").bind(values, "apply")


def test_a_license_fee_can_name_its_own_module(tmp_path: Path) -> None:
    assert [m["module"] for m in built(tmp_path, modules=["Business License"])["Modules"]] == [5]


def test_the_module_names_are_the_applications(tmp_path: Path) -> None:
    for name, module_id in {"Plan": 1, "Permit": 2, "Code Enforcement": 3, "Cashier": 4, "Business License": 5,
                            "Professional License": 6, "Rental Property Management": 7, "Tax Remittance": 8,
                            "Application": 9, "Inspection": 10, "Impact Condition": 11, "Bond": 12}.items():
        assert builders.FEE_MODULES[name] == module_id


def test_an_unknown_or_repeated_module_is_refused_by_the_spec() -> None:
    base = dict(fee_template="ft-x", order=1, display_name="X", fee_type="Fixed", rate="1", library_fee_name="N")
    FeeAttributes(**base, modules=["Permit", "Inspection"])
    with pytest.raises(ValueError, match="modules"):
        FeeAttributes(**base, modules=["Permits"])
    with pytest.raises(ValueError, match="modules"):
        FeeAttributes(**base, modules=["Permit", "Permit"])
    with pytest.raises(ValueError, match="modules"):
        FeeAttributes(**base, modules=[])
