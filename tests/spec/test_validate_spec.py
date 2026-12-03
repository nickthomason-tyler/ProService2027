"""Phase 2: every validate_spec check fails on a fixture built to break it.

Each finding names the item, the field and what would fix it.
"""

from __future__ import annotations

import json
from pathlib import Path


def _by_id(items: list[dict], item_id: str) -> dict:
    return next(i for i in items if i["id"] == item_id)


def _findings(store, check: str) -> list:
    return [f for f in store.validate() if f.check == check]


def test_the_fence_spec_passes_every_check(loaded, store_as) -> None:
    findings = store_as("observer").validate()
    assert [f for f in findings if f.severity == "error"] == []
    # Only the two default-status rules warn: the fixture names no default permit status, and draft rules warn.
    assert {(f.severity, f.rule.split(" (")[0]) for f in findings} == {
        ("warning", "permit-default-status-from-onboarding"),
        ("warning", "permit-default-online-status-from-onboarding"),
    }


def test_schema_check_catches_a_record_that_does_not_match_its_model(loaded, store_as, record: Path) -> None:
    path = record / "spec" / "draft" / "fee-fence-sample-permit.json"
    data = json.loads(path.read_text())
    data["attributes"]["rate"] = "seventy-five"
    path.write_text(json.dumps(data))
    findings = _findings(store_as("observer"), "schema")
    assert [(f.item_id, f.field) for f in findings] == [("fee-fence-sample-permit", "attributes.rate")]
    assert findings[0].fix


def test_reference_check_catches_a_missing_item(fence_items, load, store_as) -> None:
    _by_id(fence_items, "wc-fence-sample-residential")["attributes"]["workflow"] = "wf-missing"
    load(fence_items)
    findings = _findings(store_as("observer"), "references")
    assert [(f.item_id, f.field) for f in findings] == [("wc-fence-sample-residential", "attributes.workflow")]
    assert "wf-missing" in findings[0].message and findings[0].fix


def test_reference_check_catches_the_wrong_kind(fence_items, load, store_as) -> None:
    _by_id(fence_items, "cf-fence-material")["attributes"]["pick_list"] = "lay-fence-sample"
    load(fence_items)
    findings = _findings(store_as("observer"), "references")
    assert [(f.item_id, f.field) for f in findings] == [("cf-fence-material", "attributes.pick_list")]
    assert "pick_list" in findings[0].message


def test_reference_check_catches_an_unresolved_depends_on(fence_items, load, store_as) -> None:
    _by_id(fence_items, "it-final-fence")["depends_on"] = ["nothing-here"]
    load(fence_items)
    findings = _findings(store_as("observer"), "references")
    assert [(f.item_id, f.field) for f in findings] == [("it-final-fence", "depends_on")]


def test_fee_check_catches_a_fee_whose_template_no_permit_type_uses(fence_items, load, store_as) -> None:
    load([i for i in fence_items if i["id"] != "wc-fence-sample-commercial"])
    findings = _findings(store_as("observer"), "fee_reaches_permit_type")
    assert [(f.item_id, f.field) for f in findings] == [
        ("fee-fence-sample-commercial-permit", "attributes.fee_template")
    ]


def test_workflow_check_catches_an_inspection_action_without_an_inspection_type(
    fence_items, load, store_as
) -> None:
    action = _by_id(fence_items, "wf-fence-sample")["attributes"]["steps"][1]["actions"][0]
    del action["sub_record"]
    load(fence_items)
    findings = _findings(store_as("observer"), "workflow_sub_records")
    assert [(f.item_id, f.field) for f in findings] == [("wf-fence-sample", "attributes.steps[2].actions[1]")]


def test_duplicate_check_catches_two_items_of_one_kind_with_the_same_name(fence_items, load, store_as) -> None:
    twin = json.loads(json.dumps(_by_id(fence_items, "it-final-fence")))
    twin["id"] = "it-final-fence-copy"
    twin["attributes"]["name"] = "  final   FENCE "
    load(fence_items + [twin])
    findings = _findings(store_as("observer"), "duplicates")
    assert {f.item_id for f in findings} == {"it-final-fence-copy"}
    assert "it-final-fence" in findings[0].message


def test_web_check_catches_a_web_item_marked_confirmed_without_a_person(
    fence_items, load, store_as, record: Path
) -> None:
    _by_id(fence_items, "it-final-fence")["source"]["type"] = "web"
    load(fence_items)
    path = record / "spec" / "draft" / "it-final-fence.json"
    data = json.loads(path.read_text())
    data["status"] = "confirmed"
    path.write_text(json.dumps(data))
    findings = _findings(store_as("observer"), "web_confirmed_by_person")
    assert [(f.item_id, f.field) for f in findings] == [("it-final-fence", "status")]
