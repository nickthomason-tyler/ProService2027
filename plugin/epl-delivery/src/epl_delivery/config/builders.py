"""Build an operation's values from an approved spec item (docs/design/epl-config.md section 5, step 1).

An agent names a spec item and a version; it never supplies a value. The builder reads the approved item (and the
items that belong to it), refuses what the catalog operation cannot express, and derives the ids. Ids are
deterministic: `uuid5(namespace, environment_id + spec_item_id + role)`, so running the same item in the same
environment twice cannot create a second copy (the script's existence guard sees the id), a rollback finds its rows
without a lookup, and another environment gets other ids.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

NAMESPACE = uuid.uuid5(uuid.NAMESPACE_DNS, "epl-delivery.catalog.ids")


class BuildRefused(Exception):
    pass


@dataclass(frozen=True)
class Built:
    operation: str
    values: dict[str, Any]
    notes: tuple[str, ...] = ()


def derive_id(environment_id: str, spec_item_id: str, role: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{environment_id}:{spec_item_id}:{role}"))


def build_values(store: Any, spec_item_id: str, spec_version: int, environment_id: str, author: str) -> Built:
    """`store` reads the approved spec (a `FileSpecStore`); `author` is the resolved SUSERGUID."""
    try:
        item = store.get_item(spec_item_id, spec_version)
    except KeyError as exc:
        raise BuildRefused(f"item {spec_item_id} is not in spec version {spec_version}") from exc
    builder = BUILDERS.get(item.kind)
    if builder is None:
        raise BuildRefused(f"no catalog operation builds a {item.kind}; the operations are "
                           f"{', '.join(sorted(OPERATIONS.values()))}")
    return builder(store, item, spec_version, environment_id, author)


def _fee_template(store: Any, item: Any, version: int, env: str, author: str) -> Built:
    a = item.attributes
    if a.action != "new":
        raise BuildRefused(f"{item.id}: action {a.action} is not a catalog operation yet; the fee template must be new")
    fees = sorted((f for f in store.list_items(kind="fee", version=version) if f.attributes.fee_template == item.id),
                  key=lambda f: f.attributes.order)
    if not fees:
        raise BuildRefused(f"{item.id}: no fee item belongs to this template, so there is nothing to build")
    rows: list[dict[str, Any]] = []
    for fee in fees:
        fa = fee.attributes
        for unsupported in ("charge_when", "input"):
            if getattr(fa, unsupported):
                raise BuildRefused(f"{fee.id}: {unsupported} is set, and fee-template-create builds fees that always "
                                   "fire and have no inputs")
        library_fee = fa.library_fee_existing or fa.library_fee_name
        if not library_fee:
            raise BuildRefused(f"{fee.id}: neither library_fee_existing nor library_fee_name is set; the template "
                               "links a library fee by name (an existing one, or one library-fee-create makes)")
        rows.append({"id": derive_id(env, item.id, f"fee-{fee.id}"),
                     "group_id": derive_id(env, item.id, f"group-{fee.id}"),
                     "library_fee": library_fee, "name": fa.display_name, "fee_order": fa.order,
                     "hidden": int(fa.hidden), "online": int(fa.online)})
    values = {"TemplateId": derive_id(env, item.id, "template"), "ChangedBy": author, "Name": a.name, "Fees": rows}
    return Built("fee-template-create", values)


def _workflow(store: Any, item: Any, version: int, env: str, author: str) -> Built:
    a = item.attributes
    if a.action != "new":
        raise BuildRefused(f"{item.id}: action {a.action} is not a catalog operation yet; the workflow must be new")
    steps: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    for step in sorted(a.steps, key=lambda s: s.order):
        step_id = derive_id(env, item.id, f"step-{step.order}")
        steps.append({"id": step_id, "step": step.name, "sort": step.order})
        for action in sorted(step.actions, key=lambda x: x.order):
            if action.action_type == "Create Sub Permit":
                raise BuildRefused(f"{item.id}: step {step.order} action {action.order} is a Create Sub Permit "
                                   "action, which points at a work class that does not exist yet; workflow-create "
                                   "places library actions that already exist")
            actions.append({"id": derive_id(env, item.id, f"action-{step.order}-{action.order}"), "step_id": step_id,
                            "action": action.name, "action_type": action.action_type, "sort": action.order,
                            "auto_receive": int(action.auto_receive), "auto_fill": int(action.auto_fill)})
    values = {"WorkflowId": derive_id(env, item.id, "workflow"), "ChangedBy": author, "Name": a.name,
              "Steps": steps, "Actions": actions}
    return Built("workflow-create", values)


COMPUTATION_TYPE_FIXED = 3  # CACOMPUTATIONTYPE 3 (FE-3)
FEE_MODULES = {"Plan": 1, "Permit": 2, "Code Enforcement": 3, "Cashier": 4, "Business License": 5,
               "Professional License": 6, "Rental Property Management": 7, "Tax Remittance": 8, "Application": 9,
               "Inspection": 10, "Impact Condition": 11, "Bond": 12}  # CAMODULE.NAME to id (LB-1)


def _money_text(value: Any) -> str:
    return f"{Decimal(value):.2f}" if value is not None else "0.00"


def _library_fee(store: Any, item: Any, version: int, env: str, author: str) -> Built:
    """A library fee (CAFEE with its setup, module and GL rows) for a spec fee item that names a new library fee."""
    a = item.attributes
    if a.library_fee_existing:
        raise BuildRefused(f"{item.id}: library_fee_existing is set, so the library fee exists and there is nothing "
                           "to create")
    if not a.library_fee_name:
        raise BuildRefused(f"{item.id}: library_fee_name is not set; it is the name the new library fee is created "
                           "under (CAFEE.NAME, up to 50 characters, unique)")
    if a.fee_type != "Fixed":
        raise BuildRefused(f"{item.id}: fee_type {a.fee_type} is not built; library-fee-create builds a Fixed fee "
                           "(a calculated fee needs template inputs, which are not built)")
    if a.per_n_units is not None:
        raise BuildRefused(f"{item.id}: per_n_units is set, and a Fixed fee has no computation value")
    if a.rate is None:
        raise BuildRefused(f"{item.id}: rate is not set; the fee amount is required")
    modules = getattr(a, "modules", None) or ["Permit"]
    values = {
        "FeeId": derive_id(env, item.id, "library-fee"), "SetupId": derive_id(env, item.id, "library-fee-setup"),
        "ChangedBy": author, "Name": a.library_fee_name, "ComputationType": COMPUTATION_TYPE_FIXED,
        "Amount": _money_text(a.rate), "Minimum": _money_text(a.minimum), "Maximum": _money_text(a.maximum),
        "EffectiveDate": a.effective_date.isoformat() if a.effective_date else "",
        "GlDebit": a.gl_debit or "", "GlCredit": a.gl_credit or "",
        "Modules": [{"id": derive_id(env, item.id, f"library-fee-module-{FEE_MODULES[m]}"), "module": FEE_MODULES[m]}
                    for m in modules]}
    return Built("library-fee-create", values)


def _pick_list(store: Any, item: Any, version: int, env: str, author: str) -> Built:
    """A combo box template from a spec pick list item: its name and its values in the stated order."""
    a = item.attributes
    values = {"TemplateId": derive_id(env, item.id, "template"), "ChangedBy": author, "Name": a.name,
              "Items": [{"id": derive_id(env, item.id, f"value-{v.order}"), "value": v.value, "order": v.order}
                        for v in sorted(a.values, key=lambda v: v.order)]}
    return Built("combo-box-template-create", values)


SYSTEM_TASK_TYPES = (2, 3)  # SYSTEMTASKTYPEID of the two rows every review type has (fence-1 and UI-made comparison)


def _review_type(store: Any, item: Any, version: int, env: str, author: str) -> Built:
    """A review type, its action, its two system task rows and its links to existing item review types by name."""
    a = item.attributes
    if not a.item_reviews:
        raise BuildRefused(f"{item.id}: the review type has no item review; list at least one in item_reviews, "
                           "because a review type with none reviews nothing")
    names = [r.name.casefold() for r in a.item_reviews]
    if len(set(names)) != len(names):
        raise BuildRefused(f"{item.id}: two item reviews have the same name")
    values = {
        "ReviewTypeId": derive_id(env, item.id, "review-type"), "ActionId": derive_id(env, item.id, "action"),
        "ChangedBy": author, "Name": a.name, "Description": a.description or "",
        "DaysUntilDue": "" if a.days_until_due is None else str(a.days_until_due),
        "SystemTasks": [{"id": derive_id(env, item.id, f"system-task-{t}"), "task_type": t}
                        for t in SYSTEM_TASK_TYPES],
        "ItemReviews": [{"bridge_id": derive_id(env, item.id, f"item-review-link-{index}"), "name": r.name,
                         "auto_add": int(r.auto_add), "priority": index}
                        for index, r in enumerate(a.item_reviews, start=1)],
        "NewItemReviews": [{"id": derive_id(env, item.id, f"item-review-type-{index}"), "name": r.name,
                            "department": r.department, "days": r.days_until_due or 0}
                           for index, r in enumerate(a.item_reviews, start=1) if r.new]}
    return Built("review-type-create", values)


def _inspection_type(store: Any, item: Any, version: int, env: str, author: str) -> Built:
    """An inspection type and its action. The group and department are found by name; the group is the department's
    name when the spec states none (every group in the sandbox but one has the name of a department)."""
    a = item.attributes
    if not a.department:
        raise BuildRefused(f"{item.id}: the inspection type states no department; set department, because an "
                           "inspection type with none cannot be assigned or searched by department")
    values = {
        "InspectionTypeId": derive_id(env, item.id, "inspection-type"), "ActionId": derive_id(env, item.id, "action"),
        "ChangedBy": author, "Name": a.name, "Description": a.description or "", "DepartmentName": a.department,
        "GroupName": a.inspection_group or a.department}
    return Built("inspection-type-create", values)


# The id of an object another operation creates is derived from the same three things, so a permit type can point at
# a template that a catalog operation built, without a lookup. These roles are shared with the builders above.
ROLE_OF_KIND = {"workflow": "workflow", "fee_template": "template", "custom_field_layout": "layout"}


def _linked_id(store: Any, item_id: str | None, kind: str, version: int, env: str, what: str) -> str:
    """The id of the `kind` item a work class links, or '' when it links none."""
    if not item_id:
        return ""
    try:
        linked = store.get_item(item_id, version)
    except KeyError as exc:
        raise BuildRefused(f"{what}: {item_id} is not in spec version {version}") from exc
    if linked.kind != kind:
        raise BuildRefused(f"{what}: {item_id} is a {linked.kind}, not a {kind}")
    if linked.attributes.action != "new":
        raise BuildRefused(f"{what}: {item_id} has action {linked.attributes.action}; permit-type-create links only "
                           "templates that a catalog operation creates (action new), because it points at their ids")
    return derive_id(env, item_id, ROLE_OF_KIND[kind])


# Defaults when the spec names none (Nick, 2026-12-04). The names are PMPERMITSTATUS.NAME, each proven to exist once in
# the sandbox (docs/evidence/phase-4/proving-queries/pt-1-default-statuses.sql). The online status is
# "Submitted - Online" (39 permit types use it), not "Submitted Online".
DEFAULT_STATUS = "Submitted"
DEFAULT_ONLINE_STATUS = "Submitted - Online"
# PMPERMITCAPAPPLICATIONTYPEID: 2 when not defined, on a work class that is online. Every link that holds 2 is online
# and every offline link holds 0 (pt-2-capapplicationtype.sql), so an offline work class keeps 0.
CAP_APPLICATION_TYPE_ONLINE, CAP_APPLICATION_TYPE_OFFLINE = 2, 0
# What the spec does not state: DAYSUNTILEXPIRE 180, and online (ALLOWINTERNETSUBMISSION, INTERNETFLAG) 1.
# A stated value, including 0 days, false and no_expiry, is never replaced.
DEFAULT_DAYS_UNTIL_EXPIRE = 180


def _online(stated: bool | None) -> bool:
    return True if stated is None else stated


_PERMIT_TYPE_UNSUPPORTED = {
    "role_security_like_existing": "the role security procedure gives each role its default; it cannot copy another "
                                   "type's role settings",
    "online_apply_type": "no proven column holds it (it is stored on the work class link as a code)",
    "required_licenses": "no proven table holds it",
    "required_documents": "no proven table holds it",
}
_WORK_CLASS_UNSUPPORTED = {
    "allow_review_online": "its code on the work class link is not proven",
    "default_assigned_to": "its user lookup is not proven",
    "renewal_fee_template": "linking a renewal fee template is not built",
    "online_custom_field_layout": None,  # supported
}


def _permit_type(store: Any, item: Any, version: int, env: str, author: str) -> Built:
    a = item.attributes
    if not a.clone_from_existing:
        raise BuildRefused(f"{item.id}: clone_from_existing is required; the permit type copies about forty settings "
                           "from an existing permit type, and the spec holds only the few it changes")
    for name, why in _PERMIT_TYPE_UNSUPPORTED.items():
        if getattr(a, name):
            raise BuildRefused(f"{item.id}: {name} is set, and permit-type-create cannot build it ({why})")
    if not a.contact_types:
        raise BuildRefused(f"{item.id}: the permit type has no contact type; a permit needs at least an applicant "
                           "contact type, so contact_types must list one")
    work_class_items = sorted((w for w in store.list_items(kind="work_class", version=version)
                               if w.attributes.permit_type == item.id), key=lambda w: w.attributes.name)
    if not work_class_items:
        raise BuildRefused(f"{item.id}: no work class item belongs to this permit type, so there is nothing to build")
    work_classes: list[dict[str, Any]] = []
    contacts: list[dict[str, Any]] = []
    for wc in work_class_items:
        wa = wc.attributes
        for name, why in _WORK_CLASS_UNSUPPORTED.items():
            if why and getattr(wa, name):
                raise BuildRefused(f"{wc.id}: {name} is set, and permit-type-create cannot build it ({why})")
        link_id = derive_id(env, wc.id, "link")
        work_classes.append({
            "id": derive_id(env, wc.id, "workclass"), "link_id": link_id, "name": wa.name,
            "workflow_id": _linked_id(store, wa.workflow, "workflow", version, env, f"{wc.id} workflow"),
            "fee_template_id": _linked_id(store, wa.fee_template, "fee_template", version, env,
                                          f"{wc.id} fee_template"),
            "layout_id": _linked_id(store, wa.custom_field_layout, "custom_field_layout", version, env,
                                    f"{wc.id} custom_field_layout"),
            "online_layout_id": _linked_id(store, wa.online_custom_field_layout, "custom_field_layout", version, env,
                                           f"{wc.id} online_custom_field_layout"),
            "internet": int(_online(wa.allow_online)), "address_required": int(wa.online_address_required),
            "cap_application_type": (CAP_APPLICATION_TYPE_ONLINE if _online(wa.allow_online)
                                     else CAP_APPLICATION_TYPE_OFFLINE),
            "description": wa.description or ""})
        for contact_type in a.contact_types:
            contacts.append({"id": derive_id(env, wc.id, f"contact-{contact_type}"), "link_id": link_id,
                             "contact_type": contact_type})
    values = {
        "PermitTypeId": derive_id(env, item.id, "permit-type"), "ChangedBy": author, "Name": a.name,
        "Prefix": a.prefix, "CloneFrom": a.clone_from_existing,
        "Days": -1 if a.no_expiry else (DEFAULT_DAYS_UNTIL_EXPIRE if a.days_until_expire is None
                                        else a.days_until_expire),
        "DaysFromInspection": a.days_until_expire_from_last_inspection or 0, "Online": int(_online(a.available_online)),
        "FriendlyName": a.description or "", "DefaultStatus": a.default_status_existing or DEFAULT_STATUS,
        "DefaultOnlineStatus": a.default_online_status_existing or DEFAULT_ONLINE_STATUS, "WorkClasses": work_classes,
        "Contacts": contacts}
    return Built("permit-type-create", values)


_FIELD_UNSUPPORTED = {
    "tab": "tabs are not built",
    "required": "the required flag's column is not proven for a new field",
    "show_online": "online layouts are not proven",
    "feeds_fee": "a field that feeds a fee is not built",
    "default_value": "a default value is not built",
    "field_tip": "a field tip is not built",
}
_COLUMN_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,63}$")
LAYOUT_TOP, LAYOUT_STEP, LAYOUT_MIN_HEIGHT = 10, 70, 500


def _pick_list_name(store: Any, pick_list_id: str, version: int, what: str) -> str:
    """The name a pick list item's template is created under; a layout finds the template by it."""
    try:
        linked = store.get_item(pick_list_id, version)
    except KeyError as exc:
        raise BuildRefused(f"{what}: pick list {pick_list_id} is not in spec version {version}") from exc
    if linked.kind != "pick_list":
        raise BuildRefused(f"{what}: {pick_list_id} is a {linked.kind}, not a pick_list")
    return linked.attributes.name


def _custom_field_layout(store: Any, item: Any, version: int, env: str, author: str) -> Built:
    """A layout of the two field kinds the fence proof of concept proved: a whole number text box (an `int` column)
    and a combo box over an existing combo box template (an `nvarchar(36)` column). Values are stored in a column of
    CUSTOMSAVERPERMITMANAGEMENT named after the field."""
    a = item.attributes
    if a.action != "new":
        raise BuildRefused(f"{item.id}: action {a.action} is not a catalog operation yet; the layout must be new")
    for wc in store.list_items(kind="work_class", version=version):
        if wc.attributes.online_custom_field_layout == item.id:
            raise BuildRefused(f"{item.id}: {wc.id} uses it as its online layout, and online layouts are not proven "
                               "(an online layout is a separate layout with its own flags)")
    fields = sorted((f for f in store.list_items(kind="custom_field", version=version)
                     if f.attributes.layout == item.id), key=lambda f: f.id)
    if not fields:
        raise BuildRefused(f"{item.id}: no field belongs to this layout, so there is nothing to build")
    rows: list[dict[str, Any]] = []
    columns: list[dict[str, str]] = []
    for index, field in enumerate(fields):
        fa = field.attributes
        for name, why in _FIELD_UNSUPPORTED.items():
            if getattr(fa, name):
                raise BuildRefused(f"{field.id}: {name} is set, and custom-field-layout-create cannot build it "
                                   f"({why})")
        if fa.control_type == "Text Box":
            if fa.field_type != "Whole Number":
                raise BuildRefused(f"{field.id}: a Text Box is built only as a Whole Number field (the proven int "
                                   f"column), not {fa.field_type!r}")
            control, field_type, column_type, height, template = 1, 4, "int", 60, ""
        elif fa.control_type == "Combo Box":
            if fa.pick_list and fa.pick_list_existing:
                raise BuildRefused(f"{field.id}: a Combo Box names both pick_list and pick_list_existing; name the "
                                   "template one way")
            if not fa.pick_list and not fa.pick_list_existing:
                raise BuildRefused(f"{field.id}: a Combo Box needs pick_list (a pick list item that "
                                   "combo-box-template-create builds) or pick_list_existing (a template that exists)")
            template = fa.pick_list_existing or _pick_list_name(store, fa.pick_list, version, field.id)
            control, field_type, column_type, height = 2, 5, "nvarchar(36)", 57
        else:
            raise BuildRefused(f"{field.id}: a {fa.control_type} control is not built; the proven controls are "
                               "Text Box (Whole Number) and Combo Box")
        column = fa.database_name or fa.label.replace(" ", "")
        if not _COLUMN_NAME.fullmatch(column):
            raise BuildRefused(f"{field.id}: the label gives the column name {column!r}, which must be letters and "
                               "digits starting with a letter; set database_name")
        rows.append({"id": derive_id(env, field.id, "field"), "picklist_id": derive_id(env, field.id, "picklist"),
                     "name": column, "label": fa.label, "control_type": control, "field_type": field_type,
                     "template": template, "top": LAYOUT_TOP + LAYOUT_STEP * index, "height": height,
                     "order": index + 1})
        columns.append({"name": column, "type": column_type})
    if len({c["name"].lower() for c in columns}) != len(columns):
        raise BuildRefused(f"{item.id}: two fields would use the same column name; set database_name on one")
    values = {"LayoutId": derive_id(env, item.id, "layout"), "ChangedBy": author, "Name": a.name,
              "Height": max(LAYOUT_MIN_HEIGHT, LAYOUT_TOP + LAYOUT_STEP * len(rows) + 20), "Fields": rows,
              "Columns": columns}
    return Built("custom-field-layout-create", values)


BUILDERS = {"fee_template": _fee_template, "workflow": _workflow, "permit_type": _permit_type,
            "custom_field_layout": _custom_field_layout, "fee": _library_fee, "pick_list": _pick_list,
            "review_type": _review_type, "inspection_type": _inspection_type}
OPERATIONS = {"fee_template": "fee-template-create", "workflow": "workflow-create",
              "permit_type": "permit-type-create", "custom_field_layout": "custom-field-layout-create",
              "fee": "library-fee-create", "pick_list": "combo-box-template-create",
              "review_type": "review-type-create", "inspection_type": "inspection-type-create"}
