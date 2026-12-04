"""Phase 9 step 6: the A&D documents are generated from the profile, the draft spec, the decisions and the maps.

Drafting creates no new facts. Every statement traces to an item; confidence shows in the text (plain, Verify,
TBD, Conflict); the report gives the counts and the consultant's worklist.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import docx
import pytest
import sample_record
from epl_delivery.ad import documents as ad
from epl_delivery.documents.word import StatementCounts


@pytest.fixture
def inputs(tmp_path: Path) -> ad.Inputs:
    record, out = sample_record.build(tmp_path)
    return ad.load_inputs(record, out)


def read(path: Path) -> tuple[list[str], list[list[str]]]:
    document = docx.Document(str(path))
    paragraphs = [p.text for p in document.paragraphs]
    rows = [[c.text for c in row.cells] for table in document.tables for row in table.rows]
    return paragraphs, rows


def all_text(path: Path) -> str:
    paragraphs, rows = read(path)
    return "\n".join(paragraphs + [" | ".join(r) for r in rows])


# --- flags -------------------------------------------------------------------------------------------


def test_profile_flags_follow_the_evidence_state_and_a_persons_confirmation(inputs: ad.Inputs) -> None:
    by_id = {i.id: i for i in inputs.profile}
    assert ad.profile_flag(by_id["jur-example-county"]) is None
    assert ad.profile_flag(by_id["proc-fence"]) == "verify"  # Inferred
    assert ad.profile_flag(by_id["oq-fence-fee"]) == "verify"  # Needs Client Validation
    assert ad.profile_flag(by_id["find-fence-fees-fence-fee"]) == "tbd"  # Not Explicitly Stated
    assert ad.profile_flag(by_id["find-building-residential-workflow-steps-routing"]) == "conflict"
    confirmed = by_id["proc-fence"].model_copy(update={"status": "confirmed"})
    assert ad.profile_flag(confirmed) is None  # a person confirmed it


def test_spec_flags_name_tbd_fields_and_confirmation(inputs: ad.Inputs) -> None:
    by_id = {i.id: i for i in inputs.spec}
    fee = by_id["fee-fence-sample-permit"]
    assert ad.spec_flag(fee, "rate") == "tbd" and ad.spec_flag(fee, "order") == "verify"
    assert ad.spec_flag(by_id["fee-fence-sample-plan-review"]) == "verify"  # proposed, not yet confirmed
    done = by_id["fee-fence-sample-plan-review"].model_copy(update={"status": "confirmed"})
    assert ad.spec_flag(done) is None


# --- the discovery report ------------------------------------------------------------------------------


def test_discovery_report_opens_with_heading_one_and_holds_the_profile(inputs: ad.Inputs, tmp_path: Path) -> None:
    built = ad.discovery_report(inputs)
    path = built.save(tmp_path / "d.docx")
    document = docx.Document(str(path))
    assert document.paragraphs[0].style.name == "Heading 1"
    assert not any(p.style.name in ("Title", "Subtitle") for p in document.paragraphs)
    text = all_text(path)
    for needle in ("Example County", "Permit Management", "Residential Building Permit", "Building Services",
                   "What is the fence permit fee?"):
        assert needle in text
    paragraphs, rows = read(path)
    scope = next(r for r in rows if "Code Enforcement" in " ".join(r))
    assert "No" in scope  # out of scope
    assert any("TBD" in " ".join(r) and "gis" in " ".join(r).lower() for r in rows)
    assert "\u2014" not in text


def test_every_item_cited_in_a_document_is_listed_in_its_references_with_its_source(
        inputs: ad.Inputs, tmp_path: Path) -> None:
    built = ad.discovery_report(inputs)
    path = built.save(tmp_path / "d.docx")
    _, rows = read(path)
    cited_ids = {r[0] for r in rows if r and re.fullmatch(r"[a-z0-9][a-z0-9-]+", r[0])}
    appendix = {r[0]: r for r in rows if len(r) == 4 and r[0] in built.cited}
    assert built.cited and built.cited <= cited_ids
    assert set(appendix) == built.cited
    assert "SRC-002" in " ".join(appendix["proc-building-residential"])
    known = {i.id for i in inputs.profile} | {i.id for i in inputs.spec}
    assert built.cited <= known


def test_the_worklist_names_each_statement_that_needs_the_consultant(inputs: ad.Inputs) -> None:
    built = ad.discovery_report(inputs)
    flagged = {(w.item_id, w.flag) for w in built.worklist}
    assert ("find-fence-fees-fence-fee", "tbd") in flagged or ("cov-gis", "tbd") in flagged
    assert ("proc-fence", "verify") in flagged
    assert built.counts.total > 0 and built.counts.tbd + built.counts.verify + built.counts.conflict == len(
        [w for w in built.worklist])
    assert all(w.document == "Discovery Report" and w.section for w in built.worklist)


# --- the process guide ---------------------------------------------------------------------------------


def test_the_process_guide_shows_as_is_to_be_and_what_it_leans_on(inputs: ad.Inputs, tmp_path: Path) -> None:
    built = ad.process_guide(inputs, "building-residential")
    path = built.save(tmp_path / "g.docx")
    paragraphs, rows = read(path)
    assert docx.Document(str(path)).paragraphs[0].style.name == "Heading 1"
    joined = " | ".join(" ".join(r) for r in rows)
    assert "Receives the paper application" in joined and "Applies online" in joined
    conflict = next(r for r in rows if "Routes the plans for review" in " ".join(r))
    assert "Conflict:" in " ".join(conflict)
    to_be = next(r for r in rows if "Applies online" in " ".join(r))
    assert "Verify:" in " ".join(to_be)  # a proposal is never stated as fact
    assert "Paper routing between departments" in " ".join(paragraphs)
    assert "dec-fence-gl" in joined  # the map's open point


def test_a_process_with_no_map_falls_back_to_its_workflow_step_findings(inputs: ad.Inputs, tmp_path: Path) -> None:
    inputs.maps.clear()
    built = ad.process_guide(inputs, "building-residential")
    _, rows = read(built.save(tmp_path / "g.docx"))
    joined = " | ".join(" ".join(r) for r in rows)
    assert "Receive application" in joined and "Route for review" in joined
    assert any(w.flag == "conflict" for w in built.worklist)


def test_the_guide_lists_the_spec_items_of_the_process_and_its_decisions(inputs: ad.Inputs, tmp_path: Path) -> None:
    built = ad.process_guide(inputs, "fence")
    _, rows = read(built.save(tmp_path / "g.docx"))
    joined = " | ".join(" ".join(r) for r in rows)
    assert "pt-fence-sample" in joined and "dec-fence-fee" in joined
    with pytest.raises(KeyError, match="no-such"):
        ad.process_guide(inputs, "no-such")


# --- the decision log ------------------------------------------------------------------------------------


def test_the_decision_log_groups_by_party_and_shows_each_state(inputs: ad.Inputs, tmp_path: Path) -> None:
    built = ad.decision_log(inputs)
    path = built.save(tmp_path / "log.docx")
    paragraphs, rows = read(path)
    headings = [p.text for p in docx.Document(str(path)).paragraphs if p.style.name.startswith("Heading")]
    assert [h for h in headings if h in ("Client", "Joint", "Tyler")] == ["Client", "Joint"]
    text = all_text(path)
    assert "What is the fence permit fee and when does it take effect?" in text
    open_row = next(r for r in rows if r[0] == "dec-fence-fee")
    assert "pt-fence-sample" not in " ".join(open_row) and "fee-fence-sample-permit" in " ".join(open_row)
    assert "Verify:" in " ".join(open_row)  # the proposal
    answered = next(r for r in rows if r[0] == "dec-fence-expiry")
    assert "Yes, 365 days" in " ".join(answered) and "Verify" not in " ".join(answered)
    deferred = next(r for r in rows if r[0] == "dec-fence-gl")
    assert "TBD:" in " ".join(deferred) and "mid-year" in " ".join(deferred)
    assert "1 open" in text and "1 answered" in text and "1 deferred" in text


def test_every_open_decision_appears_in_the_log(inputs: ad.Inputs, tmp_path: Path) -> None:
    built = ad.decision_log(inputs)
    _, rows = read(built.save(tmp_path / "log.docx"))
    ids = {r[0] for r in rows}
    assert {i.id for i in inputs.spec if i.kind == "decision"} <= ids


# --- the requirements spec -------------------------------------------------------------------------------


def test_the_requirements_spec_shows_values_tbd_departures_and_blockers(inputs: ad.Inputs, tmp_path: Path) -> None:
    built = ad.requirements_spec(inputs, "pt-fence-sample")
    path = built.save(tmp_path / "req.docx")
    paragraphs, rows = read(path)
    assert docx.Document(str(path)).paragraphs[0].style.name == "Heading 1"
    joined = " | ".join(" ".join(r) for r in rows)
    for needle in ("Fence (Sample)", "FENS", "Residential", "Commercial", "Plan Review Fee", "Fence Material",
                   "Wood", "Vinyl", "Final Fence", "Fence Plan Review"):
        assert needle in joined or needle in " ".join(paragraphs), needle
    permit_fee = next(r for r in rows if "Permit Fee" in " ".join(r) and "fee-fence-sample-permit" in " ".join(r))
    assert "TBD" in " ".join(permit_fee) and "75" not in " ".join(permit_fee)  # never a figure from memory
    departure = next(r for r in rows if "365" in " ".join(r) and "180" in " ".join(r))
    assert "The client's fence permits stay valid a year" in " ".join(departure)
    assert any("dec-fence-fee" in " ".join(r) and "fee-fence-sample-permit" in " ".join(r) for r in rows)
    assert built.counts.tbd >= 1 and any(w.flag == "tbd" and w.item_id == "fee-fence-sample-permit"
                                         for w in built.worklist)


def test_requirements_spec_refuses_an_item_that_is_not_a_permit_type(inputs: ad.Inputs) -> None:
    with pytest.raises(KeyError):
        ad.requirements_spec(inputs, "wc-fence-sample-residential")


# --- all of them -------------------------------------------------------------------------------------------


def test_generate_all_writes_the_documents_and_the_report(inputs: ad.Inputs, tmp_path: Path) -> None:
    out = tmp_path / "ad-out"
    report = ad.generate_all(inputs, out)
    names = sorted(p.name for p in out.glob("*.docx"))
    assert names == ["business-process-guide-building-residential.docx", "business-process-guide-fence.docx",
                     "decision-log.docx", "discovery-report.docx", "requirements-spec-pt-fence-sample.docx"]
    assert not list(out.glob(".*.tmp"))
    assert report["documents"] and set(report) >= {"documents", "totals", "worklist"}
    totals = report["totals"]
    assert totals["tbd"] >= 2 and totals["total"] == sum(totals[k] for k in ("plain", "verify", "tbd", "conflict"))
    assert (out / "report.json").exists() and json.loads((out / "report.json").read_text())["totals"] == totals
    for entry in report["documents"]:
        assert set(entry) >= {"file", "title", "counts"} and entry["counts"]["total"] > 0
    assert ad.generate_all(inputs, out)["totals"] == totals  # deterministic


def test_no_document_carries_an_em_dash_or_a_template_sample(inputs: ad.Inputs, tmp_path: Path) -> None:
    ad.generate_all(inputs, tmp_path / "o")
    for path in (tmp_path / "o").glob("*.docx"):
        text = all_text(path)
        assert "\u2014" not in text and "Mini-Style Guide" not in text and "Body Title" not in text


def test_a_statement_needs_an_item_to_trace_to() -> None:
    ctx = ad._Context("Discovery Report", "Example County")
    with pytest.raises(TypeError):
        ctx.statement("a fact with no item", None)  # type: ignore[arg-type]


def test_counts_are_a_statement_counts_value(inputs: ad.Inputs) -> None:
    assert isinstance(ad.decision_log(inputs).counts, StatementCounts)


# --- TBD paths: the validator writes them as attributes.<name> ------------------------------------------


def test_tbd_is_recognised_as_attributes_dot_name_and_as_the_bare_name(inputs: ad.Inputs) -> None:
    fee = {i.id: i for i in inputs.spec}["fee-fence-sample-permit"]
    assert ad.spec_flag(fee.model_copy(update={"tbd": ["attributes.rate"]}), "rate") == "tbd"
    assert ad.spec_flag(fee.model_copy(update={"tbd": ["rate"]}), "rate") == "tbd"
    assert ad.spec_flag(fee.model_copy(update={"tbd": []}), "rate") == "verify"


def test_an_expiration_marked_tbd_never_reads_unlimited(inputs: ad.Inputs, tmp_path: Path) -> None:
    pt = {i.id: i for i in inputs.spec}["pt-fence-sample"]
    attributes = pt.attributes.model_copy(update={"days_until_expire": None})
    unset = pt.model_copy(update={"attributes": attributes, "tbd": ["attributes.days_until_expire"]})
    spec = [unset if i.id == pt.id else i for i in inputs.spec]
    built = ad.requirements_spec(inputs.__class__(**{**inputs.__dict__, "spec": spec}), pt.id)
    _, rows = read(built.save(tmp_path / "req.docx"))
    expiry = next(r for r in rows if r[0] == "Days until expiration")
    assert "Unlimited" not in expiry[1] and "TBD" in expiry[1]


def _expiry_row(inputs: ad.Inputs, tmp_path: Path, **change: object) -> list[str]:
    pt = {i.id: i for i in inputs.spec}["pt-fence-sample"]
    attributes = pt.attributes.model_copy(update=change)
    spec = [pt.model_copy(update={"attributes": attributes, "tbd": []}) if i.id == pt.id else i for i in inputs.spec]
    built = ad.requirements_spec(inputs.__class__(**{**inputs.__dict__, "spec": spec}), pt.id)
    _, rows = read(built.save(tmp_path / "req.docx"))
    return next(r for r in rows if r[0] == "Days until expiration")


def test_an_expiry_the_spec_states_as_none_reads_unlimited(inputs: ad.Inputs, tmp_path: Path) -> None:
    row = _expiry_row(inputs, tmp_path, days_until_expire=None, no_expiry=True)
    assert "Unlimited" in row[1]


def test_an_expiry_the_spec_does_not_state_reads_not_stated_never_unlimited(inputs: ad.Inputs, tmp_path: Path) -> None:
    row = _expiry_row(inputs, tmp_path, days_until_expire=None, no_expiry=False)
    assert "Not stated" in row[1] and "Unlimited" not in row[1]
