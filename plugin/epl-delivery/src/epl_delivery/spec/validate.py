"""validate_spec: the checks in docs/ARCHITECTURE.md (Checks that validate_spec runs).

Every finding names the item, the field, the check and what would fix it. The checks run on raw
item dicts so a record that no longer matches its model is reported instead of crashing the run.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from pydantic import BaseModel

from .models import SUB_RECORD_KINDS, SourceType, SpecValidationError, Status, parse_item

CHECKS = (
    "schema",
    "ids",
    "references",
    "fee_reaches_permit_type",
    "workflow_sub_records",
    "duplicates",
    "web_confirmed_by_person",
)


class Finding(BaseModel):
    item_id: str
    field: str
    check: str
    message: str
    fix: str


def _norm(value: str) -> str:
    return " ".join(value.split()).casefold()


def _schema_and_ids(
    raw_items: Iterable[dict[str, Any]], parser: Callable[[dict[str, Any]], Any] = parse_item
) -> tuple[list[Any], list[Finding]]:
    parsed: list[Any] = []
    findings: list[Finding] = []
    seen: set[str] = set()
    for raw in raw_items:
        raw_id = raw.get("id") if isinstance(raw.get("id"), str) else "?"
        try:
            item = parser(raw)
        except SpecValidationError as exc:
            kind = raw.get("kind", "?")
            for err in exc.errors:
                findings.append(Finding(
                    item_id=raw_id, field=err.field, check="schema", message=err.message,
                    fix=f"Correct {err.field} so the record matches the {kind} model",
                ))
            continue
        if item.id in seen:
            findings.append(Finding(
                item_id=item.id, field="id", check="ids", message=f"the id {item.id} is used twice",
                fix="Give each item its own id",
            ))
            continue
        seen.add(item.id)
        parsed.append(item)
    return parsed, findings


def _references(items: list[Any], by_id: dict[str, Any]) -> list[Finding]:
    findings = []
    for item in items:
        for dep in item.depends_on:
            if dep not in by_id:
                findings.append(Finding(
                    item_id=item.id, field="depends_on", check="references",
                    message=f"depends_on names {dep}, which is not in the spec",
                    fix=f"Add the item {dep}, or remove it from depends_on",
                ))
        for ref in item.references():
            kinds = " or ".join(sorted(ref.kinds))
            target = by_id.get(ref.target)
            if target is None:
                findings.append(Finding(
                    item_id=item.id, field=ref.field, check="references",
                    message=f"{ref.field} names {ref.target}, which is not in the spec",
                    fix=f"Add the {kinds} item {ref.target}, or point {ref.field} at an item that exists",
                ))
            elif target.kind not in ref.kinds:
                findings.append(Finding(
                    item_id=item.id, field=ref.field, check="references",
                    message=f"{ref.field} names {ref.target}, a {target.kind}; it must be a {kinds}",
                    fix=f"Point {ref.field} at a {kinds} item",
                ))
    return findings


def _fee_reaches_permit_type(items: list[Any], by_id: dict[str, Any]) -> list[Finding]:
    used: set[str] = set()
    for wc in (i for i in items if i.kind == "work_class"):
        permit_type = by_id.get(wc.attributes.permit_type)
        if permit_type is not None and permit_type.kind == "permit_type":
            used.update(t for t in (wc.attributes.fee_template, wc.attributes.renewal_fee_template) if t)
    findings = []
    for fee in (i for i in items if i.kind == "fee"):
        template = fee.attributes.fee_template
        if template in by_id and template not in used:
            findings.append(Finding(
                item_id=fee.id, field="attributes.fee_template", check="fee_reaches_permit_type",
                message=f"fee template {template} is not used by any work class of a permit type in the spec",
                fix=f"Point a work class's fee_template at {template}, or move the fee to a template in use",
            ))
    return findings


def _workflow_sub_records(items: list[Any]) -> list[Finding]:
    findings = []
    for wf in (i for i in items if i.kind == "workflow"):
        for step in wf.attributes.steps:
            for action in step.actions:
                kind = SUB_RECORD_KINDS.get(action.action_type)
                if kind and kind != "permit_type" and not (action.sub_record or action.sub_record_existing):
                    findings.append(Finding(
                        item_id=wf.id, field=f"attributes.steps[{step.order}].actions[{action.order}]",
                        check="workflow_sub_records",
                        message=f"{action.action_type} action {action.name!r} names no {kind}",
                        fix=f"Set sub_record to a {kind} item id, or sub_record_existing to an existing {kind}",
                    ))
    return findings


_DUPLICATE_KEYS: dict[str, tuple[str, Callable[[Any], tuple[str, ...]]]] = {
    "permit_type": ("attributes.name", lambda a: (a.name,)),
    "work_class": ("attributes.name", lambda a: (a.permit_type, a.name)),
    "workflow": ("attributes.name", lambda a: (a.name,)),
    "fee_template": ("attributes.name", lambda a: (a.name,)),
    "fee": ("attributes.display_name", lambda a: (a.fee_template, a.display_name)),
    "custom_field_layout": ("attributes.name", lambda a: (a.name,)),
    "custom_field": ("attributes.label", lambda a: (a.layout, a.label)),
    "pick_list": ("attributes.name", lambda a: (a.name,)),
    # Names must be unique across departments too, so department is not part of the key.
    "inspection_type": ("attributes.name", lambda a: (a.name,)),
    "review_type": ("attributes.name", lambda a: (a.name,)),
    # client profile kinds (Phase 8)
    "jurisdiction": ("attributes.name", lambda a: (a.name,)),
    "scope_item": ("attributes.module", lambda a: (a.module, a.description)),
    "coverage": ("attributes.domain", lambda a: (a.domain,)),
    "process": ("attributes.name", lambda a: (a.module, a.name)),
    "finding": ("attributes.name", lambda a: (a.process, a.topic, a.name)),
    "open_question": ("attributes.question", lambda a: (a.question,)),
    # Phase 8b: one item per legacy record type in each legacy environment.
    "legacy_profile": ("attributes.record_type_code", lambda a: (a.environment_id, a.record_type_code)),
}


def _duplicates(items: list[Any]) -> list[Finding]:
    first: dict[tuple[str, tuple[str, ...]], str] = {}
    findings = []
    for item in sorted(items, key=lambda i: i.id):
        field, key_of = _DUPLICATE_KEYS[item.kind]
        key = (item.kind, tuple(_norm(part) for part in key_of(item.attributes)))
        if key in first:
            findings.append(Finding(
                item_id=item.id, field=field, check="duplicates",
                message=f"{item.kind} {item.display_name()!r} duplicates {first[key]}",
                fix=f"Merge it into {first[key]}, or give it a distinct name",
            ))
        else:
            first[key] = item.id
    return findings


def _web_confirmed_by_person(items: list[Any]) -> list[Finding]:
    findings = []
    for item in items:
        if item.source.type == SourceType.web and item.status != Status.proposed and item.confirmation is None:
            findings.append(Finding(
                item_id=item.id, field="status", check="web_confirmed_by_person",
                message=f"taken from a public website and marked {item.status.value} without a person's confirmation",
                fix="Return it to proposed, or have its owner confirm it with `epl spec confirm`",
            ))
    return findings


def validate_spec(raw_items: Iterable[dict[str, Any]]) -> list[Finding]:
    items, findings = _schema_and_ids(raw_items)
    by_id = {i.id: i for i in items}
    findings += _references(items, by_id)
    findings += _fee_reaches_permit_type(items, by_id)
    findings += _workflow_sub_records(items)
    findings += _duplicates(items)
    findings += _web_confirmed_by_person(items)
    return findings


# --- client profile (Phase 8) ----------------------------------------------------------------

PROFILE_CHECKS = (
    "schema", "ids", "references", "duplicates", "web_confirmed_by_person", "evidence_sources", "coverage_complete",
)
PRIMARY_CLASSES = frozenset({"official", "client_provided", "tyler_contract"})


def _evidence_sources(items: list[Any], ledger: dict[str, dict[str, Any]]) -> list[Finding]:
    findings = []
    for item in items:
        refs = item.evidence.refs
        unknown = [r for r in refs if r not in ledger]
        for ref in unknown:
            findings.append(Finding(
                item_id=item.id, field="evidence.refs", check="evidence_sources",
                message=f"{ref} is not in the source ledger",
                fix="Add the source to the ledger, or correct the reference",
            ))
        if item.evidence.state == "Confirmed" and not unknown:
            classes = {ledger[r].get("source_class") for r in refs}
            if not classes & PRIMARY_CLASSES:
                findings.append(Finding(
                    item_id=item.id, field="evidence.state", check="evidence_sources",
                    message="Confirmed rests only on contextual sources; a contextual source cannot confirm",
                    fix="Add an official or client-provided source, or mark the item Inferred",
                ))
    return findings


def _coverage_complete(items: list[Any], catalog: Iterable[tuple[str, str]]) -> list[Finding]:
    covered = {i.attributes.domain for i in items if i.kind == "coverage"}
    return [
        Finding(
            item_id="coverage", field=domain, check="coverage_complete",
            message=f"no coverage row for the {domain_type.replace('_', ' ')} {domain}",
            fix=f"Add a coverage item for {domain} with a status",
        )
        for domain, domain_type in catalog if domain not in covered
    ]


def validate_profile(raw_items: Iterable[dict[str, Any]], ledger_rows: Iterable[dict[str, Any]]) -> list[Finding]:
    from .profile import CATALOG_DOMAINS, parse_profile_item

    items, findings = _schema_and_ids(raw_items, parser=parse_profile_item)
    by_id = {i.id: i for i in items}
    ledger = {row["source_id"]: row for row in ledger_rows if "source_id" in row}
    findings += _references(items, by_id)
    findings += _duplicates(items)
    findings += _web_confirmed_by_person(items)
    findings += _evidence_sources(items, ledger)
    findings += _coverage_complete(items, CATALOG_DOMAINS)
    return findings
