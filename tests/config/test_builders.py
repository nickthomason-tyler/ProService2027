"""Phase 4: parameters for a catalog operation come from the approved spec item, never from the agent."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from epl_delivery.catalog import loader
from epl_delivery.config import builders
from epl_delivery.spec.store import FileSpecStore, Role

AUTHOR = str(uuid.UUID(int=0xB2))
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "fence" / "items.json"
TEMPLATE = "ft-fence-sample-fees"
LIBRARY = {"fee-fence-sample-permit": "Library Permit Fee", "fee-fence-sample-plan-review": "Library Plan Review",
           "fee-fence-sample-technology": "Library Technology",
           "fee-fence-sample-commercial-permit": "Library Commercial Permit"}


def record(tmp_path: Path, mutate=None) -> FileSpecStore:
    items = json.loads(FIXTURE.read_text())
    for item in items:
        if item["id"] in LIBRARY:
            item["attributes"]["library_fee_existing"] = LIBRARY[item["id"]]
    if mutate:
        mutate(items)
    person = FileSpecStore(tmp_path / "record", Role.person)
    for item in items:
        person.propose_item(item)
    for owner in ("tyler", "client"):
        ids = [i.id for i in person.list_items() if i.owner.value == owner and i.status.value == "proposed"]
        if ids:
            person.confirm(ids, as_owner=owner, by="Test Person")
    person.approve(by="Test Person")
    return FileSpecStore(tmp_path / "record", Role.configuration)


def build(store: FileSpecStore, item: str = TEMPLATE, env: str = "echo-sandbox") -> dict[str, Any]:
    return builders.build_values(store, item, 1, env, author=AUTHOR)


def test_a_fee_template_item_becomes_the_operations_values(tmp_path: Path) -> None:
    built = build(record(tmp_path))
    assert built.operation == "fee-template-create"
    values = built.values
    assert values["Name"] == "Fence (Sample) Fees"
    assert [(f["fee_order"], f["name"], f["library_fee"]) for f in values["Fees"]] == [
        (1, "Permit Fee", "Library Permit Fee"), (2, "Plan Review Fee", "Library Plan Review"),
        (3, "Technology Fee", "Library Technology")]
    assert all(f["hidden"] == 0 and f["online"] == 1 for f in values["Fees"])
    entry = loader.load().get(built.operation)
    entry.bind(values, "apply")  # the values satisfy the operation's own types


def test_ids_are_the_same_every_time_and_differ_by_environment_and_item(tmp_path: Path) -> None:
    store = record(tmp_path)
    first, second = build(store), build(store)
    assert first.values == second.values
    other_env = build(store, env="client-test")
    assert other_env.values["TemplateId"] != first.values["TemplateId"]
    assert {f["id"] for f in other_env.values["Fees"]}.isdisjoint({f["id"] for f in first.values["Fees"]})
    other_item = build(store, "ft-fence-sample-commercial-fees")
    assert other_item.values["TemplateId"] != first.values["TemplateId"]


def test_every_generated_id_is_distinct_and_a_guid(tmp_path: Path) -> None:
    values = build(record(tmp_path)).values
    ids = [values["TemplateId"]] + [f[k] for f in values["Fees"] for k in ("id", "group_id")]
    assert len(set(ids)) == len(ids) == 7
    assert all(str(uuid.UUID(i)) == i for i in ids)


def test_the_author_is_passed_through_not_invented(tmp_path: Path) -> None:
    assert build(record(tmp_path)).values["ChangedBy"] == AUTHOR


def test_a_fee_with_no_library_fee_is_refused_and_says_what_is_missing(tmp_path: Path) -> None:
    store = record(tmp_path, lambda items: [i["attributes"].pop("library_fee_existing", None) for i in items
                                            if i["id"] == "fee-fence-sample-plan-review"])
    with pytest.raises(builders.BuildRefused, match="fee-fence-sample-plan-review.*library_fee_existing"):
        build(store)


@pytest.mark.parametrize("field", [("charge_when", "Fence over 6 ft"), ("input", "Linear feet")])
def test_a_fee_the_operation_cannot_express_is_refused(tmp_path: Path, field: tuple[str, str]) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for i in items:
            if i["id"] == "fee-fence-sample-permit":
                i["attributes"][field[0]] = field[1]

    with pytest.raises(builders.BuildRefused, match=field[0]):
        build(record(tmp_path, mutate))


def test_a_template_with_no_fees_is_refused(tmp_path: Path) -> None:
    with pytest.raises(builders.BuildRefused, match="no fee"):
        build(record(tmp_path, lambda items: items.append(
            {**next(i for i in items if i["id"] == TEMPLATE), "id": "ft-empty",
             "attributes": {"name": "Empty", "action": "new"}})), "ft-empty")


def test_a_copy_from_existing_template_is_not_a_catalog_operation(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for i in items:
            if i["id"] == TEMPLATE:
                i["attributes"].update(action="copy_existing", copy_from_existing="Sign Fees")

    with pytest.raises(builders.BuildRefused, match="copy_existing"):
        build(record(tmp_path, mutate))


def test_a_kind_with_no_operation_is_refused(tmp_path: Path) -> None:
    with pytest.raises(builders.BuildRefused, match="no catalog operation builds a inspection_type"):
        build(record(tmp_path), "it-final-fence")


def test_an_item_that_is_not_in_the_version_is_refused(tmp_path: Path) -> None:
    with pytest.raises(builders.BuildRefused, match="not in"):
        build(record(tmp_path), "ft-not-there")


# --- workflow-create (Phase 4b) ---------------------------------------------------------------------

WORKFLOW = "wf-fence-sample"


def test_a_workflow_item_becomes_ordered_steps_and_actions_linked_by_step_id(tmp_path: Path) -> None:
    built = build(record(tmp_path), WORKFLOW)
    assert built.operation == "workflow-create"
    values = built.values
    assert values["Name"] == "Fence (Sample) Workflow" and values["ChangedBy"] == AUTHOR
    assert [(s["sort"], s["step"]) for s in values["Steps"]] == [(1, "Review"), (2, "Inspections")]
    actions = [(a["sort"], a["action"], a["action_type"], a["auto_fill"], a["auto_receive"])
               for a in values["Actions"]]
    assert actions == [(1, "Plan Review", "Receive Submittal", 1, 0), (1, "Final Fence Inspection", "Inspection", 1, 1)]
    step_ids = [s["id"] for s in values["Steps"]]
    assert [a["step_id"] for a in values["Actions"]] == step_ids
    loader.load().get(built.operation).bind(values, "apply")


def test_workflow_ids_are_stable_distinct_guids_and_differ_by_environment(tmp_path: Path) -> None:
    store = record(tmp_path)
    first = build(store, WORKFLOW).values
    assert first == build(store, WORKFLOW).values
    ids = [first["WorkflowId"]] + [s["id"] for s in first["Steps"]] + [a["id"] for a in first["Actions"]]
    assert len(set(ids)) == len(ids) == 5 and all(str(uuid.UUID(i)) == i for i in ids)
    other = build(store, WORKFLOW, env="client-test").values
    assert {other["WorkflowId"], *[s["id"] for s in other["Steps"]]}.isdisjoint(ids)


def test_steps_and_actions_are_sorted_by_their_order_not_their_position(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for i in items:
            if i["id"] == WORKFLOW:
                i["attributes"]["steps"].reverse()

    values = build(record(tmp_path, mutate), WORKFLOW).values
    assert [s["sort"] for s in values["Steps"]] == [1, 2]
    assert [a["action"] for a in values["Actions"]] == ["Plan Review", "Final Fence Inspection"]


@pytest.mark.parametrize("change, message", [
    ({"action": "copy_existing", "copy_from_existing": "Sign Workflow"}, "copy_existing"),
    ({"action": "reuse_existing"}, "reuse_existing"),
])
def test_a_workflow_that_is_not_new_is_not_a_catalog_operation(tmp_path: Path, change: dict[str, Any],
                                                                message: str) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for i in items:
            if i["id"] == WORKFLOW:
                i["attributes"].update(change)

    with pytest.raises(builders.BuildRefused, match=message):
        build(record(tmp_path, mutate), WORKFLOW)


def test_a_create_sub_permit_action_is_refused_because_its_work_class_may_not_exist(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for i in items:
            if i["id"] == WORKFLOW:
                action = i["attributes"]["steps"][0]["actions"][0]
                action.update(action_type="Create Sub Permit", sub_permit_work_class="wc-fence-sample-residential")
                action.pop("sub_record")

    with pytest.raises(builders.BuildRefused, match="Create Sub Permit"):
        build(record(tmp_path, mutate), WORKFLOW)


# --- permit-type-create (Phase 4b) ------------------------------------------------------------------------

PERMIT_TYPE = "pt-fence-sample"


def permit_record(tmp_path: Path, mutate=None) -> FileSpecStore:
    """The fence fixture with what the operation can express: a clone source, and no field it has no column for."""

    def prepare(items: list[dict[str, Any]]) -> None:
        for i in items:
            if i["id"] == PERMIT_TYPE:
                i["attributes"].update(clone_from_existing="Sign")
                i["attributes"].pop("online_apply_type", None)
                i["attributes"].pop("required_licenses", None)
        if mutate:
            mutate(items)

    return record(tmp_path, prepare)


def _attrs(items: list[dict[str, Any]], item_id: str) -> dict[str, Any]:
    return next(i for i in items if i["id"] == item_id)["attributes"]


def test_a_permit_type_item_becomes_its_values_with_its_work_classes_and_contact_types(tmp_path: Path) -> None:
    store = permit_record(tmp_path)
    built = build(store, PERMIT_TYPE)
    assert built.operation == "permit-type-create"
    v = built.values
    assert (v["Name"], v["Prefix"], v["CloneFrom"], v["ChangedBy"]) == ("Fence (Sample)", "FENS", "Sign", AUTHOR)
    assert (v["Days"], v["DaysFromInspection"], v["Online"], v["FriendlyName"]) == (
        180, 0, 1, "Residential and commercial fences")
    # Nick's defaults, used when the spec names no status (PMPERMITSTATUS names, proven by pt-1-default-statuses.sql)
    assert (v["DefaultStatus"], v["DefaultOnlineStatus"]) == ("Submitted", "Submitted - Online")
    assert [w["name"] for w in v["WorkClasses"]] == ["Commercial", "Residential"]
    commercial, residential = v["WorkClasses"]
    assert (residential["internet"], residential["address_required"], commercial["internet"]) == (1, 0, 0)
    # PMPERMITCAPAPPLICATIONTYPEID: 2 on an online link; 0 on an offline one, the only pairing the data shows (pt-2)
    assert (residential["cap_application_type"], commercial["cap_application_type"]) == (2, 0)
    env = "echo-sandbox"
    assert residential["workflow_id"] == builders.derive_id(env, "wf-fence-sample", "workflow")
    assert residential["fee_template_id"] == builders.derive_id(env, "ft-fence-sample-fees", "template")
    assert commercial["fee_template_id"] == builders.derive_id(env, "ft-fence-sample-commercial-fees", "template")
    assert residential["layout_id"] == builders.derive_id(env, "lay-fence-sample", "layout")
    assert residential["online_layout_id"] == ""
    assert sorted((c["link_id"], c["contact_type"]) for c in v["Contacts"]) == sorted(
        (w["link_id"], t) for w in v["WorkClasses"] for t in ("Applicant", "Contractor"))
    loader.load().get(built.operation).bind(v, "apply")


def test_the_ids_a_permit_type_points_at_are_the_ids_the_other_operations_create(tmp_path: Path) -> None:
    store = permit_record(tmp_path)
    residential = next(w for w in build(store, PERMIT_TYPE).values["WorkClasses"] if w["name"] == "Residential")
    assert residential["workflow_id"] == build(store, "wf-fence-sample").values["WorkflowId"]
    assert residential["fee_template_id"] == build(store, TEMPLATE).values["TemplateId"]


def test_permit_type_ids_are_stable_distinct_guids_and_differ_by_environment(tmp_path: Path) -> None:
    store = permit_record(tmp_path)
    first = build(store, PERMIT_TYPE).values
    assert first == build(store, PERMIT_TYPE).values
    ids = [first["PermitTypeId"]] + [w[k] for w in first["WorkClasses"] for k in ("id", "link_id")] + [
        c["id"] for c in first["Contacts"]]
    assert len(set(ids)) == len(ids) == 1 + 4 + 4 and all(str(uuid.UUID(i)) == i for i in ids)
    other = build(store, PERMIT_TYPE, env="client-test").values
    assert {other["PermitTypeId"]}.isdisjoint(ids)


def test_the_named_default_statuses_and_inspection_expiry_are_passed_on(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, PERMIT_TYPE).update(default_status_existing="Applied", default_online_status_existing="Submitted",
                                          days_until_expire_from_last_inspection=90)

    v = build(permit_record(tmp_path, mutate), PERMIT_TYPE).values
    assert (v["DefaultStatus"], v["DefaultOnlineStatus"], v["DaysFromInspection"]) == ("Applied", "Submitted", 90)


@pytest.mark.parametrize("change, message", [
    ({"clone_from_existing": None}, "clone_from_existing"),
    ({"role_security_like_existing": "Sign"}, "role_security_like_existing"),
    ({"online_apply_type": "Pay Later"}, "online_apply_type"),
    ({"required_licenses": ["Fence Contractor License"]}, "required_licenses"),
    ({"required_documents": ["Site plan"]}, "required_documents"),
    ({"contact_types": []}, "contact type"),
])
def test_a_permit_type_the_operation_cannot_express_is_refused_and_says_which_field(
        tmp_path: Path, change: dict[str, Any], message: str) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for key, value in change.items():
            if value is None:
                _attrs(items, PERMIT_TYPE).pop(key, None)
            else:
                _attrs(items, PERMIT_TYPE)[key] = value

    with pytest.raises(builders.BuildRefused, match=message):
        build(permit_record(tmp_path, mutate), PERMIT_TYPE)


@pytest.mark.parametrize("field, value", [
    ("allow_review_online", "Allow All"), ("default_assigned_to", "Pat Planner"),
    ("renewal_fee_template", "ft-fence-sample-commercial-fees")])
def test_a_work_class_setting_without_a_proven_column_is_refused(tmp_path: Path, field: str, value: str) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, "wc-fence-sample-residential")[field] = value

    with pytest.raises(builders.BuildRefused, match=field):
        build(permit_record(tmp_path, mutate), PERMIT_TYPE)


@pytest.mark.parametrize("target, change", [
    ("wf-fence-sample", {"action": "reuse_existing"}),
    ("ft-fence-sample-fees", {"action": "reuse_existing"}),
    ("lay-fence-sample", {"action": "reuse_existing"}),
])
def test_a_linked_template_that_is_not_new_has_no_id_to_point_at_and_is_refused(
        tmp_path: Path, target: str, change: dict[str, Any]) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, target).update(change)

    with pytest.raises(builders.BuildRefused, match=target):
        build(permit_record(tmp_path, mutate), PERMIT_TYPE)


def test_a_permit_type_with_no_work_class_is_refused(tmp_path: Path) -> None:
    """The spec validator already rejects this at approval; the builder refuses it too, on its own."""
    store = permit_record(tmp_path)

    class NoWorkClasses:
        def get_item(self, item_id: str, version: Any) -> Any:
            return store.get_item(item_id, version)

        def list_items(self, **kwargs: Any) -> list[Any]:
            return []

    with pytest.raises(builders.BuildRefused, match="no work class"):
        builders.build_values(NoWorkClasses(), PERMIT_TYPE, 1, "echo-sandbox", author=AUTHOR)


# --- custom-field-layout-create (Phase 4b) ----------------------------------------------------------------

LAYOUT = "lay-fence-sample"
FIELD = "cf-fence-material"


def _field(item_id: str, **attrs: Any) -> dict[str, Any]:
    return {"id": item_id, "kind": "custom_field", "source": {"type": "document", "reference": "test",
                                                               "captured": "2026-12-01"},
            "confidence": "high", "owner": "client", "process": "Fence permitting",
            "attributes": {"layout": LAYOUT, **attrs}}


def layout_record(tmp_path: Path, mutate=None) -> FileSpecStore:
    """The fence layout with the two field kinds the operation can build: a whole number box and a combo box over an
    existing combo box template."""

    def prepare(items: list[dict[str, Any]]) -> None:
        attrs = _attrs(items, FIELD)
        attrs.pop("pick_list")
        attrs.update(pick_list_existing="Fence Material", required=False)
        items.append(_field("cf-fence-height", label="Height of Fence", control_type="Text Box",
                            field_type="Whole Number"))
        if mutate:
            mutate(items)

    return record(tmp_path, prepare)


def test_a_layout_item_becomes_its_fields_columns_and_positions(tmp_path: Path) -> None:
    built = build(layout_record(tmp_path), LAYOUT)
    assert built.operation == "custom-field-layout-create"
    v = built.values
    assert (v["Name"], v["ChangedBy"], v["Height"]) == ("Fence (Sample)", AUTHOR, 500)
    assert [(f["name"], f["label"], f["control_type"], f["field_type"], f["template"], f["top"], f["height"],
             f["order"]) for f in v["Fields"]] == [
        ("HeightofFence", "Height of Fence", 1, 4, "", 10, 60, 1),
        ("FenceMaterial", "Fence Material", 2, 5, "Fence Material", 80, 57, 2)]
    assert v["Columns"] == [{"name": "HeightofFence", "type": "int"}, {"name": "FenceMaterial", "type": "nvarchar(36)"}]
    env = "echo-sandbox"
    assert v["LayoutId"] == builders.derive_id(env, LAYOUT, "layout")
    ids = [v["LayoutId"]] + [f[k] for f in v["Fields"] for k in ("id", "picklist_id")]
    assert len(set(ids)) == len(ids) == 5 and all(str(uuid.UUID(i)) == i for i in ids)
    loader.load().get(built.operation).bind(v, "apply")


def test_a_layout_id_is_the_id_a_permit_type_work_class_points_at(tmp_path: Path) -> None:
    store = layout_record(tmp_path)
    residential = next(w for w in build(permit_record_with(tmp_path), PERMIT_TYPE).values["WorkClasses"]
                       if w["name"] == "Residential")
    assert residential["layout_id"] == build(store, LAYOUT).values["LayoutId"]


def permit_record_with(tmp_path: Path) -> FileSpecStore:
    return permit_record(tmp_path / "pt")


def test_a_database_name_in_the_item_is_the_column_name(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, FIELD)["database_name"] = "MaterialFence"

    v = build(layout_record(tmp_path, mutate), LAYOUT).values
    assert "MaterialFence" in [c["name"] for c in v["Columns"]]


def test_a_taller_layout_is_made_for_more_fields(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        for n in range(3, 9):
            items.append(_field(f"cf-extra-{n}", label=f"Extra {n}", control_type="Text Box",
                                field_type="Whole Number"))

    v = build(layout_record(tmp_path, mutate), LAYOUT).values
    assert v["Height"] == 10 + 70 * 8 + 20 and v["Fields"][-1]["top"] == 10 + 70 * 7


@pytest.mark.parametrize(("attrs", "text"), [
    ({"required": True}, "required"),
    ({"show_online": True}, "show_online"),
    ({"feeds_fee": True}, "feeds_fee"),
    ({"default_value": "x"}, "default_value"),
    ({"field_tip": "x"}, "field_tip"),
    ({"tab": "Details"}, "tab"),
])
def test_a_field_setting_with_no_proven_column_is_refused(tmp_path: Path, attrs: dict[str, Any], text: str) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, "cf-fence-height").update(attrs)

    with pytest.raises(builders.BuildRefused, match=text):
        build(layout_record(tmp_path, mutate), LAYOUT)


def test_a_text_box_that_is_not_a_whole_number_is_refused(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, "cf-fence-height")["field_type"] = "Text"

    with pytest.raises(builders.BuildRefused, match="Whole Number"):
        build(layout_record(tmp_path, mutate), LAYOUT)


def test_a_control_other_than_a_text_box_or_combo_box_is_refused(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, "cf-fence-height").update(control_type="Check Box", field_type=None)

    with pytest.raises(builders.BuildRefused, match="Check Box"):
        build(layout_record(tmp_path, mutate), LAYOUT)


def test_a_combo_box_over_a_new_pick_list_item_is_refused(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, FIELD).pop("pick_list_existing")
        _attrs(items, FIELD)["pick_list"] = "pl-fence-materials"

    with pytest.raises(builders.BuildRefused, match="pick list"):
        build(layout_record(tmp_path, mutate), LAYOUT)


def test_a_layout_a_work_class_uses_online_is_refused(tmp_path: Path) -> None:
    store = permit_record(tmp_path, lambda items: _attrs(items, "wc-fence-sample-residential").update(
        online_custom_field_layout=LAYOUT))
    with pytest.raises(builders.BuildRefused, match="online"):
        build(store, LAYOUT)


def test_a_layout_with_no_field_is_refused(tmp_path: Path) -> None:
    with pytest.raises(builders.BuildRefused, match="no field"):
        build(record(tmp_path, lambda items: items.__setitem__(
            slice(None), [i for i in items if i["kind"] != "custom_field"])), LAYOUT)


def test_two_fields_that_share_a_column_name_are_refused(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, "cf-fence-height")["database_name"] = "fencematerial"

    with pytest.raises(builders.BuildRefused, match="same column"):
        build(layout_record(tmp_path, mutate), LAYOUT)


def test_a_name_that_cannot_be_a_column_is_refused(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, "cf-fence-height")["label"] = "Height (ft)"

    with pytest.raises(builders.BuildRefused, match="database_name"):
        build(layout_record(tmp_path, mutate), LAYOUT)


# --- what the spec does not state (Nick, 2026-12-04) --------------------------------------------------------

WORK_CLASSES = ("wc-fence-sample-residential", "wc-fence-sample-commercial")


def _unstate(items: list[dict[str, Any]]) -> None:
    _attrs(items, PERMIT_TYPE).update(days_until_expire=None, available_online=None)
    for wc in WORK_CLASSES:
        _attrs(items, wc).update(allow_online=None)


def test_what_the_spec_does_not_state_takes_the_defaults(tmp_path: Path) -> None:
    v = build(permit_record(tmp_path, _unstate), PERMIT_TYPE).values
    assert (v["Days"], v["Online"]) == (builders.DEFAULT_DAYS_UNTIL_EXPIRE, 1) and v["Days"] == 180
    assert all(w["internet"] == 1 and w["cap_application_type"] == 2 for w in v["WorkClasses"])


def test_what_the_spec_states_is_not_overridden_by_the_defaults(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, PERMIT_TYPE).update(days_until_expire=45, available_online=False)
        for wc in WORK_CLASSES:
            _attrs(items, wc).update(allow_online=False)

    v = build(permit_record(tmp_path, mutate), PERMIT_TYPE).values
    assert (v["Days"], v["Online"]) == (45, 0)
    assert all(w["internet"] == 0 and w["cap_application_type"] == 0 for w in v["WorkClasses"])


def test_zero_days_is_a_stated_value_not_a_missing_one(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, PERMIT_TYPE).update(days_until_expire=0)

    assert build(permit_record(tmp_path, mutate), PERMIT_TYPE).values["Days"] == 0


def test_no_expiry_builds_an_unlimited_permit_type(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, PERMIT_TYPE).update(days_until_expire=None, no_expiry=True)

    assert build(permit_record(tmp_path, mutate), PERMIT_TYPE).values["Days"] == -1


def test_a_work_class_description_is_passed_on_and_empty_when_absent(tmp_path: Path) -> None:
    def mutate(items: list[dict[str, Any]]) -> None:
        _attrs(items, WORK_CLASSES[0]).update(description="Residential fence permits.")

    classes = {w["name"]: w for w in build(permit_record(tmp_path, mutate), PERMIT_TYPE).values["WorkClasses"]}
    assert classes["Residential"]["description"] == "Residential fence permits."
    assert classes["Commercial"]["description"] == ""
