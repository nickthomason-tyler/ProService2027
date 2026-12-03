"""Phase 9 (D18, D34): the 22 setup-guide rules are cited validate_spec checks.

A rule's status lives in the plugin's rules data. A `draft` rule gives a warning, a `reviewed` rule an error,
and only a person moves a rule from one to the other. All fixtures are synthetic.
"""

from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path

import pytest
import yaml
from epl_delivery.spec import setup_checks, setup_rules
from epl_delivery.spec.store import FileSpecStore, LifecycleError, Role
from epl_delivery.spec.validate import validate_spec

FENCE = Path(__file__).resolve().parents[1] / "fixtures" / "fence" / "items.json"
SOURCE = {"type": "document", "reference": "SRC-001 p.1", "captured": "2026-12-02"}


def _fence() -> list[dict]:
    return copy.deepcopy(json.loads(FENCE.read_text()))


def _item(items: list[dict], item_id: str) -> dict:
    return next(i for i in items if i["id"] == item_id)


def _clean_fence() -> list[dict]:
    """The fence fixture with every checkable setup-guide rule satisfied, so each test breaks exactly one."""
    items = _fence()
    _item(items, "pt-fence-sample")["attributes"].update(
        default_status_existing="Draft", default_online_status_existing="Submitted")
    return items


def _rules(tmp_path: Path, *reviewed: str) -> setup_rules.RuleSet:
    status = tmp_path / "review-status.yaml"
    for rule_id in reviewed:
        setup_rules.review(rule_id, by="Test Reviewer", status_path=status)
    return setup_rules.load_rules(status_path=status)


def _rule_findings(items: list[dict], rule_id: str, rules: setup_rules.RuleSet | None = None) -> list:
    return [f for f in validate_spec(items, rules=rules) if f.rule and f.rule.startswith(f"{rule_id} (")]


def test_the_clean_fence_has_no_findings_at_all() -> None:
    assert validate_spec(_clean_fence()) == []


def test_the_fence_fixture_has_warnings_and_no_errors() -> None:
    findings = validate_spec(_fence())
    assert not [f for f in findings if f.severity == "error"]
    cited = Counter(f.rule.split(" (")[0] for f in findings)
    assert cited == {
        "permit-default-status-from-onboarding": 1,
        "permit-default-online-status-from-onboarding": 1,
    }


# --- the rules file -----------------------------------------------------------------------------


def test_the_rules_file_holds_the_22_rules_with_guide_citations() -> None:
    rules = setup_rules.load_rules(status_path=Path("/nonexistent/review-status.yaml"))
    assert len(rules.all) == 22
    assert len({r.id for r in rules.all}) == 22
    for rule in rules.all:
        assert rule.guide_file.endswith(".docx") and rule.guide_year >= 2020
        assert rule.statement and rule.kinds
        assert rule.citation == f"{rule.id} ({rule.guide_file})"
    assert Counter(r.group for r in rules.all) == {
        "enforced": 8, "new_check": 6, "model_conflict": 3, "needs_model_change": 5,
    }


def test_every_rule_starts_as_draft() -> None:
    rules = setup_rules.load_rules(status_path=Path("/nonexistent/review-status.yaml"))
    assert {r.status for r in rules.all} == {"draft"}
    assert all(r.reviewed_by is None and r.reviewed_on is None for r in rules.all)


def test_the_repo_ships_no_reviewed_rule() -> None:
    # Only a person reviews a rule, so the status file in the repo holds none until Nick reviews one.
    assert {r.status for r in setup_rules.load_rules().all} == {"draft"}


def test_each_rule_names_how_it_is_implemented() -> None:
    rules = setup_rules.load_rules(status_path=Path("/nonexistent/review-status.yaml"))
    for rule in rules.all:
        if rule.check:
            assert rule.check in setup_checks.KNOWN_CHECKS, rule.id
        assert sum(bool(x) for x in (rule.check, rule.covered_by, rule.enforcement)) <= 1, rule.id
    not_built = sorted(r.id for r in rules.all if not r.implemented)
    assert not_built == [
        "dep-custom-fields-workflow-required",
        "dep-workflow-inspection-statuses-optional",
        "fees-adjustable-tier-required",
    ]
    for rule in rules.all:
        if not rule.implemented:
            assert rule.needs, f"{rule.id} says what model change it waits for"
    for rule in rules.all:
        for part in rule.covered_by:
            assert rules.by_id[part].implemented, part


def test_a_reviewed_status_needs_a_person_and_a_date(tmp_path: Path) -> None:
    status = tmp_path / "review-status.yaml"
    status.write_text(yaml.safe_dump({"version": 1, "rules": {"permit-workclass-link-fees": {"status": "reviewed"}}}))
    with pytest.raises(setup_rules.RulesError, match="reviewed_by"):
        setup_rules.load_rules(status_path=status)
    status.write_text(yaml.safe_dump({"version": 1, "rules": {"no-such-rule": {"status": "draft"}}}))
    with pytest.raises(setup_rules.RulesError, match="no-such-rule"):
        setup_rules.load_rules(status_path=status)


def test_review_records_who_and_when_and_can_return_a_rule_to_draft(tmp_path: Path) -> None:
    status = tmp_path / "review-status.yaml"
    setup_rules.review("permit-workclass-link-fees", by="Test Reviewer", status_path=status)
    rule = setup_rules.load_rules(status_path=status).by_id["permit-workclass-link-fees"]
    assert (rule.status, rule.reviewed_by) == ("reviewed", "Test Reviewer") and rule.reviewed_on
    setup_rules.review("permit-workclass-link-fees", by="Test Reviewer", status="draft", status_path=status)
    assert setup_rules.load_rules(status_path=status).by_id["permit-workclass-link-fees"].status == "draft"


def test_review_refuses_an_unknown_rule_an_empty_name_and_a_rule_without_a_check(tmp_path: Path) -> None:
    status = tmp_path / "review-status.yaml"
    with pytest.raises(setup_rules.RulesError, match="no rule"):
        setup_rules.review("nope", by="Test Reviewer", status_path=status)
    with pytest.raises(setup_rules.RulesError, match="by"):
        setup_rules.review("permit-workclass-link-fees", by="  ", status_path=status)
    with pytest.raises(setup_rules.RulesError, match="not implemented"):
        setup_rules.review("fees-adjustable-tier-required", by="Test Reviewer", status_path=status)
    with pytest.raises(setup_rules.RulesError, match="covered by"):
        setup_rules.review("dep-type-workclass-links-required", by="Test Reviewer", status_path=status)
    with pytest.raises(setup_rules.RulesError, match="schema"):
        setup_rules.review("workflow-step-required", by="Test Reviewer", status_path=status)
    assert not status.exists()


def test_no_agent_reachable_path_changes_a_rule_status() -> None:
    # The spec-store MCP server is the agents' only path to the spec; it has no rule tool and never imports
    # the review function. Only `epl rules review` (an interactive terminal) calls it.
    import epl_delivery.spec.server as server_module
    from epl_delivery.spec.server import TOOL_NAMES

    assert not [n for n in TOOL_NAMES if "rule" in n]
    assert "setup_rules" not in vars(server_module) and "review" not in vars(server_module)
    source = Path(server_module.__file__).read_text()
    assert "setup_rules" not in source


# --- draft warns, reviewed fails ------------------------------------------------------------------

# rule id, how to break the clean fence so exactly this rule fires, the item it names
BREAKS = []


def _break_permit_type_without_work_class(items: list[dict]) -> list[dict]:
    extra = copy.deepcopy(_item(items, "pt-fence-sample"))
    extra["id"] = "pt-gate-sample"
    extra["attributes"].update(name="Gate (Sample)", prefix="GTS")
    return [*items, extra]


def _break_workflow_before_work_classes(items: list[dict]) -> list[dict]:
    return [i for i in items if i["kind"] not in ("work_class", "permit_type")]


def _break_fees_before_work_classes(items: list[dict]) -> list[dict]:
    return [i for i in items if i["kind"] not in ("work_class", "permit_type", "workflow")]


def _break_fee_template_without_fee(items: list[dict]) -> list[dict]:
    return [i for i in items if i["id"] != "fee-fence-sample-commercial-permit"]


def _break_layout_without_field(items: list[dict]) -> list[dict]:
    return [i for i in items if i["id"] != "cf-fence-material"]


def _break_fields_on_one_tab(items: list[dict]) -> list[dict]:
    _item(items, "cf-fence-material")["attributes"]["tab"] = "Details"
    return items


def _break_work_class_without_fee_template(items: list[dict]) -> list[dict]:
    _item(items, "wc-fence-sample-commercial")["attributes"]["fee_template"] = None
    return items


def _break_work_class_without_layout(items: list[dict]) -> list[dict]:
    _item(items, "wc-fence-sample-commercial")["attributes"]["custom_field_layout"] = None
    return items


def _break_default_status(items: list[dict]) -> list[dict]:
    _item(items, "pt-fence-sample")["attributes"]["default_status_existing"] = None
    return items


def _break_default_online_status(items: list[dict]) -> list[dict]:
    _item(items, "pt-fence-sample")["attributes"]["default_online_status_existing"] = None
    return items


CASES = {
    "dep-type-workclass-workclasses-required": (_break_permit_type_without_work_class, "pt-gate-sample"),
    "dep-workflow-upstream-workclass-required": (_break_workflow_before_work_classes, "wf-fence-sample"),
    # also names the other fee template; see _named
    "dep-fees-upstream-workclass-required": (_break_fees_before_work_classes, "ft-fence-sample-fees"),
    "dep-fees-definitions-required": (_break_fee_template_without_fee, "ft-fence-sample-commercial-fees"),
    "dep-custom-fields-fields-required": (_break_layout_without_field, "lay-fence-sample"),
    "custom-fields-tab-control-recommended": (_break_fields_on_one_tab, "lay-fence-sample"),
    "permit-workclass-link-fees": (_break_work_class_without_fee_template, "wc-fence-sample-commercial"),
    "permit-workclass-link-layout": (_break_work_class_without_layout, "wc-fence-sample-commercial"),
    "permit-default-status-from-onboarding": (_break_default_status, "pt-fence-sample"),
    "permit-default-online-status-from-onboarding": (_break_default_online_status, "pt-fence-sample"),
}


def _named(rule_id: str) -> list[str]:
    """The items the broken fence is expected to name: the fee rule names both fee templates."""
    item_id = CASES[rule_id][1]
    return sorted([item_id, "ft-fence-sample-commercial-fees"]) if rule_id == "dep-fees-upstream-workclass-required" \
        else [item_id]


@pytest.mark.parametrize("rule_id", sorted(CASES))
def test_a_draft_rule_warns_with_its_citation(rule_id: str, tmp_path: Path) -> None:
    breaker, _ = CASES[rule_id]
    findings = _rule_findings(breaker(_clean_fence()), rule_id, _rules(tmp_path))
    assert sorted(f.item_id for f in findings) == _named(rule_id)
    assert {(f.severity, f.check) for f in findings} == {("warning", "setup_rule")}
    guide = setup_rules.load_rules(status_path=tmp_path / "none.yaml").by_id[rule_id].guide_file
    assert findings[0].rule == f"{rule_id} ({guide})"
    assert findings[0].message and findings[0].fix


@pytest.mark.parametrize("rule_id", sorted(CASES))
def test_a_reviewed_rule_fails_and_only_that_rule(rule_id: str, tmp_path: Path) -> None:
    breaker, _ = CASES[rule_id]
    rules = _rules(tmp_path, rule_id)
    findings = validate_spec(breaker(_clean_fence()), rules=rules)
    # Removing items can also trip older checks (references, fee_reaches_permit_type); the setup rules are
    # the setup_rule findings, and exactly this rule's are errors.
    errors = [f for f in findings if f.check == "setup_rule" and f.severity == "error"]
    assert sorted((f.item_id, f.rule.split(" (")[0]) for f in errors) == sorted((i, rule_id) for i in _named(rule_id))
    assert not [f for f in findings if f.check == "setup_rule" and f.severity == "warning"
                and f.rule.startswith(f"{rule_id} (")]


def test_the_clean_fence_stays_clean_with_every_rule_reviewed(tmp_path: Path) -> None:
    rules = _rules(tmp_path, *sorted(CASES))
    assert validate_spec(_clean_fence(), rules=rules) == []


def test_a_work_class_without_fees_or_layout_is_excused_by_a_note(tmp_path: Path) -> None:
    items = _break_work_class_without_fee_template(_break_work_class_without_layout(_clean_fence()))
    rules = _rules(tmp_path, "permit-workclass-link-fees", "permit-workclass-link-layout")
    def setup_errors() -> list:
        return [f for f in validate_spec(items, rules=rules) if f.check == "setup_rule" and f.severity == "error"]

    assert len(setup_errors()) == 2
    _item(items, "wc-fence-sample-commercial")["notes"] = "Commercial fences are quoted by the department; no fees."
    assert setup_errors() == []


def test_a_tbd_default_status_is_not_also_flagged_by_the_status_rule() -> None:
    items = _break_default_status(_clean_fence())
    pt = _item(items, "pt-fence-sample")
    pt["tbd"] = ["attributes.default_status_existing"]
    assert _rule_findings(items, "permit-default-status-from-onboarding") == []


def test_the_online_status_rule_applies_only_to_a_type_available_online() -> None:
    items = _break_default_online_status(_clean_fence())
    _item(items, "pt-fence-sample")["attributes"]["available_online"] = False
    assert _rule_findings(items, "permit-default-online-status-from-onboarding") == []


def test_reused_templates_and_layouts_need_no_fees_or_fields_in_the_spec() -> None:
    items = _clean_fence()
    reused = {"name": "Existing Fees", "action": "reuse_existing"}
    _item(items, "ft-fence-sample-commercial-fees")["attributes"] = reused
    items = [i for i in items if i["id"] != "fee-fence-sample-commercial-permit"]
    _item(items, "lay-fence-sample")["attributes"] = {"name": "Existing Layout", "action": "reuse_existing"}
    items = [i for i in items if i["id"] != "cf-fence-material" and i["id"] != "pl-fence-materials"]
    assert _rule_findings(items, "dep-fees-definitions-required") == []
    assert _rule_findings(items, "dep-custom-fields-fields-required") == []


def test_fields_on_two_tabs_or_no_tab_are_fine() -> None:
    items = _clean_fence()
    field = _item(items, "cf-fence-material")
    field["attributes"]["tab"] = "Details"
    second = copy.deepcopy(field)
    second["id"] = "cf-fence-height"
    second["attributes"].update(label="Fence Height", tab="Site", control_type="Text Box")
    second["attributes"].pop("pick_list", None)
    second["attributes"].pop("pick_list_existing", None)
    assert _rule_findings([*items, second], "custom-fields-tab-control-recommended") == []


# --- the enforced rules keep their checks and gain citations ------------------------------------------


def _schema_findings(items: list[dict], rule_id: str) -> list:
    return [f for f in validate_spec(items) if f.rule and f.rule.startswith(f"{rule_id} (")]


def test_a_workflow_with_no_name_cites_the_template_name_rule() -> None:
    items = _clean_fence()
    _item(items, "wf-fence-sample")["attributes"]["name"] = ""
    found = _schema_findings(items, "dep-workflow-template-name-required")
    assert [(f.item_id, f.field, f.check, f.severity) for f in found] == [
        ("wf-fence-sample", "attributes.name", "schema", "error")]


def test_a_work_class_with_no_workflow_cites_the_workflow_link_rule() -> None:
    items = _clean_fence()
    del _item(items, "wc-fence-sample-residential")["attributes"]["workflow"]
    found = _schema_findings(items, "permit-workclass-link-workflow")
    assert [(f.item_id, f.field, f.severity) for f in found] == [
        ("wc-fence-sample-residential", "attributes.workflow", "error")]


def test_a_workflow_with_no_steps_cites_the_step_rule() -> None:
    items = _clean_fence()
    _item(items, "wf-fence-sample")["attributes"]["steps"] = []
    found = _schema_findings(items, "workflow-step-required")
    assert [(f.item_id, f.severity) for f in found] == [("wf-fence-sample", "error")]


def test_actions_outside_a_step_cite_the_action_parent_rule() -> None:
    items = _clean_fence()
    _item(items, "wf-fence-sample")["attributes"]["actions"] = [{"order": 1, "name": "Loose", "action_type": "Task"}]
    found = _schema_findings(items, "workflow-action-parent-required")
    assert [(f.item_id, f.field, f.severity) for f in found] == [("wf-fence-sample", "attributes.actions", "error")]


def test_an_action_naming_a_parent_step_that_does_not_exist_cites_the_parent_exists_rule() -> None:
    items = _clean_fence()
    step = _item(items, "wf-fence-sample")["attributes"]["steps"][0]
    step["actions"][0]["step"] = "Nonexistent Step"
    found = _schema_findings(items, "workflow-action-parent-exists")
    assert [(f.item_id, f.severity) for f in found] == [("wf-fence-sample", "error")]
    assert "steps[0].actions[0].step" in found[0].field


def test_a_step_with_no_action_cites_the_step_needs_action_rule() -> None:
    items = _clean_fence()
    _item(items, "wf-fence-sample")["attributes"]["steps"][0]["actions"] = []
    found = _schema_findings(items, "workflow-step-needs-action")
    assert [(f.item_id, f.severity) for f in found] == [("wf-fence-sample", "error")]


def test_review_and_inspection_actions_without_a_sub_record_cite_their_rules() -> None:
    items = _clean_fence()
    actions = [a for s in _item(items, "wf-fence-sample")["attributes"]["steps"] for a in s["actions"]]
    for action in actions:
        if action["action_type"] in ("Inspection", "Receive Submittal"):
            action.pop("sub_record", None)
            action.pop("sub_record_existing", None)
    kinds = {f.rule.split(" (")[0] for f in validate_spec(items) if f.check == "workflow_sub_records"}
    assert kinds <= {"workflow-submittal-reference-required", "workflow-inspection-reference-required"}
    assert kinds, "the fence workflow has at least one such action"


def test_an_enforced_rule_is_an_error_whatever_its_status() -> None:
    # The model refuses the item, so draft or reviewed makes no difference for the schema-enforced rules.
    items = _clean_fence()
    _item(items, "wf-fence-sample")["attributes"]["name"] = ""
    assert {f.severity for f in _schema_findings(items, "dep-workflow-template-name-required")} == {"error"}


# --- warnings do not block approval -----------------------------------------------------------------------


def _store(record: Path, role: str = "person") -> FileSpecStore:
    return FileSpecStore(record, Role(role))


def test_approval_ignores_warnings_and_refuses_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    record = tmp_path / "record"
    store = _store(record)
    for item in _fence():
        store.propose_item(item)
    store.confirm([i.id for i in store.list_items() if i.owner.value == "tyler"], as_owner="tyler", by="Test Person")
    store.confirm([i.id for i in store.list_items() if i.owner.value == "client"], as_owner="client", by="Test Person")
    assert any(f.severity == "warning" for f in store.validate())
    assert store.approve(by="Test Person").version == 1

    # With the default-status rule reviewed, the same spec is refused.
    status = tmp_path / "review-status.yaml"
    setup_rules.review("permit-default-status-from-onboarding", by="Test Reviewer", status_path=status)
    record2 = tmp_path / "record2"
    store2 = _store(record2)
    for item in _fence():
        store2.propose_item(item)
    store2.confirm([i.id for i in store2.list_items() if i.owner.value == "tyler"], as_owner="tyler", by="P")
    store2.confirm([i.id for i in store2.list_items() if i.owner.value == "client"], as_owner="client", by="P")
    monkeypatch.setenv(setup_rules.STATUS_ENV, str(status))
    with pytest.raises(LifecycleError, match="error"):
        store2.approve(by="Test Person")
