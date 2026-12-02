"""readiness-check: score a client profile against the per-module readiness checklists.

The checklists are data in plugin/epl-delivery/data/readiness/<module>.yaml. Each input names its
owner and the rules that satisfy it: a confirmed profile item of a given kind (and attributes), or
an ingested official or client source of a given document type. Modules are scored when a
confirmed scope item puts them in scope; `shared` is always scored. In a module checklist a
finding counts only when its process belongs to that module.

The report is computed fresh every time (D26). A person may defer an input with an owner and a
reason; Gate 1 passes when every required input is provided or deferred (D25).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from .intake import ledger as intake_ledger
from .spec.store import FileSpecStore, Role

CHECKLIST_DIR = Path(__file__).resolve().parents[2] / "data" / "readiness"
PRIMARY_CLASSES = frozenset({"official", "client_provided", "tyler_contract"})


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Rule(Strict):
    profile: str | None = None
    where: dict[str, Any] = Field(default_factory=dict)
    ledger: dict[str, str] | None = None
    # every: true means every matching item in the module must be confirmed, and at least one must exist
    # (D32: an owner for each in-scope process), instead of any one confirmed item.
    every: bool = False


class ChecklistInput(Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,80}$")
    input: str
    needed_for: str
    owner: Literal["tyler", "client"]
    comes_from: str
    required: bool
    satisfied_by: list[Rule] = Field(min_length=1)
    basis: str


class Checklist(Strict):
    module: str
    title: str
    inputs: list[ChecklistInput]


class Deferral(Strict):
    owner: Literal["tyler", "client"]
    reason: str = Field(min_length=1)
    by: str = Field(min_length=1)
    at: datetime


class Row(Strict):
    id: str
    input: str
    owner: str
    required: bool
    status: Literal["provided", "missing", "deferred"]
    satisfied_by: str | None = None


class Report(Strict):
    modules: dict[str, list[Row]]
    required_total: int
    provided: int
    deferred: dict[str, Deferral]
    missing_by_owner: dict[str, list[str]]
    score: float
    gate1_ready: bool


def load_checklists(folder: Path | None = None) -> dict[str, Checklist]:
    folder = Path(folder or CHECKLIST_DIR)
    lists = {}
    for path in sorted(folder.glob("*.yaml")):
        checklist = Checklist.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        lists[checklist.module] = checklist
    return lists


def _deferrals_path(record: Path) -> Path:
    return Path(record) / "profile" / "readiness-deferrals.json"


def load_deferrals(record: Path) -> dict[str, Deferral]:
    path = _deferrals_path(record)
    if not path.exists():
        return {}
    return {key: Deferral.model_validate(value) for key, value in json.loads(path.read_text()).items()}


def defer(record: Path, input_id: str, owner: str, reason: str, by: str, checklist_dir: Path | None = None) -> Deferral:
    """Record a person's decision to defer an input. Only the epl CLI calls this."""
    known = {i.id for c in load_checklists(checklist_dir).values() for i in c.inputs}
    if input_id not in known:
        raise KeyError(f"no readiness input {input_id} in the checklists")
    deferrals = load_deferrals(record)
    deferrals[input_id] = Deferral(owner=owner, reason=reason, by=by, at=datetime.now(UTC))
    path = _deferrals_path(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({k: v.model_dump(mode="json") for k, v in deferrals.items()}, indent=2) + "\n")
    return deferrals[input_id]


def _matches(item: Any, where: dict[str, Any]) -> bool:
    attributes = item.attributes
    return all(str(getattr(attributes, key, None)) == str(value) for key, value in where.items())


def _in_module(item: Any, module: str, process_module: dict[str, str]) -> bool:
    """A finding in a module checklist counts only when its process belongs to that module."""
    if module == "shared" or item.kind != "finding":
        return True
    return process_module.get(item.attributes.process) == module


def _satisfied(
    rule: Rule, module: str, confirmed: list[Any], process_module: dict[str, str], ledger: list[dict[str, Any]],
    items: list[Any] | None = None,
) -> str | None:
    if rule.profile and rule.every:
        candidates = [i for i in (items or []) if i.kind == rule.profile and _matches(i, rule.where)
                      and _in_module(i, module, process_module)]
        confirmed_ids = {i.id for i in confirmed}
        if candidates and all(i.id in confirmed_ids for i in candidates):
            return f"all {len(candidates)} confirmed ({', '.join(sorted(i.id for i in candidates)[:3])}" + (
                ", ..." if len(candidates) > 3 else "") + ")"
        return None
    if rule.profile:
        for item in confirmed:
            if item.kind == rule.profile and _matches(item, rule.where) and _in_module(item, module, process_module):
                return item.id
    if rule.ledger:
        for row in ledger:
            if (row.get("status") == "ingested" and row.get("source_class") in PRIMARY_CLASSES
                    and all(row.get(k) == v for k, v in rule.ledger.items())):
                return row.get("source_id")
    return None


def calculate(record: Path, checklist_dir: Path | None = None) -> Report:
    store = FileSpecStore(Path(record), Role.observer, collection="profile")
    items = store.list_items()
    confirmed = [i for i in items if i.status.value == "confirmed"]
    process_module = {i.id: i.attributes.module for i in items if i.kind == "process"}
    ledger = intake_ledger.with_classifications(record, store.ledger_rows())  # crawled sources Intake typed (D31)
    lists = load_checklists(checklist_dir)
    deferrals = load_deferrals(record)
    in_scope = {i.attributes.module for i in confirmed if i.kind == "scope_item" and i.attributes.in_scope}
    modules = [m for m in lists if m == "shared" or m in in_scope]

    report_modules: dict[str, list[Row]] = {}
    missing_by_owner: dict[str, list[str]] = {}
    required_total = provided = 0
    used_deferrals: dict[str, Deferral] = {}
    for module in modules:
        rows = []
        for entry in lists[module].inputs:
            matches = (_satisfied(r, module, confirmed, process_module, ledger, items) for r in entry.satisfied_by)
            source = next((s for s in matches if s), None)
            if source:
                status = "provided"
            elif entry.id in deferrals:
                status = "deferred"
                used_deferrals[entry.id] = deferrals[entry.id]
            else:
                status = "missing"
            if entry.required:
                required_total += 1
                provided += status == "provided"
                if status == "missing":
                    missing_by_owner.setdefault(entry.owner, []).append(entry.id)
            rows.append(Row(id=entry.id, input=entry.input, owner=entry.owner, required=entry.required,
                            status=status, satisfied_by=source))
        report_modules[module] = rows
    return Report(
        modules=report_modules,
        required_total=required_total,
        provided=provided,
        deferred=used_deferrals,
        missing_by_owner=missing_by_owner,
        score=round(provided / required_total, 3) if required_total else 1.0,
        gate1_ready=not missing_by_owner,
    )
