"""Phase 8b: a legacy_profile item records one legacy record type as the legacy system shows it."""

from __future__ import annotations

import pytest
from epl_delivery.spec.models import SpecValidationError
from epl_delivery.spec.profile import PROFILE_KINDS, parse_profile_item


def _item(**over: object) -> dict:
    item = {
        "id": "legacy-example-cityview-bld-res", "kind": "legacy_profile", "owner": "client",
        "process": "Legacy profile",
        "source": {"type": "legacy", "reference": "example-cityview, SRC-004, 1_permit_types.csv",
                   "captured": "2026-12-02"},
        "evidence": {"state": "Confirmed", "refs": ["SRC-004"]},
        "attributes": {
            "system": "cityview", "environment_id": "example-cityview", "record_type_code": "BLD-RES",
            "name": "Residential Building", "catalog_status": "Active", "permit_count": 1520,
            "first_entered": "2012-03-01 08:00:00.000", "last_entered": "2026-11-30 16:12:44.000",
            "subtypes": [{"code": "NEW", "name": "New construction", "active": "1", "count": 812}],
            "fees": [{"code": "BPF", "name": "Building permit fee", "records": 1490, "permits": 1488}],
            "issues": [{"issue": "FeeCode absent from catalog", "key": "OLD1", "count": 3}],
        },
    }
    item.update(over)
    return item


def test_the_kind_is_part_of_the_profile() -> None:
    assert "legacy_profile" in PROFILE_KINDS


def test_a_legacy_profile_item_parses_with_high_confidence_from_confirmed_evidence() -> None:
    item = parse_profile_item(_item())
    assert item.kind == "legacy_profile" and item.confidence.value == "high"
    assert item.display_name() == "Residential Building"
    assert item.attributes.work_classes == [] and item.attributes.inspections == []


@pytest.mark.parametrize("status", ["Retired", "active", ""])
def test_the_catalog_status_is_one_of_three(status: str) -> None:
    data = _item()
    data["attributes"]["catalog_status"] = status
    with pytest.raises(SpecValidationError):
        parse_profile_item(data)


def test_list_entries_hold_scalars_only() -> None:
    data = _item()
    data["attributes"]["fees"] = [{"code": "BPF", "history": [1, 2]}]
    with pytest.raises(SpecValidationError):
        parse_profile_item(data)


def test_a_negative_volume_is_refused() -> None:
    data = _item()
    data["attributes"]["permit_count"] = -1
    with pytest.raises(SpecValidationError):
        parse_profile_item(data)


def test_every_profile_kind_has_a_duplicate_key() -> None:
    # Found live in Phase 8b: profile checks raised KeyError on the first legacy_profile item.
    from epl_delivery.spec.validate import _DUPLICATE_KEYS

    assert set(PROFILE_KINDS) <= set(_DUPLICATE_KEYS)


def test_profile_checks_run_on_legacy_items_and_catch_a_duplicate_record_type(tmp_path) -> None:
    from epl_delivery.spec.store import FileSpecStore, Role

    store = FileSpecStore(tmp_path / "record", Role.intake, collection="profile")
    store.propose_item(_item())
    assert [f for f in store.validate() if f.check == "duplicates"] == []
    store.propose_item(_item(id="legacy-example-cityview-bld-res-2"))
    dupes = [f for f in store.validate() if f.check == "duplicates"]
    assert [f.item_id for f in dupes] == ["legacy-example-cityview-bld-res-2"]
