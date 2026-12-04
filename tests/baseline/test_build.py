"""Phase 9: the baseline export turns reads of a clean EPL sandbox into spec-format records (D33, D34).

The mapping is pure: it takes the rows the fixed reads return (keyed by read id) and returns spec items
and the objects it could not express. These tests use a synthetic mini-database; ids are plain labels.
"""

from __future__ import annotations

import copy
import json
import re
from datetime import date

from epl_delivery.baseline.build import build
from epl_delivery.spec.models import parse_item

CAPTURED = date(2026, 12, 2)
GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def raw() -> dict[str, list[dict]]:
    return {
        "statuses": [{"id": "s-sub", "name": "Submitted"}, {"id": "s-web", "name": "Submitted - Online"}],
        "permit_types": [
            {"id": "t-fence", "name": "Fence", "prefix": "FNC", "days": 180, "unlimited": False,
             "days_last_inspection": 0, "online": True, "status": "s-sub", "online_status": "s-web"},
            {"id": "t-co", "name": "Certificate of Occupancy", "prefix": "CO", "days": 0, "unlimited": True,
             "days_last_inspection": 0, "online": False, "status": None, "online_status": None},
        ],
        "work_classes": [{"id": "c-new", "name": "New"}, {"id": "c-alt", "name": "Alteration"}],
        "pairs": [
            {"type": "t-fence", "work_class": "c-new", "workflow": "w-fence", "layout": "l-fence",
             "fee_template": "f-fence", "online_layout": None, "online": True, "address_required": False,
             "renewal_fee_template": None, "active": True},
            {"type": "t-fence", "work_class": "c-alt", "workflow": "w-fence", "layout": None,
             "fee_template": None, "online_layout": None, "online": False, "address_required": True,
             "renewal_fee_template": None, "active": True},
        ],
        "workflows": [{"id": "w-fence", "name": "Fence Workflow", "entity": 1},
                      {"id": "w-plan", "name": "A Plan Workflow", "entity": 2},
                      {"id": "w-empty", "name": "Empty Workflow", "entity": 1}],
        "steps": [
            {"id": "st-2", "workflow": "w-fence", "priority": 2, "sort": 2, "name": "Inspection"},
            {"id": "st-1", "workflow": "w-fence", "priority": 1, "sort": 1, "name": "Application"},
        ],
        "actions": [
            {"step": "st-1", "priority": 1, "sort": 1, "auto_receive": True, "auto_fill": False,
             "name": "Receive Application", "action_type": "Receive Submittal", "inspection_type": None,
             "review_type": "r-site", "permit_type": None, "work_class": None},
            {"step": "st-2", "priority": 1, "sort": 1, "auto_receive": False, "auto_fill": True,
             "name": "Final Inspection", "action_type": "Inspection", "inspection_type": "i-final",
             "review_type": None, "permit_type": None, "work_class": None},
            {"step": "st-2", "priority": 2, "sort": 2, "auto_receive": False, "auto_fill": False,
             "name": "Hold Meeting", "action_type": "Hold Meeting", "inspection_type": None,
             "review_type": None, "permit_type": None, "work_class": None},
            {"step": "st-2", "priority": 3, "sort": 3, "auto_receive": False, "auto_fill": False,
             "name": "Open a Co", "action_type": "Create Sub Permit", "inspection_type": None,
             "review_type": None, "permit_type": "t-co", "work_class": "c-new"},
        ],
        "fee_templates": [{"id": "f-fence", "name": "Fence Fees"}, {"id": "f-none", "name": "No Fees"}],
        "fees": [
            {"fee_template": "f-fence", "sort_order": 2, "name": "Plan Review", "library_name": "Plan Review Fee",
             "fee_type": "Fixed", "amount": "25.0000", "minimum": "0.0000", "maximum": "0.0000",
             "hidden": False, "online": True, "setups": 1},
            {"fee_template": "f-fence", "sort_order": 1, "name": "Permit Fee", "library_name": "Permit Fee",
             "fee_type": "Calculated", "amount": "10.0000", "minimum": "5.0000", "maximum": "0.0000",
             "hidden": True, "online": False, "setups": 2},
        ],
        "layouts": [{"id": "l-fence", "name": "Fence Details"}],
        "controls": [
            {"id": "k-tabs", "layout": "l-fence", "parent": None, "control": "TabControl", "label": "Tabs",
             "position": 1, "required": False, "default_value": " ", "tip": None, "in_table": False,
             "field": None, "field_name": None, "field_type": None},
            {"id": "k-gen", "layout": "l-fence", "parent": "k-tabs", "control": "TabItem", "label": "General",
             "position": 2, "required": False, "default_value": None, "tip": None, "in_table": False,
             "field": None, "field_name": None, "field_type": None},
            {"id": "k-height", "layout": "l-fence", "parent": "k-gen", "control": "TextBox", "label": "Height",
             "position": 3, "required": True, "default_value": "6", "tip": "In feet", "in_table": False,
             "field": "cf-1", "field_name": "Height", "field_type": "Number"},
            {"id": "k-mat", "layout": "l-fence", "parent": "k-gen", "control": "ComboBox", "label": "Material",
             "position": 4, "required": False, "default_value": None, "tip": None, "in_table": False,
             "field": "cf-2", "field_name": "Material", "field_type": "Text"},
            {"id": "k-bad", "layout": "l-fence", "parent": "k-gen", "control": "ComboBox", "label": "Orphan",
             "position": 5, "required": False, "default_value": None, "tip": None, "in_table": False,
             "field": "cf-3", "field_name": "Orphan", "field_type": "Text"},
            {"id": "k-note", "layout": "l-fence", "parent": "k-gen", "control": "Label", "label": "Read this",
             "position": 6, "required": True, "default_value": "x", "tip": None, "in_table": False,
             "field": None, "field_name": None, "field_type": None},
            {"id": "k-img", "layout": "l-fence", "parent": "k-gen", "control": "Image", "label": "Logo",
             "position": 7, "required": False, "default_value": None, "tip": None, "in_table": False,
             "field": None, "field_name": None, "field_type": None},
            {"id": "k-weird", "layout": "l-fence", "parent": "k-gen", "control": "TextBox", "label": "Odd name",
             "position": 8, "required": False, "default_value": None, "tip": None, "in_table": False,
             "field": "cf-4", "field_name": "Odd_name", "field_type": "Text"},
            {"id": "k-col", "layout": "l-fence", "parent": "k-gen", "control": "TextBox", "label": "Column",
             "position": 9, "required": False, "default_value": None, "tip": None, "in_table": True,
             "field": "cf-5", "field_name": "Column", "field_type": "Text"},
        ],
        "pick_list_values": [
            {"field": "cf-2", "value": "Wood", "sort_order": 2, "retired": False},
            {"field": "cf-2", "value": "Vinyl", "sort_order": 1, "retired": False},
            {"field": "cf-2", "value": "Chain", "sort_order": 3, "retired": True},
            {"field": "cf-2", "value": " ", "sort_order": 4, "retired": False},
        ],
        "inspection_types": [{"id": "i-final", "name": "Final", "description": "Last visit"}],
        "review_types": [{"id": "r-site", "name": "Site Review", "description": None}],
        "review_bridge": [
            {"review_type": "r-site", "name": "Zoning", "priority": 2, "auto_add": True},
            {"review_type": "r-site", "name": "Fire", "priority": 1, "auto_add": False},
        ],
    }


def run(data=None):
    return build(data if data is not None else raw(), environment="epl-baseline", build="2026.1.1.17",
                 captured=CAPTURED)


def by_kind(result, kind):
    return [i for i in result.items if i["kind"] == kind]


def item(result, item_id):
    return next(i for i in result.items if i["id"] == item_id)


def test_every_item_parses_as_a_spec_item_and_every_reference_resolves() -> None:
    result = run()
    parsed = [parse_item(i) for i in result.items]
    ids = {i.id for i in parsed}
    assert len(ids) == len(parsed)
    for p in parsed:
        for ref in p.references():
            assert ref.target in ids, (p.id, ref)


def test_permit_types_carry_what_the_columns_prove() -> None:
    result = run()
    fence = item(result, "pt-fence")
    assert fence["source"]["type"] == "epl" and fence["owner"] == "tyler" and fence["process"] == "baseline"
    assert "epl-baseline" in fence["source"]["reference"] and "2026.1.1.17" in fence["source"]["reference"]
    a = fence["attributes"]
    assert (a["name"], a["prefix"], a["days_until_expire"], a["available_online"]) == ("Fence", "FNC", 180, True)
    assert a["default_status_existing"] == "Submitted" and a["default_online_status_existing"] == "Submitted - Online"
    co = item(result, "pt-certificate-of-occupancy")["attributes"]
    assert co.get("days_until_expire") is None and co["no_expiry"] is True  # unlimited is stated, not left unset
    assert "no_expiry" not in a or a["no_expiry"] is False  # a limited type is not marked unlimited


def test_work_classes_are_one_item_per_type_and_class_pair() -> None:
    result = run()
    new = item(result, "wc-fence-new")["attributes"]
    assert (new["permit_type"], new["name"], new["workflow"]) == ("pt-fence", "New", "wf-fence-workflow")
    assert new["fee_template"] == "ft-fence-fees" and new["custom_field_layout"] == "cfl-fence-details"
    assert new["allow_online"] is True
    alt = item(result, "wc-fence-alteration")["attributes"]
    assert alt.get("fee_template") is None and alt["online_address_required"] is True


def test_workflow_steps_and_actions_are_ordered_and_sub_records_link_to_items() -> None:
    wf = item(run(), "wf-fence-workflow")["attributes"]
    assert [(s["order"], s["name"]) for s in wf["steps"]] == [(1, "Application"), (2, "Inspection")]
    first = wf["steps"][0]["actions"][0]
    assert first["action_type"] == "Receive Submittal" and first["sub_record"] == "rt-site-review"
    assert first["auto_receive"] is True
    inspection, meeting, sub = wf["steps"][1]["actions"]
    assert (inspection["order"], inspection["sub_record"], inspection["auto_fill"]) == (1, "it-final", True)
    assert meeting["action_type"] == "Hold Meeting" and meeting.get("sub_record") is None
    assert sub["sub_record"] == "pt-certificate-of-occupancy"
    assert sub.get("sub_permit_work_class") is None  # the pair (CO, New) is not exported


def test_workflows_that_cannot_be_expressed_are_listed_not_dropped_silently() -> None:
    result = run()
    skipped = {(s.kind, s.name): s.reason for s in result.skipped}
    assert ("workflow", "A Plan Workflow") in skipped and "entity" in skipped[("workflow", "A Plan Workflow")]
    assert ("workflow", "Empty Workflow") in skipped and "no steps" in skipped[("workflow", "Empty Workflow")]
    assert not any(i["id"] == "wf-a-plan-workflow" for i in result.items)


def test_fees_are_ordered_and_carry_type_and_amounts() -> None:
    result = run()
    fees = sorted(by_kind(result, "fee"), key=lambda i: i["attributes"]["order"])
    assert [f["attributes"]["display_name"] for f in fees] == ["Permit Fee", "Plan Review"]
    permit, review = (f["attributes"] for f in fees)
    assert permit["fee_type"] == "Calculated" and permit["hidden"] is True and permit["online"] is False
    assert str(review["rate"]) == "25.0000" and review["library_fee_existing"] == "Plan Review Fee"
    assert review["fee_template"] == "ft-fence-fees"
    # two setup rows for one fee: the rate is ambiguous, so it is left out and said so
    assert permit.get("rate") is None
    note = next(f for f in fees if f["attributes"]["display_name"] == "Permit Fee")["notes"]
    assert "2 setup" in note


def test_layout_fields_carry_tab_pick_list_and_skip_what_the_model_cannot_hold() -> None:
    result = run()
    assert item(result, "cfl-fence-details")["attributes"]["name"] == "Fence Details"
    height = next(i for i in by_kind(result, "custom_field") if i["attributes"]["label"] == "Height")["attributes"]
    assert (height["layout"], height["tab"], height["control_type"], height["field_type"]) == (
        "cfl-fence-details", "General", "Text Box", "Number")
    assert height["required"] is True and height["default_value"] == "6" and height["field_tip"] == "In feet"
    assert height["database_name"] == "Height"
    material = next(i for i in by_kind(result, "custom_field") if i["attributes"]["label"] == "Material")
    assert material["attributes"]["control_type"] == "Combo Box" and material["attributes"].get("field_type") is None
    pick = item(result, material["attributes"]["pick_list"])
    assert [(v["value"], v["order"]) for v in pick["attributes"]["values"]] == [("Vinyl", 1), ("Wood", 2)]
    label = next(i for i in by_kind(result, "custom_field") if i["attributes"]["label"] == "Read this")
    assert label["attributes"]["control_type"] == "Label" and label["attributes"].get("required", False) is False
    odd = next(i for i in by_kind(result, "custom_field") if i["attributes"]["label"] == "Odd name")
    assert odd["attributes"].get("database_name") is None and "Odd_name" in odd["notes"]
    labels = {i["attributes"]["label"] for i in by_kind(result, "custom_field")}
    assert not labels & {"Tabs", "General", "Logo", "Column", "Orphan"}
    skipped = {s.name: s.reason for s in result.skipped if s.kind == "custom_field"}
    assert "pick list" in skipped["Orphan"] and "table" in skipped["Column"] and "Logo" in skipped


def test_inspection_and_review_types_and_the_review_items() -> None:
    result = run()
    assert item(result, "it-final")["attributes"] == {"name": "Final", "description": "Last visit"}
    reviews = item(result, "rt-site-review")["attributes"]["item_reviews"]
    assert [(r["name"], r["auto_add"]) for r in reviews] == [("Fire", False), ("Zoning", True)]


def test_ids_are_unique_stable_and_slugged_when_names_repeat() -> None:
    data = raw()
    data["permit_types"].append({**data["permit_types"][0], "id": "t-fence-2"})
    first = [i["id"] for i in run(data).items if i["kind"] == "permit_type"]
    again = [i["id"] for i in run(copy.deepcopy(data)).items if i["kind"] == "permit_type"]
    assert first == again and len(set(first)) == len(first) == 3
    assert all(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", i) for i in first)


def test_a_skipped_permit_type_takes_its_work_classes_with_it() -> None:
    data = raw()
    data["permit_types"][0]["prefix"] = None  # the model needs a prefix
    result = run(data)
    assert not any(i["id"] == "pt-fence" for i in result.items)
    assert not by_kind(result, "work_class")
    reasons = [s.reason for s in result.skipped if s.kind == "work_class"]
    assert reasons and all("permit type" in r for r in reasons)


def test_output_holds_no_guid_and_no_changed_by() -> None:
    text = json.dumps(run().items)
    assert not GUID.search(text) and "LASTCHANGEDBY" not in text.upper()


def test_counts_cover_every_kind() -> None:
    result = run()
    assert result.counts["permit_type"] == 2 and result.counts["work_class"] == 2
    assert result.counts["fee"] == 2 and result.counts["inspection_type"] == 1
