"""`get_object_state`: the configured state of one object, in the shape of its spec item (design section 9).

Each kind has one fixed, hash-pinned named query and one shaper. The shaper turns the result set into the attribute
names the spec uses, so a test, a fit-gap check and the Validation agent can compare configured state with the spec
item. Where the spec has no field for an EPL setting, the reader leaves it out. Built for the kinds the write tools
build, in the same order as the tools: fee_template, workflow, permit_type, then custom_field_layout.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any


class UnknownKind(Exception):
    pass


def _fee_template(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    objects: dict[str, dict[str, Any]] = {}
    for row in rows:
        obj = objects.setdefault(str(row["TemplateId"]), {
            "id": str(row["TemplateId"]), "attributes": {"name": row["TemplateName"]}, "fees": []})
        if row["FeeOrder"] is not None:
            obj["fees"].append({
                "order": int(row["FeeOrder"]), "display_name": row["FeeName"],
                "library_fee_existing": row["LibraryFee"], "hidden": bool(row["Hidden"]),
                "online": bool(row["Online"])})
    for obj in objects.values():
        obj["fees"].sort(key=lambda f: f["order"])
    return list(objects.values())


def _workflow(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    objects: dict[str, dict[str, Any]] = {}
    steps: dict[tuple[str, int], dict[str, Any]] = {}
    for row in rows:
        wid = str(row["WorkflowId"])
        obj = objects.setdefault(wid, {"id": wid, "attributes": {"name": row["WorkflowName"]}, "steps": []})
        if row["StepOrder"] is None:
            continue
        step = steps.get((wid, int(row["StepOrder"])))
        if step is None:
            step = steps[(wid, int(row["StepOrder"]))] = {"order": int(row["StepOrder"]), "name": row["StepName"],
                                                          "actions": []}
            obj["steps"].append(step)
        if row["ActionOrder"] is not None:
            step["actions"].append({"order": int(row["ActionOrder"]), "name": row["ActionName"],
                                    "action_type": row["ActionType"], "auto_fill": bool(row["AutoFill"]),
                                    "auto_receive": bool(row["AutoReceive"])})
    for obj in objects.values():
        obj["steps"].sort(key=lambda s: s["order"])
        for step in obj["steps"]:
            step["actions"].sort(key=lambda a: a["order"])
    return list(objects.values())


def _permit_type(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    objects: dict[str, dict[str, Any]] = {}
    classes: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        pid = str(row["PermitTypeId"])
        obj = objects.get(pid)
        if obj is None:
            obj = objects[pid] = {"id": pid, "attributes": {
                "name": row["PermitTypeName"], "prefix": row["Prefix"],
                "days_until_expire": None if row["Unlimited"] else int(row["Days"]),
                "no_expiry": bool(row["Unlimited"]),
                "days_until_expire_from_last_inspection": int(row["DaysFromInspection"] or 0),
                "available_online": bool(row["Online"]), "description": row["FriendlyName"],
                "default_status_existing": row["DefaultStatus"],
                "default_online_status_existing": row["DefaultOnlineStatus"], "contact_types": []},
                "work_classes": []}
        if row["WorkClass"] is None:
            continue
        wc = classes.get((pid, row["WorkClass"]))
        if wc is None:
            wc = classes[(pid, row["WorkClass"])] = {
                "name": row["WorkClass"], "workflow": row["WorkflowName"], "fee_template": row["FeeTemplateName"],
                "custom_field_layout": row["LayoutName"], "allow_online": bool(row["Internet"]),
                "online_address_required": bool(row["AddressRequired"]), "contact_types": []}
            obj["work_classes"].append(wc)
        if row["ContactType"] is not None and row["ContactType"] not in wc["contact_types"]:
            wc["contact_types"].append(row["ContactType"])
    for obj in objects.values():
        obj["work_classes"].sort(key=lambda w: w["name"])
        for wc in obj["work_classes"]:
            wc["contact_types"].sort()
        obj["attributes"]["contact_types"] = sorted({c for w in obj["work_classes"] for c in w["contact_types"]})
    return list(objects.values())


# The lookup ids are the application's own (docs/epl-schema-notes.md, Custom field: FU-4).
_CONTROL_TYPES = {0: "Group Box", 1: "Text Box", 2: "Combo Box", 3: "Check Box", 4: "Tab Control", 5: "Tab Item",
                  6: "Label", 7: "Image", 8: "Hyperlink", 9: "Worksheet", 10: "Table"}
_FIELD_TYPES = {1: "Number", 2: "Currency", 3: "Date", 4: "Whole Number", 5: "Text", 6: "Memo"}


def _custom_field_layout(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    objects: dict[str, dict[str, Any]] = {}
    for row in rows:
        lid = str(row["LayoutId"])
        obj = objects.setdefault(lid, {"id": lid, "attributes": {"name": row["LayoutName"]}, "fields": []})
        if row["Order"] is None:
            continue
        obj["fields"].append({
            "order": int(row["Order"]), "label": row["Label"], "database_name": row["FieldName"],
            "control_type": _CONTROL_TYPES.get(int(row["ControlType"]), f"control type {row['ControlType']}"),
            "field_type": _FIELD_TYPES.get(int(row["FieldType"]), f"field type {row['FieldType']}"),
            "pick_list_existing": row["TemplateName"]})
    for obj in objects.values():
        obj["fields"].sort(key=lambda f: f["order"])
    return list(objects.values())


KINDS: Mapping[str, tuple[str, Callable[[list[dict[str, Any]]], list[dict[str, Any]]]]] = {
    "fee_template": ("state-fee-template", _fee_template),
    "workflow": ("state-workflow", _workflow),
    "permit_type": ("state-permit-type", _permit_type),
    "custom_field_layout": ("state-custom-field-layout", _custom_field_layout),
}


def query_for(kind: str) -> str:
    if kind not in KINDS:
        raise UnknownKind(f"no object state reader for kind {kind!r}; the kinds are {', '.join(sorted(KINDS))}")
    return KINDS[kind][0]


def shape(kind: str, result_sets: list[dict[str, Any]]) -> dict[str, Any]:
    query_for(kind)
    first = result_sets[0] if result_sets else {"columns": [], "rows": []}
    rows = [dict(zip(first["columns"], row, strict=True)) for row in first["rows"]]
    objects = KINDS[kind][1](rows)
    return {"kind": kind, "found": bool(objects), "objects": objects}
