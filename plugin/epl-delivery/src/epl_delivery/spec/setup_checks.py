"""The checks behind the setup-guide rules (D18, D34): one function per rule check named in
`data/rules/setup-rules.yaml`.

A check returns hits: which rule, which item and field, what is wrong and what would fix it. It does not
decide severity; `validate_spec` makes a hit a warning while its rule is `draft` and an error once a person
has reviewed it. A hit that a note can excuse is not raised when the item's `notes` is filled in (D34
decision 5), because the note is where the consultant says why.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Hit:
    rule: str
    item_id: str
    field: str
    message: str
    fix: str


def _of(items: list[Any], kind: str) -> list[Any]:
    return [i for i in items if i.kind == kind]


def _new(item: Any) -> bool:
    """A template or layout the spec builds; a reused one already exists with whatever it holds."""
    return item.attributes.action != "reuse_existing"


def _tbd(item: Any, name: str) -> bool:
    return f"attributes.{name}" in item.tbd


def permit_type_has_work_class(items: list[Any]) -> list[Hit]:
    used = {wc.attributes.permit_type for wc in _of(items, "work_class")}
    return [
        Hit("dep-type-workclass-workclasses-required", pt.id, "attributes",
            f"permit type {pt.attributes.name!r} has no work class",
            f"Add a work_class item whose permit_type is {pt.id}")
        for pt in _of(items, "permit_type") if pt.id not in used
    ]


def workflows_after_work_classes(items: list[Any]) -> list[Hit]:
    if _of(items, "work_class"):
        return []
    return [
        Hit("dep-workflow-upstream-workclass-required", wf.id, "attributes",
            f"workflow {wf.attributes.name!r} is in the spec but no work class is; workflows follow work classes",
            "Add the work_class items that use the workflow")
        for wf in _of(items, "workflow")
    ]


def fees_after_work_classes(items: list[Any]) -> list[Hit]:
    if _of(items, "work_class"):
        return []
    return [
        Hit("dep-fees-upstream-workclass-required", ft.id, "attributes",
            f"fee template {ft.attributes.name!r} is in the spec but no work class is; fees follow work classes",
            "Add the work_class items that use the fee template")
        for ft in _of(items, "fee_template")
    ]


def fee_template_has_fee(items: list[Any]) -> list[Hit]:
    with_fees = {f.attributes.fee_template for f in _of(items, "fee")}
    return [
        Hit("dep-fees-definitions-required", ft.id, "attributes",
            f"fee template {ft.attributes.name!r} has no fee",
            f"Add fee items whose fee_template is {ft.id}, or reuse an existing template")
        for ft in _of(items, "fee_template") if _new(ft) and ft.id not in with_fees
    ]


def layout_has_field(items: list[Any]) -> list[Hit]:
    with_fields = {f.attributes.layout for f in _of(items, "custom_field")}
    return [
        Hit("dep-custom-fields-fields-required", lay.id, "attributes",
            f"custom field layout {lay.attributes.name!r} has no field",
            f"Add custom_field items whose layout is {lay.id}, or reuse an existing layout")
        for lay in _of(items, "custom_field_layout") if _new(lay) and lay.id not in with_fields
    ]


def layout_fields_on_one_tab(items: list[Any]) -> list[Hit]:
    tabs: dict[str, set[str]] = defaultdict(set)
    for field in _of(items, "custom_field"):
        if field.attributes.tab:
            tabs[field.attributes.layout].add(field.attributes.tab)
    by_id = {i.id: i for i in items}
    return [
        Hit("custom-fields-tab-control-recommended", layout, "attributes",
            f"every tabbed field of {by_id[layout].attributes.name!r} sits on one tab ({next(iter(used))!r}); "
            "a tab control wants at least two",
            "Put fields on a second tab, or leave the tab blank so the layout has no tab control")
        for layout, used in sorted(tabs.items()) if layout in by_id and len(used) == 1
    ]


def work_class_links_fee_template(items: list[Any]) -> list[Hit]:
    return [
        Hit("permit-workclass-link-fees", wc.id, "attributes.fee_template",
            f"work class {wc.attributes.name!r} links no fee template and its notes do not say why",
            "Set fee_template, or say in notes why this work class has no fees")
        for wc in _of(items, "work_class") if not wc.attributes.fee_template and not wc.notes
    ]


def work_class_links_layout(items: list[Any]) -> list[Hit]:
    return [
        Hit("permit-workclass-link-layout", wc.id, "attributes.custom_field_layout",
            f"work class {wc.attributes.name!r} links no custom field layout and its notes do not say why",
            "Set custom_field_layout, or say in notes why this work class has no layout")
        for wc in _of(items, "work_class") if not wc.attributes.custom_field_layout and not wc.notes
    ]


def permit_type_default_status(items: list[Any]) -> list[Hit]:
    return [
        Hit("permit-default-status-from-onboarding", pt.id, "attributes.default_status_existing",
            f"permit type {pt.attributes.name!r} names no default status",
            "Set default_status_existing from what onboarding found, or mark it TBD and raise a decision")
        for pt in _of(items, "permit_type")
        if not pt.attributes.default_status_existing and not _tbd(pt, "default_status_existing")
    ]


def permit_type_default_online_status(items: list[Any]) -> list[Hit]:
    return [
        Hit("permit-default-online-status-from-onboarding", pt.id, "attributes.default_online_status_existing",
            f"permit type {pt.attributes.name!r} is available online but names no default online status",
            "Set default_online_status_existing from what onboarding found, or mark it TBD and raise a decision")
        for pt in _of(items, "permit_type")
        if pt.attributes.available_online and not pt.attributes.default_online_status_existing
        and not _tbd(pt, "default_online_status_existing")
    ]


CHECKS: dict[str, Callable[[list[Any]], list[Hit]]] = {
    "permit_type_has_work_class": permit_type_has_work_class,
    "workflows_after_work_classes": workflows_after_work_classes,
    "fees_after_work_classes": fees_after_work_classes,
    "fee_template_has_fee": fee_template_has_fee,
    "layout_has_field": layout_has_field,
    "layout_fields_on_one_tab": layout_fields_on_one_tab,
    "work_class_links_fee_template": work_class_links_fee_template,
    "work_class_links_layout": work_class_links_layout,
    "permit_type_default_status": permit_type_default_status,
    "permit_type_default_online_status": permit_type_default_online_status,
}

# Checks that live in validate.py and were already enforced before the rules were cited (rules 17 and 18).
EXISTING_CHECKS = frozenset({"workflow_sub_records"})
KNOWN_CHECKS = frozenset(CHECKS) | EXISTING_CHECKS
