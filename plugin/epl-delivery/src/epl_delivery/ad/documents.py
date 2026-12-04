"""The A&D documents, generated from the client profile, the draft spec, the decision log and the process maps
(PLAN Phase 9 step 6; docs/design/spec-authoring.md section 8).

1. Discovery report and process inventory.
2. A business process guide per in-scope process, with As-Is and To-Be.
3. The decision log, grouped by party.
4. A configuration requirements spec per permit type.

Drafting creates no new facts: every statement is an item's own text, and a statement cannot be written
without an item to trace to. Each document ends with a references table listing every item it cites with the
item's evidence or status and its source. Confidence shows in the text, never in color:

- plain: a fact the item states and a person confirmed (status confirmed, built or validated), or, for a
  profile item, evidence Confirmed;
- "Verify": inferred, needs client validation, or any proposed spec value or proposal (a To-Be step);
- "TBD": a value the sources do not give (evidence Not Explicitly Stated, an attribute listed in an item's
  `tbd`, a deferred decision);
- "Conflict": sources disagree, never resolved here.

`generate_all` writes the documents and `report.json` with the counts of populated, TBD, verify and conflict
statements and the consultant's worklist.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..documents.word import DEFAULT_AUTHOR, Flag, Statement, StatementCounts, TylerDocument
from ..spec.profile import TOPIC_COLUMNS
from ..spec.store import FileSpecStore, Role
from .process_map import ProcessMap, load_all

SUBJECT = "Assess & Define"
DONE = ("confirmed", "built", "validated")
EVIDENCE_FLAG: dict[str, Flag | None] = {
    "Confirmed": None, "Inferred": "verify", "Needs Client Validation": "verify",
    "Not Explicitly Stated": "tbd", "Conflicting Sources": "conflict",
}
PARTY_ORDER = ("client", "tyler", "joint")
PARTY_LABEL = {"client": "Client", "tyler": "Tyler", "joint": "Joint"}
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


@dataclass
class Inputs:
    profile: list[Any]
    spec: list[Any]
    maps: dict[str, ProcessMap]
    ledger: list[dict[str, Any]] = field(default_factory=list)

    def profile_of(self, kind: str) -> list[Any]:
        return [i for i in self.profile if i.kind == kind]

    def spec_of(self, kind: str) -> list[Any]:
        return [i for i in self.spec if i.kind == kind]

    @property
    def by_id(self) -> dict[str, Any]:
        return {i.id: i for i in [*self.profile, *self.spec]}


def load_inputs(record: Path, out_root: Path | None = None, profile_version: int | str | None = None,
                spec_version: int | str = "draft") -> Inputs:
    """Read a client record. The profile is its latest frozen version (Gate 1) or, with none, the draft."""
    record = Path(record)
    profile_store = FileSpecStore(record, Role.observer, collection="profile")
    version = profile_version if profile_version is not None else (profile_store.latest_version() or "draft")
    spec_store = FileSpecStore(record, Role.observer)
    out = Path(out_root) if out_root else record.parent / "out"
    return Inputs(
        profile=profile_store.list_items(version=version),
        spec=spec_store.list_items(version=spec_version),
        maps=load_all(out),
        ledger=profile_store.ledger_rows(),
    )


def _status(item: Any) -> str:
    return str(getattr(item.status, "value", item.status))


def profile_flag(item: Any) -> Flag | None:
    """How a profile item's statements read: plain when a person confirmed it or its evidence is Confirmed."""
    if _status(item) == "confirmed":
        return None
    return EVIDENCE_FLAG[item.evidence.state]


def in_tbd(item: Any, attribute: str | None) -> bool:
    """Is the attribute listed in the item's `tbd`? The validator writes the path as `attributes.<name>`; a bare
    `<name>` is accepted too."""
    return attribute is not None and bool({attribute, f"attributes.{attribute}"} & set(item.tbd))


def spec_flag(item: Any, attribute: str | None = None) -> Flag | None:
    """How a spec item's statements read. A value listed in `tbd` is TBD; a proposed value is Verify."""
    if in_tbd(item, attribute):
        return "tbd"
    if item.evidence is not None and item.evidence.state == "Conflicting Sources":
        return "conflict"
    return None if _status(item) in DONE else "verify"


@dataclass(frozen=True)
class WorkItem:
    document: str
    section: str
    item_id: str
    flag: str
    text: str


@dataclass
class Built:
    title: str
    doc: TylerDocument
    cited: set[str]
    worklist: list[WorkItem]

    @property
    def counts(self) -> StatementCounts:
        return self.doc.statement_counts()

    def save(self, path: Path) -> Path:
        return self.doc.save(path)


class _Context:
    """One document being written. It invents nothing: it only places item text."""

    def __init__(self, title: str, subtitle: str, author: str = DEFAULT_AUTHOR) -> None:
        self.title = title
        self.doc = TylerDocument(title, subtitle, author, subject=SUBJECT)
        self.items: dict[str, Any] = {}
        self.worklist: list[WorkItem] = []
        self._seen: set[tuple[str, str, str, str]] = set()
        self._headings: list[str] = []

    def heading(self, text: str, level: int = 1) -> None:
        self.doc.heading(text, level)
        self._headings = [*self._headings[: level - 1], text]

    @property
    def section(self) -> str:
        return ": ".join(self._headings)

    def cite(self, item: Any) -> str:
        self.items[item.id] = item
        return item.id

    def statement(self, text: Any, item: Any, flag: Flag | None = None) -> Statement:
        if item is None or not hasattr(item, "id"):
            raise TypeError("a statement needs the item it traces to")
        self.cite(item)
        text = "" if text is None else str(text)
        statement = Statement(text, flag)
        if flag:
            key = (self.section, item.id, flag, text)
            if key not in self._seen:
                self._seen.add(key)
                self.worklist.append(WorkItem(self.title, self.section, item.id, flag, text))
        return statement

    def profile_value(self, value: Any, item: Any) -> Statement | str:
        if value in (None, "", []):
            return ""
        return self.statement(value, item, profile_flag(item))

    def spec_value(self, value: Any, item: Any, attribute: str | None = None, required: bool = False,
                   ) -> Statement | str:
        if value in (None, "", []):
            if required or in_tbd(item, attribute):
                return self.statement("", item, "tbd")
            return ""
        if isinstance(value, bool):
            value = "Yes" if value else "No"
        elif isinstance(value, list):
            value = ", ".join(str(v) for v in value)
        return self.statement(value, item, spec_flag(item, attribute))

    def references(self) -> None:
        if not self.items:
            return
        self.heading("References", 1)
        self.doc.note("Each item cited above, with its evidence or status and its source.")
        rows = []
        for item_id in sorted(self.items):
            item = self.items[item_id]
            if getattr(item, "evidence", None) is not None:
                refs = f" ({', '.join(item.evidence.refs)})" if item.evidence.refs else ""
                state = f"{_status(item)}; evidence {item.evidence.state}{refs}"
            else:
                state = _status(item)
            rows.append([item.id, item.kind, state, item.source.reference])
        self.doc.table(["Ref", "Kind", "Status and evidence", "Source"], rows, [1.9, 1.0, 1.7, 1.9])

    def finish(self) -> Built:
        self.references()
        return Built(self.title, self.doc, set(self.items), self.worklist)


def _legend(ctx: _Context) -> None:
    ctx.doc.note("How to read this document: plain text is a confirmed fact. Verify marks something inferred, "
                 "unconfirmed or proposed. TBD marks a value the sources do not give. Conflict marks sources that "
                 "disagree. Each row names the item it comes from in the Ref column, and the References table at "
                 "the end gives each item's source.")


def _jurisdiction(inp: Inputs) -> Any:
    found = inp.profile_of("jurisdiction")
    if not found:
        raise KeyError("the profile has no jurisdiction item")
    return found[0]


def _by_module(processes: list[Any]) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = defaultdict(list)
    for p in processes:
        out[p.attributes.module].append(p)
    return dict(sorted(out.items()))


# --- 1. discovery report ----------------------------------------------------------------------------------------


def discovery_report(inp: Inputs, author: str = DEFAULT_AUTHOR) -> Built:
    jur = _jurisdiction(inp)
    a = jur.attributes
    ctx = _Context("Discovery Report", f"{a.name}: {SUBJECT}", author)
    ctx.heading("Discovery Report", 1)
    _legend(ctx)

    ctx.heading("Jurisdiction", 2)
    ctx.doc.table(["Item", "Value", "Ref"], [
        ["Name", ctx.profile_value(a.name, jur), jur.id],
        ["State or province", ctx.profile_value(a.state, jur), jur.id],
        ["Type", ctx.profile_value(a.jurisdiction_type, jur), jur.id],
        ["Website", ctx.profile_value(a.base_url, jur), jur.id],
        ["Official domains", ctx.profile_value(", ".join(a.official_domains), jur), jur.id],
        ["Departments", ctx.profile_value(", ".join(a.known_departments), jur), jur.id],
    ], [1.5, 3.4, 1.6])

    ctx.heading("Scope", 2)
    scope = sorted(inp.profile_of("scope_item"), key=lambda i: (i.attributes.module, i.id))
    if scope:
        ctx.doc.table(["Module", "In scope", "Description", "Contract reference", "Ref"], [
            [i.attributes.module, ctx.profile_value("Yes" if i.attributes.in_scope else "No", i),
             ctx.profile_value(i.attributes.description, i),
             ctx.profile_value(i.attributes.contract_reference, i), i.id] for i in scope],
            [1.1, 0.7, 1.7, 1.6, 1.4])
    else:
        ctx.doc.paragraph("No scope items are recorded.", "tbd")
        ctx.cite(jur)

    ctx.heading("Coverage of the module catalog", 2)
    coverage = sorted(inp.profile_of("coverage"), key=lambda i: (i.attributes.domain_type, i.attributes.domain))
    if coverage:
        rows = []
        for i in coverage:
            c = i.attributes
            checked = ", ".join(n for n, flag in (("website", c.website_checked), ("code", c.code_checked),
                                                  ("fees", c.fees_checked), ("forms", c.forms_checked)) if flag)
            rows.append([c.domain, ctx.statement(c.status, i, profile_flag(i)), checked or "none",
                         ctx.profile_value(c.notes, i), i.id])
        ctx.doc.table(["Domain", "Status", "Checked", "Notes", "Ref"], rows, [1.2, 1.4, 1.1, 1.6, 1.2])

    ctx.heading("Process inventory", 2)
    findings = Counter(f.attributes.process for f in inp.profile_of("finding"))
    processes = sorted(inp.profile_of("process"), key=lambda p: (p.attributes.name, p.id))
    if not processes:
        ctx.doc.paragraph("No processes are recorded.", "tbd")
        ctx.cite(jur)
    for module, group in _by_module(processes).items():
        ctx.heading(module, 3)
        ctx.doc.table(["Process", "Department", "Scope status", "Findings", "Ref"], [
            [ctx.profile_value(p.attributes.name, p), ctx.profile_value(p.attributes.department, p),
             ctx.profile_value(p.attributes.scope_status.replace("_", " "), p), str(findings.get(p.id, 0)), p.id]
            for p in group], [1.8, 1.4, 1.1, 0.7, 1.5])

    legacy = sorted(inp.profile_of("legacy_profile"), key=lambda i: (i.attributes.name, i.id))
    if legacy:
        ctx.heading("Legacy system", 2)
        ctx.doc.table(["Record type", "Catalog status", "Permits", "Issues found", "Ref"], [
            [ctx.profile_value(i.attributes.name, i), ctx.profile_value(i.attributes.catalog_status, i),
             ctx.profile_value(str(i.attributes.permit_count), i), str(len(i.attributes.issues)), i.id]
            for i in legacy], [2.0, 1.2, 0.9, 1.0, 1.4])

    ctx.heading("Open questions", 2)
    questions = sorted(inp.profile_of("open_question"),
                       key=lambda i: (PRIORITY_ORDER[i.attributes.priority], i.id))
    if questions:
        ctx.doc.table(["Priority", "Question", "Blocks", "Ref"], [
            [i.attributes.priority, ctx.profile_value(i.attributes.question, i), ", ".join(i.attributes.blocks), i.id]
            for i in questions], [0.8, 3.1, 1.5, 1.1])
    else:
        ctx.doc.note("No open questions are recorded.")

    if inp.ledger:
        ctx.heading("Sources", 2)
        by_class = Counter(r.get("source_class", "unknown") for r in inp.ledger if r.get("status") == "ingested")
        ctx.doc.table(["Source class", "Documents ingested"], [[k, str(n)] for k, n in sorted(by_class.items())],
                      [3.0, 2.0])
    return ctx.finish()


# --- 2. business process guide ----------------------------------------------------------------------------------


def _process(inp: Inputs, process_id: str) -> Any:
    for p in inp.profile_of("process"):
        if p.attributes.process_id == process_id:
            return p
    raise KeyError(f"no process {process_id} in the profile")


def _as_is_from_map(ctx: _Context, inp: Inputs, pmap: ProcessMap, process: Any) -> None:
    rows = []
    for step in sorted(pmap.as_is, key=lambda s: s.order):
        cited = [inp.by_id[r] for r in step.derived_from if r in inp.by_id]
        for c in cited:
            ctx.cite(c)
        flag = EVIDENCE_FLAG[step.evidence]
        rows.append([str(step.order), step.actor, ctx.statement(step.action, cited[0] if cited else process, flag),
                     step.system or "", ", ".join(step.derived_from)])
    ctx.doc.table(["Step", "Actor", "Action", "System", "Ref"], rows, [0.5, 1.3, 2.6, 0.8, 1.3])


def _as_is_from_findings(ctx: _Context, steps: list[Any]) -> None:
    ctx.doc.table(["Step", "Name", "Owner", "Notes", "Ref"], [
        [f.attributes.details.get("order", ""),
         ctx.statement(f.attributes.details.get("name", f.attributes.name), f, profile_flag(f)),
         ctx.profile_value(f.attributes.details.get("owner"), f),
         ctx.profile_value(f.attributes.details.get("notes"), f), f.id] for f in steps],
        [0.5, 1.9, 1.2, 1.7, 1.2])


def _topic_table(ctx: _Context, topic: str, findings: list[Any]) -> None:
    shown = [c for c in TOPIC_COLUMNS[topic] if c != "name"][:2]
    rows = []
    for f in findings:
        cells: list[Statement | str] = [ctx.statement(f.attributes.name, f, profile_flag(f))]
        cells += [ctx.profile_value(f.attributes.details.get(c), f) for c in shown]
        cells.append(f.id)
        rows.append(cells)
    ctx.doc.table(["Finding", *[c.replace("_", " ").capitalize() for c in shown], "Ref"], rows,
                  [2.0, 1.6, 1.6, 1.3])


def process_guide(inp: Inputs, process_id: str, author: str = DEFAULT_AUTHOR) -> Built:
    process = _process(inp, process_id)
    a = process.attributes
    jur = _jurisdiction(inp)
    ctx = _Context(f"Business Process Guide: {a.name}", f"{jur.attributes.name}: {SUBJECT}", author)
    ctx.heading(a.name, 1)
    _legend(ctx)

    ctx.heading("Purpose", 2)
    ctx.cite(process)
    if a.purpose:
        ctx.doc.paragraph(a.purpose, profile_flag(process))
    else:
        ctx.doc.paragraph("The sources do not state this process's purpose.", "tbd")
    ctx.doc.table(["Item", "Value", "Ref"], [
        ["Module", ctx.profile_value(a.module, process), process.id],
        ["Department", ctx.profile_value(a.department, process), process.id],
        ["Family", ctx.profile_value(a.family, process), process.id],
        ["Scope status", ctx.profile_value(a.scope_status.replace("_", " "), process), process.id],
    ], [1.5, 3.4, 1.6])

    pmap = inp.maps.get(process_id)
    mine = sorted((f for f in inp.profile_of("finding") if f.attributes.process == process.id),
                  key=lambda f: (f.attributes.topic, f.attributes.name, f.id))

    ctx.heading("As-Is", 2)
    if pmap and pmap.as_is:
        _as_is_from_map(ctx, inp, pmap, process)
    else:
        steps = sorted((f for f in mine if f.attributes.topic == "workflow_steps"),
                       key=lambda f: (f.attributes.details.get("order", "999").zfill(3), f.id))
        if steps:
            _as_is_from_findings(ctx, steps)
        else:
            ctx.doc.paragraph("The sources record no As-Is steps for this process.", "tbd")
    for topic in sorted({f.attributes.topic for f in mine}):
        ctx.heading(topic.replace("_", " ").capitalize(), 3)
        _topic_table(ctx, topic, [f for f in mine if f.attributes.topic == topic])

    ctx.heading("To-Be (a proposal for the workshop)", 2)
    if pmap and pmap.to_be:
        ctx.doc.note("These steps are proposals. They are not agreed until the client confirms them.")
        rows = []
        for step in sorted(pmap.to_be, key=lambda s: s.order):
            refs = [*step.derived_from, *step.spec_items]
            anchor = next((inp.by_id[r] for r in refs if r in inp.by_id), process)
            rows.append([str(step.order), step.actor, ctx.statement(step.action, anchor, "verify"),
                         step.rationale, ", ".join(refs)])
        ctx.doc.table(["Step", "Actor", "Proposed step", "Why", "Ref"], rows, [0.5, 1.2, 2.0, 1.7, 1.1])
    else:
        ctx.doc.paragraph("No To-Be proposal has been drafted for this process.", "tbd")
    if pmap and pmap.pain_points:
        ctx.heading("Pain points", 3)
        ctx.doc.bullets([Statement(p, "verify") for p in pmap.pain_points])
        ctx.worklist.extend(WorkItem(ctx.title, ctx.section, process.id, "verify", p) for p in pmap.pain_points)

    items = [i for i in inp.spec if i.kind != "decision" and i.process == process_id]
    if items:
        ctx.heading("Configuration items", 2)
        ctx.doc.table(["Kind", "Name", "Status", "Fit-gap", "Ref"], [
            [i.kind.replace("_", " "), ctx.statement(i.display_name(), i, spec_flag(i)), _status(i),
             i.fit_gap.status if i.fit_gap else "not compared", i.id]
            for i in sorted(items, key=lambda i: (i.kind, i.display_name(), i.id))], [1.2, 2.0, 0.9, 0.9, 1.5])

    ids = {i.id for i in items}
    finding_ids = {f.id for f in mine}
    decisions = _decisions_for(inp, process, ids, pmap)
    questions = [q for q in inp.profile_of("open_question") if set(q.attributes.blocks) & (finding_ids | {process.id})]
    if decisions or questions:
        ctx.heading("Decisions and open questions", 2)
        rows = [[d.id, ctx.statement(d.attributes.question, d), PARTY_LABEL[d.attributes.party], d.attributes.state]
                for d in decisions]
        rows += [[q.id, ctx.statement(q.attributes.question, q, profile_flag(q)), "Client", "question"]
                 for q in questions]
        ctx.doc.table(["Ref", "Question", "Party", "State"], rows, [1.7, 3.0, 0.9, 0.9])
    return ctx.finish()


def _decisions_for(inp: Inputs, process: Any, item_ids: set[str], pmap: ProcessMap | None) -> list[Any]:
    wanted = set(item_ids) | {process.id}
    open_points = set(pmap.open_points) if pmap else set()
    found = [d for d in inp.spec_of("decision")
             if d.process == process.attributes.process_id or d.id in open_points
             or set(d.attributes.blocks) & wanted or set(d.attributes.raised_from) & wanted]
    return sorted(found, key=lambda d: d.id)


# --- 3. decision log --------------------------------------------------------------------------------------------


def decision_log(inp: Inputs, author: str = DEFAULT_AUTHOR) -> Built:
    jur = _jurisdiction(inp)
    ctx = _Context("Decision Log", f"{jur.attributes.name}: {SUBJECT}", author)
    decisions = inp.spec_of("decision")
    ctx.heading("Decision Log", 1)
    _legend(ctx)
    counts = Counter(d.attributes.state for d in decisions)
    ctx.doc.note(f"Decisions: {counts.get('open', 0)} open, {counts.get('answered', 0)} answered, "
                 f"{counts.get('deferred', 0)} deferred. Only a person answers or defers a decision.")
    by_id = inp.by_id
    for party in PARTY_ORDER:
        group = sorted((d for d in decisions if d.attributes.party == party), key=lambda d: d.id)
        if not group:
            continue
        ctx.heading(PARTY_LABEL[party], 2)
        rows = []
        for d in group:
            a = d.attributes
            for blocked in a.blocks:
                if blocked in by_id:
                    ctx.cite(by_id[blocked])
            if a.state == "answered":
                outcome: Statement | str = ctx.statement(f"Answered: {a.answer}", d)
            elif a.state == "deferred":
                outcome = ctx.statement(f"Deferred: {a.defer_reason}", d, "tbd")
            else:
                outcome = "Open"
            proposed = ctx.statement(a.proposed, d, "verify") if a.proposed else ""
            rows.append([d.id, ctx.statement(a.question, d), a.decision_kind.replace("_", " "),
                         ", ".join(a.blocks), proposed, outcome])
        ctx.doc.table(["Ref", "Question", "Kind", "Blocks", "Proposed", "State"], rows,
                      [1.2, 1.9, 0.7, 1.1, 1.0, 0.6])
    if not decisions:
        ctx.doc.note("No decisions are recorded.")
        ctx.cite(jur)
    return ctx.finish()


# --- 4. configuration requirements spec -------------------------------------------------------------------------


def _money(value: Any) -> str:
    return f"${Decimal(value):,.2f}"


def _reachable(inp: Inputs, permit_type: Any) -> dict[str, list[Any]]:
    spec = {i.id: i for i in inp.spec}
    classes = sorted((i for i in inp.spec_of("work_class") if i.attributes.permit_type == permit_type.id),
                     key=lambda i: (i.attributes.name, i.id))
    workflows: dict[str, Any] = {}
    templates: dict[str, Any] = {}
    layouts: dict[str, Any] = {}
    for wc in classes:
        a = wc.attributes
        if a.workflow in spec:
            workflows[a.workflow] = spec[a.workflow]
        for ref in (a.fee_template, a.renewal_fee_template):
            if ref in spec:
                templates[ref] = spec[ref]
        for ref in (a.custom_field_layout, a.online_custom_field_layout):
            if ref in spec:
                layouts[ref] = spec[ref]
    subs: dict[str, Any] = {}
    for wf in workflows.values():
        for step in wf.attributes.steps:
            for action in step.actions:
                if action.sub_record in spec:
                    subs[action.sub_record] = spec[action.sub_record]
    fees = [i for i in inp.spec_of("fee") if i.attributes.fee_template in templates]
    fields = [i for i in inp.spec_of("custom_field") if i.attributes.layout in layouts]
    picks = {i.attributes.pick_list: spec[i.attributes.pick_list] for i in fields if i.attributes.pick_list in spec}
    return {"classes": classes, "workflows": sorted(workflows.values(), key=lambda i: i.id),
            "templates": sorted(templates.values(), key=lambda i: i.id),
            "layouts": sorted(layouts.values(), key=lambda i: i.id), "fees": fees, "fields": fields,
            "picks": list(picks.values()), "subs": sorted(subs.values(), key=lambda i: i.id)}


def _permit_type_table(ctx: _Context, pt: Any) -> None:
    a, v = pt.attributes, ctx.spec_value
    # Unlimited only when the spec says so (no_expiry). An expiration that is not stated is never shown as unlimited.
    not_stated = None if in_tbd(pt, "days_until_expire") else "Not stated"
    days = "Unlimited" if a.no_expiry else (a.days_until_expire if a.days_until_expire is not None else not_stated)
    ctx.doc.table(["Setting", "Value", "Ref"], [
        ["Name", v(a.name, pt, "name"), pt.id], ["Prefix", v(a.prefix, pt, "prefix"), pt.id],
        ["Description", v(a.description, pt, "description"), pt.id],
        ["Days until expiration", v(days, pt, "days_until_expire"), pt.id],
        ["Days until expiration from the last inspection",
         v(a.days_until_expire_from_last_inspection, pt, "days_until_expire_from_last_inspection"), pt.id],
        ["Available online", v(a.available_online, pt, "available_online"), pt.id],
        ["Online application type", v(a.online_apply_type, pt, "online_apply_type"), pt.id],
        ["Default status", v(a.default_status_existing, pt, "default_status_existing"), pt.id],
        ["Default online status", v(a.default_online_status_existing, pt, "default_online_status_existing"), pt.id],
        ["Contact types", v(a.contact_types, pt, "contact_types"), pt.id],
        ["Required licenses", v(a.required_licenses, pt, "required_licenses"), pt.id],
        ["Required documents", v(a.required_documents, pt, "required_documents"), pt.id],
    ], [2.2, 2.9, 1.4])


def _work_class_table(ctx: _Context, wc: Any, spec: dict[str, Any]) -> None:
    w, v = wc.attributes, ctx.spec_value

    def name(ref: str | None) -> str | None:
        return (spec[ref].display_name() if ref in spec else ref) if ref else None

    ctx.doc.table(["Setting", "Value", "Ref"], [
        ["Workflow", v(name(w.workflow), wc, "workflow"), w.workflow],
        ["Fee template", v(name(w.fee_template), wc, "fee_template"), w.fee_template or wc.id],
        ["Renewal fee template", v(name(w.renewal_fee_template), wc, "renewal_fee_template"),
         w.renewal_fee_template or wc.id],
        ["Custom field layout", v(name(w.custom_field_layout), wc, "custom_field_layout"),
         w.custom_field_layout or wc.id],
        ["Online layout", v(name(w.online_custom_field_layout), wc, "online_custom_field_layout"),
         w.online_custom_field_layout or wc.id],
        ["Allow online", v(w.allow_online, wc, "allow_online"), wc.id],
        ["Online address required", v(w.online_address_required, wc, "online_address_required"), wc.id],
        ["Fit-gap", wc.fit_gap.status if wc.fit_gap else "not compared", wc.id],
    ], [2.2, 2.4, 1.9])


def _workflow_table(ctx: _Context, wf: Any, spec: dict[str, Any]) -> None:
    rows = []
    for step in sorted(wf.attributes.steps, key=lambda s: s.order):
        for action in sorted(step.actions, key=lambda x: x.order):
            sub = spec[action.sub_record].display_name() if action.sub_record in spec else (
                action.sub_record_existing or "")
            rows.append([f"{step.order}. {step.name}", f"{action.order}. {action.name}", action.action_type,
                         ctx.spec_value(sub, wf), wf.id])
    ctx.doc.table(["Step", "Action", "Type", "Sub-record", "Ref"], rows, [1.4, 1.6, 1.1, 1.3, 1.1])


def _fee_table(ctx: _Context, fees: list[Any]) -> None:
    v = ctx.spec_value
    rows = []
    for f in fees:
        fa = f.attributes
        rows.append([
            str(fa.order), v(fa.display_name, f, "display_name"), fa.fee_type,
            v(_money(fa.rate) if fa.rate is not None else None, f, "rate", required=True),
            v(_money(fa.minimum) if fa.minimum is not None else None, f, "minimum"),
            v(_money(fa.maximum) if fa.maximum is not None else None, f, "maximum"),
            v(fa.effective_date.isoformat() if fa.effective_date else None, f, "effective_date", required=True),
            f.id])
    ctx.doc.table(["Order", "Fee", "Type", "Rate", "Minimum", "Maximum", "Effective", "Ref"], rows,
                  [0.5, 1.3, 0.8, 0.7, 0.7, 0.7, 0.8, 1.0])


def _field_table(ctx: _Context, fields: list[Any], spec: dict[str, Any]) -> None:
    rows = []
    for f in fields:
        fa = f.attributes
        pick = spec.get(fa.pick_list)
        values = ", ".join(x.value for x in sorted(pick.attributes.values, key=lambda x: x.order)) if pick else (
            fa.pick_list_existing or "")
        if pick:
            ctx.cite(pick)
        rows.append([fa.tab or "", ctx.spec_value(fa.label, f, "label"), fa.control_type,
                     "Yes" if fa.required else "No", ctx.spec_value(values, f, "pick_list"), f.id])
    ctx.doc.table(["Tab", "Label", "Control", "Required", "Values", "Ref"], rows, [0.8, 1.4, 0.9, 0.7, 1.5, 1.2])


def requirements_spec(inp: Inputs, permit_type_id: str, author: str = DEFAULT_AUTHOR) -> Built:
    spec = {i.id: i for i in inp.spec}
    pt = spec.get(permit_type_id)
    if pt is None or pt.kind != "permit_type":
        raise KeyError(f"no permit type {permit_type_id} in the spec")
    jur = _jurisdiction(inp)
    ctx = _Context(f"Configuration Requirements: {pt.attributes.name}", f"{jur.attributes.name}: {SUBJECT}", author)
    reach = _reachable(inp, pt)
    ctx.heading(pt.attributes.name, 1)
    _legend(ctx)

    ctx.heading("Permit type", 2)
    _permit_type_table(ctx, pt)
    if pt.notes:
        ctx.doc.bullets([ctx.statement(pt.notes, pt, spec_flag(pt))])

    ctx.heading("Work classes", 2)
    if not reach["classes"]:
        ctx.doc.paragraph("No work classes are drafted for this permit type.", "tbd")
        ctx.cite(pt)
    for wc in reach["classes"]:
        ctx.heading(wc.attributes.name, 3)
        _work_class_table(ctx, wc, spec)
        if wc.notes:
            ctx.doc.bullets([ctx.statement(wc.notes, wc, spec_flag(wc))])

    for wf in reach["workflows"]:
        ctx.heading(f"Workflow: {wf.attributes.name}", 2)
        ctx.cite(wf)
        _workflow_table(ctx, wf, spec)

    for template in reach["templates"]:
        ctx.heading(f"Fees: {template.attributes.name}", 2)
        ctx.cite(template)
        fees = sorted((f for f in reach["fees"] if f.attributes.fee_template == template.id),
                      key=lambda f: (f.attributes.order, f.id))
        if fees:
            _fee_table(ctx, fees)
        else:
            ctx.doc.paragraph("No fees are drafted for this template.", "tbd")

    for layout in reach["layouts"]:
        ctx.heading(f"Custom fields: {layout.attributes.name}", 2)
        ctx.cite(layout)
        fields = sorted((f for f in reach["fields"] if f.attributes.layout == layout.id),
                        key=lambda f: ((f.attributes.tab or ""), f.attributes.label, f.id))
        if fields:
            _field_table(ctx, fields, spec)
        else:
            ctx.doc.paragraph("No fields are drafted for this layout.", "tbd")

    if reach["subs"]:
        ctx.heading("Inspections, reviews and sub-permits", 2)
        rows = []
        for item in reach["subs"]:
            detail = (", ".join(r.name for r in item.attributes.item_reviews) if item.kind == "review_type"
                      else getattr(item.attributes, "description", None) or "")
            rows.append([item.kind.replace("_", " "), ctx.spec_value(item.display_name(), item),
                         ctx.spec_value(detail, item), item.id])
        ctx.doc.table(["Kind", "Name", "Detail", "Ref"], rows, [1.1, 1.8, 2.3, 1.3])

    members = [pt, *reach["classes"], *reach["workflows"], *reach["templates"], *reach["fees"],
               *reach["layouts"], *reach["fields"], *reach["picks"], *reach["subs"]]
    member_ids = {m.id for m in members}
    _departures(ctx, pt, members)

    blocking = [d for d in inp.spec_of("decision")
                if d.attributes.state == "open" and set(d.attributes.blocks) & member_ids]
    if blocking:
        ctx.heading("Blocked by open decisions", 2)
        ctx.doc.table(["Decision", "Question", "Blocks"], [
            [d.id, ctx.statement(d.attributes.question, d), ", ".join(sorted(set(d.attributes.blocks) & member_ids))]
            for d in sorted(blocking, key=lambda d: d.id)], [1.5, 3.2, 1.8])
    return ctx.finish()


def _departures(ctx: _Context, pt: Any, members: list[Any]) -> None:
    departures = [m for m in members if m.fit_gap and (
        m.fit_gap.status in ("gap", "need") or m.fit_gap.baseline_value != m.fit_gap.client_value)]
    ctx.heading("Fit-gap and departures from the baseline", 2)
    if not departures:
        ctx.doc.note("No departure from the baseline is recorded for this permit type.")
        ctx.cite(pt)
        return

    def shown(value: Any) -> str:
        return "" if value is None else str(value)

    ctx.doc.table(["Item", "Status", "Baseline", "Client", "Reason", "Ref"], [
        [m.display_name(), m.fit_gap.status, shown(m.fit_gap.baseline_value), shown(m.fit_gap.client_value),
         ctx.spec_value(m.fit_gap.reason, m), m.id] for m in departures], [1.2, 0.6, 0.8, 0.8, 2.0, 1.1])


# --- all of them ------------------------------------------------------------------------------------------------


def _write_json(path: Path, data: Any) -> None:
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(data, indent=1) + "\n")
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def generate_all(inp: Inputs, out_dir: Path, author: str = DEFAULT_AUTHOR) -> dict[str, Any]:
    """Write every A&D document for the inputs, and report.json. Returns the report."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    plan: list[tuple[str, Built]] = [("discovery-report.docx", discovery_report(inp, author))]
    for p in sorted(inp.profile_of("process"), key=lambda p: p.attributes.process_id):
        if p.attributes.scope_status == "in_scope":
            pid = p.attributes.process_id
            plan.append((f"business-process-guide-{pid}.docx", process_guide(inp, pid, author)))
    plan.append(("decision-log.docx", decision_log(inp, author)))
    for pt in sorted(inp.spec_of("permit_type"), key=lambda i: i.id):
        plan.append((f"requirements-spec-{pt.id}.docx", requirements_spec(inp, pt.id, author)))
    documents, worklist = [], []
    totals: Counter[str] = Counter()
    for name, built in plan:
        built.save(out / name)
        counts = asdict(built.counts) | {"total": built.counts.total}
        totals.update(counts)
        documents.append({"file": name, "title": built.title, "counts": counts, "cited": sorted(built.cited)})
        worklist += [asdict(w) for w in built.worklist]
    report = {"documents": documents,
              "totals": {k: totals.get(k, 0) for k in ("plain", "verify", "tbd", "conflict", "total")},
              "worklist": worklist}
    _write_json(out / "report.json", report)
    return report
