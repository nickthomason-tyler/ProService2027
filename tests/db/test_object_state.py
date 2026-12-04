"""Phase 4: `get_object_state` returns a configured object in the shape of its spec item (design section 9)."""

from __future__ import annotations

from typing import Any

import pytest
from epl_delivery.db import library, object_state

COLUMNS = ["TemplateId", "TemplateName", "FeeOrder", "FeeName", "LibraryFee", "Hidden", "Online"]


def sets(rows: list[tuple]) -> list[dict[str, Any]]:
    return [{"columns": COLUMNS, "rows": [list(r) for r in rows], "truncated": False}]


def test_a_fee_template_comes_back_in_the_shape_of_its_spec_items() -> None:
    out = object_state.shape("fee_template", sets([
        ("T-1", "Fence Permit", 1, "Fence Permit Fee", "Fence Permit Fee", 0, 1),
        ("T-1", "Fence Permit", 2, "Fence Inspection Fee", "Fence Inspection Fee", 1, 0)]))
    assert out == {"kind": "fee_template", "found": True, "objects": [{
        "id": "T-1", "attributes": {"name": "Fence Permit"},
        "fees": [{"order": 1, "display_name": "Fence Permit Fee", "library_fee_existing": "Fence Permit Fee",
                  "hidden": False, "online": True},
                 {"order": 2, "display_name": "Fence Inspection Fee", "library_fee_existing": "Fence Inspection Fee",
                  "hidden": True, "online": False}]}]}


def test_a_template_with_no_fees_has_an_empty_list() -> None:
    out = object_state.shape("fee_template", sets([("T-1", "Empty", None, None, None, None, None)]))
    assert out["objects"][0]["fees"] == []


def test_nothing_found_says_so() -> None:
    assert object_state.shape("fee_template", sets([])) == {"kind": "fee_template", "found": False, "objects": []}


def test_two_templates_are_kept_apart_and_fees_are_in_order() -> None:
    out = object_state.shape("fee_template", sets([
        ("T-1", "A", 2, "b", "b", 0, 1), ("T-1", "A", 1, "a", "a", 0, 1), ("T-2", "B", 1, "c", "c", 0, 1)]))
    assert [o["id"] for o in out["objects"]] == ["T-1", "T-2"]
    assert [f["order"] for f in out["objects"][0]["fees"]] == [1, 2]


def test_an_unknown_kind_is_refused_and_the_known_kinds_are_listed() -> None:
    with pytest.raises(object_state.UnknownKind, match="fee_template"):
        object_state.query_for("inspection_type")


def test_the_state_query_is_in_the_pinned_library() -> None:
    query = library.load().get(object_state.query_for("fee_template"))
    assert [p.name for p in query.parameters] == ["Key"]


WF_COLUMNS = ["WorkflowId", "WorkflowName", "StepOrder", "StepName", "ActionOrder", "ActionName", "ActionType",
              "AutoReceive", "AutoFill"]


def wf_sets(rows: list[tuple]) -> list[dict[str, Any]]:
    return [{"columns": WF_COLUMNS, "rows": [list(r) for r in rows], "truncated": False}]


def test_a_workflow_comes_back_as_ordered_steps_with_ordered_actions() -> None:
    out = object_state.shape("workflow", wf_sets([
        ("W-1", "Fence Permit", 2, "Inspections", 1, "Fence Final", "Inspection", 1, 1),
        ("W-1", "Fence Permit", 1, "Review", 2, "Pay Fees", "Generic Action", 1, 1),
        ("W-1", "Fence Permit", 1, "Review", 1, "Plan Review", "Receive Submittal", 0, 1)]))
    assert out == {"kind": "workflow", "found": True, "objects": [{
        "id": "W-1", "attributes": {"name": "Fence Permit"}, "steps": [
            {"order": 1, "name": "Review", "actions": [
                {"order": 1, "name": "Plan Review", "action_type": "Receive Submittal", "auto_fill": True,
                 "auto_receive": False},
                {"order": 2, "name": "Pay Fees", "action_type": "Generic Action", "auto_fill": True,
                 "auto_receive": True}]},
            {"order": 2, "name": "Inspections", "actions": [
                {"order": 1, "name": "Fence Final", "action_type": "Inspection", "auto_fill": True,
                 "auto_receive": True}]}]}]}


def test_a_workflow_with_no_steps_has_an_empty_list() -> None:
    out = object_state.shape("workflow", wf_sets([("W-1", "Empty", None, None, None, None, None, None, None)]))
    assert out["objects"][0]["steps"] == []


def test_the_workflow_state_query_is_in_the_pinned_library() -> None:
    query = library.load().get(object_state.query_for("workflow"))
    assert [p.name for p in query.parameters] == ["Key"]


PT_COLUMNS = ["PermitTypeId", "PermitTypeName", "Prefix", "Unlimited", "Days", "DaysFromInspection", "Online",
              "FriendlyName", "DefaultStatus", "DefaultOnlineStatus", "WorkClass", "WorkflowName", "FeeTemplateName",
              "LayoutName", "Internet", "AddressRequired", "ContactType"]


def pt_sets(rows: list[tuple]) -> list[dict[str, Any]]:
    return [{"columns": PT_COLUMNS, "rows": [list(r) for r in rows], "truncated": False}]


def pt_row(work_class="Residential", contact="Applicant", **over: Any) -> tuple:
    base = {"PermitTypeId": "P-1", "PermitTypeName": "Fence", "Prefix": "FNC", "Unlimited": 0, "Days": 180,
            "DaysFromInspection": 0, "Online": 1, "FriendlyName": "Fence permit", "DefaultStatus": "Applied",
            "DefaultOnlineStatus": "Submitted", "WorkClass": work_class, "WorkflowName": "Fence Workflow",
            "FeeTemplateName": "Fence Fees", "LayoutName": None, "Internet": 1, "AddressRequired": 0,
            "ContactType": contact}
    base.update(over)
    return tuple(base[c] for c in PT_COLUMNS)


def test_a_permit_type_comes_back_with_its_work_classes_and_contact_types() -> None:
    out = object_state.shape("permit_type", pt_sets([
        pt_row("Residential", "Contractor"), pt_row("Residential", "Applicant"),
        pt_row("Commercial", "Applicant", Internet=0, AddressRequired=1)]))
    assert out == {"kind": "permit_type", "found": True, "objects": [{
        "id": "P-1",
        "attributes": {"name": "Fence", "prefix": "FNC", "days_until_expire": 180, "no_expiry": False,
                       "days_until_expire_from_last_inspection": 0, "available_online": True,
                       "description": "Fence permit", "default_status_existing": "Applied",
                       "default_online_status_existing": "Submitted",
                       "contact_types": ["Applicant", "Contractor"]},
        "work_classes": [
            {"name": "Commercial", "workflow": "Fence Workflow", "fee_template": "Fence Fees",
             "custom_field_layout": None, "allow_online": False, "online_address_required": True,
             "contact_types": ["Applicant"]},
            {"name": "Residential", "workflow": "Fence Workflow", "fee_template": "Fence Fees",
             "custom_field_layout": None, "allow_online": True, "online_address_required": False,
             "contact_types": ["Applicant", "Contractor"]}]}]}


def test_an_unlimited_permit_type_has_no_expiry_days() -> None:
    out = object_state.shape("permit_type", pt_sets([pt_row(Unlimited=1, Days=0)]))
    attributes = out["objects"][0]["attributes"]
    assert attributes["days_until_expire"] is None and attributes["no_expiry"] is True


def test_a_permit_type_with_no_work_class_has_an_empty_list() -> None:
    out = object_state.shape("permit_type", pt_sets([
        pt_row(WorkClass=None, WorkflowName=None, FeeTemplateName=None, Internet=None, AddressRequired=None,
               ContactType=None)]))
    assert out["objects"][0]["work_classes"] == [] and out["objects"][0]["attributes"]["contact_types"] == []


def test_the_permit_type_state_query_is_in_the_pinned_library() -> None:
    query = library.load().get(object_state.query_for("permit_type"))
    assert [p.name for p in query.parameters] == ["Key"]


CF_COLUMNS = ["LayoutId", "LayoutName", "Order", "Label", "FieldName", "ControlType", "FieldType", "TemplateName"]


def cf_sets(rows: list[tuple]) -> list[dict[str, Any]]:
    return [{"columns": CF_COLUMNS, "rows": [list(r) for r in rows], "truncated": False}]


def test_a_layout_comes_back_with_its_fields_in_order_and_their_kinds_named() -> None:
    out = object_state.shape("custom_field_layout", cf_sets([
        ("L-1", "Fence", 2, "Fence Material", "FenceMaterial", 2, 5, "Fence Material"),
        ("L-1", "Fence", 1, "Height of Fence", "HeightFence", 1, 4, None)]))
    assert out == {"kind": "custom_field_layout", "found": True, "objects": [{
        "id": "L-1", "attributes": {"name": "Fence"}, "fields": [
            {"order": 1, "label": "Height of Fence", "database_name": "HeightFence", "control_type": "Text Box",
             "field_type": "Whole Number", "pick_list_existing": None},
            {"order": 2, "label": "Fence Material", "database_name": "FenceMaterial", "control_type": "Combo Box",
             "field_type": "Text", "pick_list_existing": "Fence Material"}]}]}


def test_a_layout_with_no_field_has_an_empty_list() -> None:
    out = object_state.shape("custom_field_layout", cf_sets([("L-1", "Empty", None, None, None, None, None, None)]))
    assert out["objects"][0]["fields"] == []


def test_the_layout_state_query_is_in_the_pinned_library() -> None:
    query = library.load().get(object_state.query_for("custom_field_layout"))
    assert [p.name for p in query.parameters] == ["Key"]
