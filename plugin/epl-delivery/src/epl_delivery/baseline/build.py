"""Map the rows of a clean EPL sandbox's configuration into spec-format baseline items (D33, D34).

Pure: the input is a dict of read id to rows (dicts keyed by the aliases in `export.READS`), the output is
spec item dicts that all parse with `spec.models.parse_item`, plus a list of what the model cannot express,
with the reason. Nothing is guessed: a column whose meaning is not proven (docs/epl-schema-notes.md) is not
mapped, and an object that does not fit the model is listed in `skipped`, never bent to fit.

The baseline items are reference records, not client items: source type `epl`, owner `tyler`, process
`baseline`. Row ids stay inside this module; items refer to each other by slugged ids built from names.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from ..spec.models import SpecValidationError, parse_item

PROCESS = "baseline"
STRUCTURAL = {"GroupBox", "TabControl", "TabItem"}
CONTROL_TYPES = {
    "TextBox": "Text Box", "ComboBox": "Combo Box", "CheckBox": "Check Box", "Hyperlink": "Hyperlink",
    "Worksheet": "Worksheet", "Table": "Table", "Label": "Label",
}
FIELD_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,49}$")
PERMIT_ENTITY = 1  # WFENTITY 1 is Permit Management (FU-4)


@dataclass(frozen=True)
class Skip:
    kind: str
    name: str
    reason: str


@dataclass
class Built:
    items: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[Skip] = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or "x"


class _Ids:
    """Stable item ids from names: `<prefix>-<slug>`, numbered when a name repeats. Callers feed rows in a
    fixed order (sorted by name, then row id), so the same data always gets the same ids."""

    def __init__(self) -> None:
        self.taken: set[str] = set()

    def make(self, prefix: str, name: str) -> str:
        base = f"{prefix}-{slug(name)}"[:60].rstrip("-")
        candidate, n = base, 1
        while candidate in self.taken:
            n += 1
            candidate = f"{base}-{n}"
        self.taken.add(candidate)
        return candidate


def _clean(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _text(value: Any) -> str | None:
    if value is None:
        return None
    value = str(value).strip()
    return value or None


class _Builder:
    def __init__(self, raw: dict[str, list[dict[str, Any]]], environment: str, build: str, captured: date) -> None:
        self.raw = raw
        self.built = Built()
        self.ids = _Ids()
        self.source = {"type": "epl", "captured": captured.isoformat(),
                       "reference": f"{environment} build {build}; fixed baseline reads (docs/evidence/phase-9)"}
        self.id_of: dict[tuple[str, str], str] = {}  # (read id kind, row id) -> item id of an exported item

    # --- helpers --------------------------------------------------------------------------------

    def rows(self, key: str, *sort: str) -> list[dict[str, Any]]:
        rows = list(self.raw.get(key, []))
        return sorted(rows, key=lambda r: tuple(str(r.get(s) if r.get(s) is not None else "") for s in sort))

    def skip(self, kind: str, name: str, reason: str) -> None:
        self.built.skipped.append(Skip(kind, str(name), reason))

    def add(self, kind: str, item_id: str, attributes: dict[str, Any], name: str, notes: str | None = None,
            ) -> bool:
        item = {"id": item_id, "kind": kind, "source": dict(self.source), "confidence": "high",
                "owner": "tyler", "process": PROCESS, "attributes": _clean(attributes)}
        if notes:
            item["notes"] = notes
        try:
            parse_item(item)
        except SpecValidationError as exc:
            self.skip(kind, name, "; ".join(f"{e.field}: {e.message}" for e in exc.errors))
            self.ids.taken.discard(item_id)
            return False
        self.built.items.append(item)
        self.built.counts[kind] += 1
        return True

    def ref(self, kind: str, row_id: Any) -> str | None:
        return self.id_of.get((kind, row_id)) if row_id else None

    # --- the kinds ------------------------------------------------------------------------------

    def permit_types(self) -> None:
        statuses = {r["id"]: r["name"] for r in self.raw.get("statuses", [])}
        for row in self.rows("permit_types", "name", "id"):
            item_id = self.ids.make("pt", row["name"])
            attrs = {
                "name": row["name"], "prefix": _text(row.get("prefix")),
                "days_until_expire": None if row.get("unlimited") else row.get("days"),
                "no_expiry": True if row.get("unlimited") else None,
                "days_until_expire_from_last_inspection": row.get("days_last_inspection") or None,
                "available_online": bool(row.get("online")),
                "default_status_existing": statuses.get(row.get("status")),
                "default_online_status_existing": statuses.get(row.get("online_status")),
            }
            if self.add("permit_type", item_id, attrs, row["name"]):
                self.id_of[("permit_type", row["id"])] = item_id

    def inspection_types(self) -> None:
        for row in self.rows("inspection_types", "name", "id"):
            item_id = self.ids.make("it", row["name"])
            attrs = {"name": row["name"], "description": _text(row.get("description"))}
            if self.add("inspection_type", item_id, attrs, row["name"]):
                self.id_of[("inspection_type", row["id"])] = item_id

    def review_types(self) -> None:
        bridge: dict[str, list[dict[str, Any]]] = {}
        for r in self.raw.get("review_bridge", []):
            bridge.setdefault(r["review_type"], []).append(r)
        for row in self.rows("review_types", "name", "id"):
            item_id = self.ids.make("rt", row["name"])
            reviews = sorted(bridge.get(row["id"], []), key=lambda r: (r.get("priority") or 0, r["name"]))
            attrs = {"name": row["name"], "description": _text(row.get("description")),
                     "item_reviews": [{"name": r["name"], "auto_add": bool(r.get("auto_add"))} for r in reviews]}
            if self.add("review_type", item_id, attrs, row["name"]):
                self.id_of[("review_type", row["id"])] = item_id

    def fee_templates(self) -> None:
        fees: dict[str, dict[tuple, dict[str, Any]]] = {}
        for r in self.raw.get("fees", []):
            fees.setdefault(r["fee_template"], {})[(r["sort_order"], r["name"], r.get("library_name"))] = r
        for row in self.rows("fee_templates", "name", "id"):
            template_id = self.ids.make("ft", row["name"])
            if not self.add("fee_template", template_id, {"name": row["name"]}, row["name"]):
                continue
            self.id_of[("fee_template", row["id"])] = template_id
            ordered = sorted(fees.get(row["id"], {}).values(), key=lambda r: (r["sort_order"], r["name"]))
            for rank, fee in enumerate(ordered, start=1):
                one_setup = fee.get("setups") == 1
                attrs = {
                    "fee_template": template_id, "order": rank, "display_name": fee["name"],
                    "library_fee_existing": _text(fee.get("library_name")), "fee_type": fee.get("fee_type"),
                    "rate": fee.get("amount") if one_setup else None,
                    "minimum": fee.get("minimum") if one_setup else None,
                    "maximum": fee.get("maximum") if one_setup else None,
                    "hidden": bool(fee.get("hidden")), "online": bool(fee.get("online")),
                }
                notes = None
                if not one_setup:
                    notes = (f"The library fee has {fee.get('setups') or 0} setup rows, so no single rate, "
                             "minimum or maximum is recorded.")
                self.add("fee", self.ids.make("fee", f"{row['name']} {fee['name']}"), attrs, fee["name"], notes)

    def layouts(self) -> None:
        controls: dict[str, dict[str, Any]] = {r["id"]: r for r in self.raw.get("controls", [])}
        pick_values: dict[str, list[dict[str, Any]]] = {}
        for r in self.raw.get("pick_list_values", []):
            if not r.get("retired") and _text(r.get("value")):  # a blank value cannot be a pick list value
                pick_values.setdefault(r["field"], []).append({**r, "value": _text(r["value"])})
        pick_ids: dict[str, str] = {}
        for row in self.rows("layouts", "name", "id"):
            layout_id = self.ids.make("cfl", row["name"])
            if not self.add("custom_field_layout", layout_id, {"name": row["name"]}, row["name"]):
                continue
            self.id_of[("layout", row["id"])] = layout_id
            members = sorted((c for c in controls.values() if c["layout"] == row["id"]),
                             key=lambda c: (c.get("position") or 0, str(c.get("label")), c["id"]))
            for control in members:
                self._field(control, controls, layout_id, row["name"], pick_values, pick_ids)

    def _tab(self, control: dict[str, Any], controls: dict[str, dict[str, Any]]) -> str | None:
        seen, parent = set(), control.get("parent")
        while parent and parent not in seen and parent in controls:
            seen.add(parent)
            if controls[parent]["control"] == "TabItem":
                return _text(controls[parent].get("label"))
            parent = controls[parent].get("parent")
        return None

    def _field(self, control: dict[str, Any], controls: dict[str, dict[str, Any]], layout_id: str,
               layout_name: str, pick_values: dict[str, list[dict[str, Any]]], pick_ids: dict[str, str]) -> None:
        kind = control["control"]
        label = _text(control.get("label"))
        if kind in STRUCTURAL:
            return
        name = f"{layout_name}: {label or kind}"
        if control.get("in_table"):
            return self.skip("custom_field", label or kind, "a column of a table control")
        if kind not in CONTROL_TYPES:
            return self.skip("custom_field", label or kind, f"the {kind} control is not in the model")
        if not label:
            return self.skip("custom_field", name, "the control has no label")
        control_type = CONTROL_TYPES[kind]
        attrs: dict[str, Any] = {"layout": layout_id, "tab": self._tab(control, controls), "label": label,
                                 "control_type": control_type}
        notes = None
        if control_type != "Label":
            field_name = _text(control.get("field_name"))
            if field_name and FIELD_NAME.match(field_name):
                attrs["database_name"] = field_name
            elif field_name:
                notes = f"Database name {field_name} does not fit the model's name pattern."
            attrs["required"] = bool(control.get("required"))
            attrs["default_value"] = _text(control.get("default_value"))
            attrs["field_tip"] = _text(control.get("tip"))
            if control_type == "Text Box" and control.get("field_type") in (
                    "Number", "Currency", "Date", "Whole Number", "Text", "Memo"):
                attrs["field_type"] = control["field_type"]
        if control_type == "Combo Box":
            values = pick_values.get(control.get("field"), [])
            if not values:
                return self.skip("custom_field", label, "no pick list values found for the combo box")
            if control["field"] not in pick_ids:
                pick_id = self.ids.make("pl", label)
                ordered, seen = [], set()
                for v in sorted(values, key=lambda v: (v.get("sort_order") or 0, str(v["value"]))):
                    if str(v["value"]).casefold() not in seen:
                        seen.add(str(v["value"]).casefold())
                        ordered.append({"value": v["value"], "order": len(ordered) + 1})
                if not self.add("pick_list", pick_id, {"name": label, "values": ordered}, label):
                    return self.skip("custom_field", label, "its pick list does not fit the model")
                pick_ids[control["field"]] = pick_id
            attrs["pick_list"] = pick_ids[control["field"]]
        self.add("custom_field", self.ids.make("cf", f"{layout_name} {label}"), attrs, label, notes)
        return None

    def workflows(self) -> None:
        steps: dict[str, list[dict[str, Any]]] = {}
        for s in self.raw.get("steps", []):
            steps.setdefault(s["workflow"], []).append(s)
        actions: dict[str, list[dict[str, Any]]] = {}
        for a in self.raw.get("actions", []):
            actions.setdefault(a["step"], []).append(a)
        self.workflow_pending: list[tuple[dict[str, Any], list[tuple[dict[str, Any], dict[str, Any]]]]] = []
        for row in self.rows("workflows", "name", "id"):
            if row.get("entity") != PERMIT_ENTITY:
                self.skip("workflow", row["name"], f"workflow entity {row.get('entity')} is not Permit Management")
                continue
            ordered_steps = sorted(steps.get(row["id"], []), key=lambda s: (s["sort"], s["priority"], s["name"]))
            if not ordered_steps:
                self.skip("workflow", row["name"], "the template has no steps")
                continue
            built_steps, sub_permits = [], []
            for s_rank, step in enumerate(ordered_steps, start=1):
                ordered = sorted(actions.get(step["id"], []), key=lambda a: (a["sort"], a["priority"], a["name"]))
                built_actions = []
                for a_rank, action in enumerate(ordered, start=1):
                    entry = self._action(action, a_rank)
                    built_actions.append(entry)
                    if action["action_type"] == "Create Sub Permit":
                        sub_permits.append((entry, action))
                if not built_actions:
                    self.skip("workflow", row["name"], f"step {step['name']} has no actions")
                    built_steps = []
                    break
                built_steps.append({"order": s_rank, "name": step["name"], "actions": built_actions})
            if not built_steps:
                continue
            item_id = self.ids.make("wf", row["name"])
            if self.add("workflow", item_id, {"name": row["name"], "action": "new", "steps": built_steps}, row["name"]):
                self.id_of[("workflow", row["id"])] = item_id
                self.workflow_pending.append((self.built.items[-1], sub_permits))

    def _action(self, action: dict[str, Any], order: int) -> dict[str, Any]:
        kind = action["action_type"]
        entry: dict[str, Any] = {"order": order, "name": action["name"], "action_type": kind,
                                 "auto_fill": bool(action.get("auto_fill")),
                                 "auto_receive": bool(action.get("auto_receive"))}
        target = {"Inspection": ("inspection_type", action.get("inspection_type")),
                  "Receive Submittal": ("review_type", action.get("review_type")),
                  "Create Sub Permit": ("permit_type", action.get("permit_type"))}.get(kind)
        if target and target[1]:
            item_id = self.ref(target[0], target[1])
            if item_id:
                entry["sub_record"] = item_id
        return entry

    def work_classes(self) -> None:
        classes = {r["id"]: r["name"] for r in self.raw.get("work_classes", [])}
        types = {r["id"]: r["name"] for r in self.raw.get("permit_types", [])}
        pairs = sorted(self.raw.get("pairs", []),
                       key=lambda p: (types.get(p["type"], ""), classes.get(p["work_class"], ""), p["type"],
                                      p["work_class"]))
        self.pair_ids: dict[tuple[str, str], str] = {}
        for pair in pairs:
            type_name, class_name = types.get(pair["type"], "?"), classes.get(pair["work_class"], "?")
            name = f"{type_name}: {class_name}"
            permit_type = self.ref("permit_type", pair["type"])
            if not permit_type:
                self.skip("work_class", name, "its permit type was skipped")
                continue
            workflow = self.ref("workflow", pair["workflow"])
            if not workflow:
                self.skip("work_class", name, "its workflow was not exported")
                continue
            attrs = {
                "permit_type": permit_type, "name": class_name, "workflow": workflow,
                "fee_template": self.ref("fee_template", pair.get("fee_template")),
                "renewal_fee_template": self.ref("fee_template", pair.get("renewal_fee_template")),
                "custom_field_layout": self.ref("layout", pair.get("layout")),
                "online_custom_field_layout": self.ref("layout", pair.get("online_layout")),
                "allow_online": bool(pair.get("online")),
                "online_address_required": bool(pair.get("address_required")),
            }
            item_id = self.ids.make("wc", f"{type_name} {class_name}")
            if self.add("work_class", item_id, attrs, name):
                self.pair_ids[(pair["type"], pair["work_class"])] = item_id

    def link_sub_permit_work_classes(self) -> None:
        for _, sub_permits in self.workflow_pending:
            for entry, action in sub_permits:
                target = self.pair_ids.get((action.get("permit_type"), action.get("work_class")))
                if target:
                    entry["sub_permit_work_class"] = target


def build(raw: dict[str, list[dict[str, Any]]], *, environment: str, build: str, captured: date) -> Built:
    b = _Builder(raw, environment, build, captured)
    b.permit_types()
    b.inspection_types()
    b.review_types()
    b.fee_templates()
    b.layouts()
    b.workflows()
    b.work_classes()
    b.link_sub_permit_work_classes()
    for item in b.built.items:  # a last pass: everything exported still parses and every reference resolves
        parse_item(item)
    return b.built
