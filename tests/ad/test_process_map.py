"""Phase 9: a process map is the As-Is and To-Be of one in-scope process, written by `process-mapping`.

Every As-Is step traces to profile items and carries an evidence state; every To-Be step is a proposal with its
reason and the spec items that would implement it. The map is a file under `clients/<id>/out/ad/process-maps/`
that the A&D documents read; it is documentation, not configuration, so it is not a spec item.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from epl_delivery.ad import process_map as pm
from pydantic import ValidationError

PROFILE_IDS = {"proc-building-permit", "find-building-permit-workflow-steps-intake", "oq-review-owner"}
SPEC_IDS = {"wc-fence-new", "dec-review-owner"}


def good() -> dict:
    return {
        "process_id": "building-permit",
        "as_is": [
            {"order": 1, "actor": "Applicant", "action": "Submits the application at the counter",
             "evidence": "Confirmed", "derived_from": ["find-building-permit-workflow-steps-intake"]},
            {"order": 2, "actor": "Plan reviewer", "action": "Reviews the submittal", "evidence": "Inferred",
             "derived_from": ["proc-building-permit"], "system": "Paper"},
        ],
        "to_be": [
            {"order": 1, "actor": "Applicant", "action": "Applies online",
             "rationale": "The client wants online applications", "derived_from": ["proc-building-permit"],
             "spec_items": ["wc-fence-new"]},
        ],
        "pain_points": ["Paper routing between departments"],
        "open_points": ["dec-review-owner"],
    }


def test_a_good_map_parses_and_round_trips(tmp_path: Path) -> None:
    pmap = pm.ProcessMap.model_validate(good())
    path = pm.save(pmap, tmp_path / "clients" / "x" / "out")
    assert path == tmp_path / "clients" / "x" / "out" / "ad" / "process-maps" / "building-permit.json"
    assert pm.load(path.parent, "building-permit") == pmap
    assert pm.load_all(path.parent) == {"building-permit": pmap}
    assert json.loads(path.read_text())["process_id"] == "building-permit"


def test_every_as_is_step_traces_to_the_profile_and_every_to_be_step_gives_its_reason() -> None:
    data = good()
    data["as_is"][0]["derived_from"] = []
    with pytest.raises(ValidationError, match="derived_from"):
        pm.ProcessMap.model_validate(data)
    data = good()
    data["to_be"][0]["rationale"] = ""
    with pytest.raises(ValidationError, match="rationale"):
        pm.ProcessMap.model_validate(data)


def test_step_orders_are_unique_and_evidence_is_one_of_the_five_states() -> None:
    data = good()
    data["as_is"][1]["order"] = 1
    with pytest.raises(ValidationError, match="unique"):
        pm.ProcessMap.model_validate(data)
    data = good()
    data["as_is"][0]["evidence"] = "Probably"
    with pytest.raises(ValidationError):
        pm.ProcessMap.model_validate(data)


def test_a_confirmed_as_is_step_cannot_rest_only_on_an_inferred_item() -> None:
    # evidence is the step's own state; the check below compares it with the items it cites
    pmap = pm.ProcessMap.model_validate(good())
    states = {"find-building-permit-workflow-steps-intake": "Confirmed", "proc-building-permit": "Inferred"}
    assert pm.check(pmap, profile_ids=PROFILE_IDS, spec_ids=SPEC_IDS, decision_ids={"dec-review-owner"},
                    process_ids={"building-permit"}, profile_states=states) == []
    states["find-building-permit-workflow-steps-intake"] = "Inferred"
    problems = pm.check(pmap, profile_ids=PROFILE_IDS, spec_ids=SPEC_IDS, decision_ids={"dec-review-owner"},
                        process_ids={"building-permit"}, profile_states=states)
    assert any("Confirmed" in p and "order 1" in p for p in problems)


def test_check_names_every_unknown_reference() -> None:
    pmap = pm.ProcessMap.model_validate(good())
    problems = pm.check(pmap, profile_ids=set(), spec_ids=set(), decision_ids=set(), process_ids=set(),
                        profile_states={})
    text = "\n".join(problems)
    for needle in ("building-permit", "find-building-permit-workflow-steps-intake", "wc-fence-new",
                   "dec-review-owner"):
        assert needle in text


def test_load_all_ignores_other_files_and_reports_a_bad_map(tmp_path: Path) -> None:
    folder = tmp_path / "ad" / "process-maps"
    folder.mkdir(parents=True)
    (folder / "notes.txt").write_text("not a map")
    (folder / "bad.json").write_text(json.dumps({"process_id": "bad", "as_is": [
        {"order": 1, "actor": "A", "action": "B", "evidence": "Confirmed", "derived_from": []}]}))
    with pytest.raises(pm.ProcessMapError, match="bad.json"):
        pm.load_all(tmp_path)
    (folder / "bad.json").write_text(json.dumps({"process_id": "other"}))
    with pytest.raises(pm.ProcessMapError, match="bad.json.*other"):
        pm.load_all(tmp_path)
