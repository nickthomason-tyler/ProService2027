"""A synthetic Example County record for the A&D document tests: a profile, a draft spec, decisions and maps.

Every value is invented. The shape covers what the documents must show: confirmed, inferred, not explicitly
stated and conflicting evidence; a fee whose rate is TBD behind a decision; a departure from the baseline;
a deferred and an answered decision; an As-Is and To-Be map.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from epl_delivery.ad.process_map import ProcessMap, save
from epl_delivery.spec.store import FileSpecStore, Role

FENCE = Path(__file__).resolve().parents[1] / "fixtures" / "fence" / "items.json"
SRC = {"type": "document", "captured": "2026-12-01"}


def _evidence(state: str, *refs: str, why: str | None = None) -> dict:
    out: dict = {"state": state, "refs": list(refs)}
    if why:
        out["rationale"] = why
    return out


def profile_items() -> list[dict]:
    def base(item_id, kind, state, refs, attributes, process="Onboarding", owner="client",
             reference="SRC-001", why=None):
        return {"id": item_id, "kind": kind, "source": {**SRC, "reference": reference}, "owner": owner,
                "process": process, "evidence": _evidence(state, *refs, why=why), "attributes": attributes}

    return [
        base("jur-example-county", "jurisdiction", "Confirmed", ["SRC-001"], {
            "name": "Example County", "state": "FL", "jurisdiction_type": "County",
            "base_url": "https://www.example.gov", "official_domains": ["example.gov"],
            "known_departments": ["Building Services", "Planning"]}, owner="tyler"),
        base("scope-permit", "scope_item", "Confirmed", ["SRC-001"], {
            "module": "permit", "in_scope": True, "description": "Permit Management",
            "contract_reference": "SRC-001 exhibit A"}, owner="tyler"),
        base("scope-code", "scope_item", "Confirmed", ["SRC-001"], {
            "module": "code", "in_scope": False, "description": "Code Enforcement",
            "contract_reference": "SRC-001 exhibit A"}, owner="tyler"),
        base("cov-permit", "coverage", "Confirmed", ["SRC-002"], {
            "domain": "permit", "domain_type": "core_module", "status": "found", "website_checked": True,
            "fees_checked": True}, reference="SRC-002"),
        base("cov-gis", "coverage", "Not Explicitly Stated", [], {
            "domain": "gis", "domain_type": "shared_domain", "status": "needs manual follow-up",
            "notes": "No GIS page was published"}, reference="SRC-002"),
        base("proc-building-residential", "process", "Confirmed", ["SRC-002"], {
            "process_id": "building-residential", "module": "permit", "family": "Building Permits",
            "name": "Residential Building Permit", "department": "Building Services",
            "purpose": "Permits for residential construction", "scope_status": "in_scope"}, reference="SRC-002"),
        base("proc-fence", "process", "Inferred", ["SRC-002"], {
            "process_id": "fence", "module": "permit", "family": "Building Permits", "name": "Fence Permit",
            "department": "Building Services", "scope_status": "in_scope"}, reference="SRC-002",
             why="The fee schedule lists a fence fee; no fence page exists"),
        base("find-building-residential-workflow-steps-intake", "finding", "Confirmed", ["SRC-002"], {
            "process": "proc-building-residential", "topic": "workflow_steps", "name": "Application intake",
            "details": {"order": "1", "name": "Receive application", "owner": "Permit technician"}},
             reference="SRC-002 page 2"),
        base("find-building-residential-workflow-steps-routing", "finding", "Conflicting Sources",
             ["SRC-002", "SRC-003"], {
                 "process": "proc-building-residential", "topic": "workflow_steps", "name": "Review routing",
                 "details": {"order": "2", "name": "Route for review",
                             "notes": "Parallel per page, sequence per form"}},
             reference="SRC-002 and SRC-003"),
        base("find-building-residential-fees-permit-fee", "finding", "Confirmed", ["SRC-004"], {
            "process": "proc-building-residential", "topic": "fees", "name": "Residential permit fee",
            "details": {"amount": "See adopted fee schedule", "calculation": "Valuation based"}},
             reference="SRC-004 page 3"),
        base("find-fence-fees-fence-fee", "finding", "Not Explicitly Stated", [], {
            "process": "proc-fence", "topic": "fees", "name": "Fence permit fee",
            "details": {"trigger": "Issuance"}}, reference="SRC-004"),
        base("oq-fence-fee", "open_question", "Needs Client Validation", [], {
            "question": "What is the fence permit fee?", "priority": "high",
            "blocks": ["find-fence-fees-fence-fee"]}, reference="SRC-004"),
    ]


def spec_items() -> list[dict]:
    items = copy.deepcopy(json.loads(FENCE.read_text()))
    for item in items:
        item["process"] = "fence"
    by_id = {i["id"]: i for i in items}
    # A fee the sources do not give: TBD behind a decision
    fee = by_id["fee-fence-sample-permit"]
    fee["attributes"].pop("rate")
    fee["attributes"].pop("effective_date", None)
    fee["tbd"] = ["attributes.rate", "attributes.effective_date"]
    fee["evidence"] = _evidence("Not Explicitly Stated")
    fee["confidence"] = "low"
    # A departure from the baseline
    pt = by_id["pt-fence-sample"]
    pt["evidence"] = _evidence("Confirmed", "SRC-002")
    pt["derived_from"] = ["proc-fence"]
    pt["fit_gap"] = {"status": "gap", "baseline_ref": "baseline 2026.1.1.17: pt-building-residential",
                     "baseline_value": 180, "client_value": 365,
                     "reason": "The client's fence permits stay valid a year"}
    pt["attributes"]["days_until_expire"] = 365
    wc = by_id["wc-fence-sample-residential"]
    wc["evidence"] = _evidence("Inferred", "SRC-002", why="Follows the residential building work class")
    wc["confidence"] = "medium"
    wc["fit_gap"] = {"status": "have", "baseline_ref": "baseline 2026.1.1.17: wc-building-residential-fence"}
    wc["notes"] = "Reuses the baseline fence work class"
    items.append({
        "id": "dec-fence-fee", "kind": "decision", "source": {**SRC, "reference": "SRC-004"}, "confidence": "low",
        "owner": "client", "process": "fence", "derived_from": ["oq-fence-fee"],
        "attributes": {"question": "What is the fence permit fee and when does it take effect?",
                       "decision_kind": "missing_value", "party": "client", "department": "Building Services",
                       "blocks": ["fee-fence-sample-permit"], "raised_from": ["oq-fence-fee"],
                       "proposed": "Use the adopted fee schedule's figure once the client names it"}})
    items.append({
        "id": "dec-fence-expiry", "kind": "decision", "source": {**SRC, "reference": "SRC-002"},
        "confidence": "medium", "owner": "client", "process": "fence",
        "attributes": {"question": "Do fence permits stay valid 365 days, not the baseline's 180?",
                       "decision_kind": "departure", "party": "client", "blocks": ["pt-fence-sample"],
                       "raised_from": [], "state": "answered", "answer": "Yes, 365 days"}})
    items.append({
        "id": "dec-fence-gl", "kind": "decision", "source": {**SRC, "reference": "SRC-004"},
        "confidence": "low", "owner": "tyler", "process": "fence",
        "attributes": {"question": "Which GL accounts take the fence fees?", "decision_kind": "design_choice",
                       "party": "joint", "blocks": [], "raised_from": [], "state": "deferred",
                       "defer_reason": "Finance is mid-year chart of accounts change"}})
    return items


def process_maps() -> list[ProcessMap]:
    return [ProcessMap.model_validate({
        "process_id": "building-residential",
        "as_is": [
            {"order": 1, "actor": "Permit technician", "action": "Receives the paper application",
             "system": "Paper", "evidence": "Confirmed",
             "derived_from": ["find-building-residential-workflow-steps-intake"]},
            {"order": 2, "actor": "Plan reviewer", "action": "Routes the plans for review", "evidence":
             "Conflicting Sources", "derived_from": ["find-building-residential-workflow-steps-routing"]},
        ],
        "to_be": [{"order": 1, "actor": "Applicant", "action": "Applies online",
                   "rationale": "The client plans to offer online applications",
                   "derived_from": ["proc-building-residential"], "spec_items": []}],
        "pain_points": ["Paper routing between departments"],
        "open_points": ["dec-fence-gl"],
    })]


def build(root: Path) -> tuple[Path, Path]:
    """Write the record and the maps under root. Returns (record dir, out dir)."""
    record, out = root / "clients" / "example" / "record", root / "clients" / "example" / "out"
    profile = FileSpecStore(record, Role.person, collection="profile")
    for item in profile_items():
        profile.propose_item(item)
    spec = FileSpecStore(record, Role.person)
    for item in spec_items():
        spec.propose_item(item)
    for pmap in process_maps():
        save(pmap, out)
    return record, out
