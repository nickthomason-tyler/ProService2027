"""The setup-guide rules as data: ids, citations, kinds and who reviewed them (D18, D34 decision 4).

`data/rules/setup-rules.yaml` defines the 22 rules, ported from the AssessDefine2026 setup rules. Every rule
is `draft` until a person reviews it: a draft rule's finding is a warning, a reviewed rule's is an error.
`data/rules/review-status.yaml` records who reviewed which rule and when. Only `review`, which the `epl rules
review` command calls from an interactive terminal, writes it; no agent tool imports it.
"""

from __future__ import annotations

import os
import tempfile
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "rules"
RULES_PATH = DATA_DIR / "setup-rules.yaml"
STATUS_PATH = DATA_DIR / "review-status.yaml"
STATUS_ENV = "EPL_RULE_STATUS_FILE"  # tests, and a lead who keeps the file elsewhere

Group = Literal["enforced", "new_check", "model_conflict", "needs_model_change"]
Status = Literal["draft", "reviewed"]


class RulesError(ValueError):
    pass


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Rule(Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,80}$")
    guide_file: str = Field(min_length=1)
    guide_year: int = Field(ge=2000, le=2100)
    kinds: list[str] = Field(min_length=1)
    group: Group
    statement: str = Field(min_length=1)
    check: str | None = None
    covered_by: list[str] = Field(default_factory=list)
    enforcement: Literal["schema", "structure"] | None = None
    needs: str | None = None
    status: Status = "draft"
    reviewed_by: str | None = None
    reviewed_on: str | None = None

    @property
    def citation(self) -> str:
        return f"{self.id} ({self.guide_file})"

    @property
    def implemented(self) -> bool:
        return bool(self.check or self.covered_by or self.enforcement)

    @model_validator(mode="after")
    def _shape(self) -> Rule:
        if sum(bool(x) for x in (self.check, self.covered_by, self.enforcement)) > 1:
            raise ValueError(f"{self.id}: give one of check, covered_by or enforcement")
        if not self.implemented and not self.needs:
            raise ValueError(f"{self.id}: a rule that is not implemented says what it needs")
        if self.status == "reviewed" and not (self.reviewed_by and self.reviewed_on):
            raise ValueError(f"{self.id}: a reviewed rule needs reviewed_by and reviewed_on")
        return self


class RuleSet:
    def __init__(self, rules: list[Rule]) -> None:
        self.all = rules
        self.by_id = {r.id: r for r in rules}

    def severity(self, rule_id: str) -> Literal["error", "warning"]:
        return "error" if self.by_id[rule_id].status == "reviewed" else "warning"

    def citation(self, rule_id: str) -> str:
        return self.by_id[rule_id].citation


def default_status_path() -> Path:
    return Path(os.environ.get(STATUS_ENV) or STATUS_PATH)


def _read(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except FileNotFoundError:
        return {}
    except yaml.YAMLError as exc:
        raise RulesError(f"{path.name} is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise RulesError(f"{path.name} must be a mapping")
    return data


def load_rules(status_path: Path | None = None, rules_path: Path | None = None) -> RuleSet:
    """The rules with their review status. A status file that names an unknown rule, or marks a rule reviewed
    without who and when, is refused."""
    definitions = _read(Path(rules_path or RULES_PATH)).get("rules") or []
    statuses = _read(Path(status_path) if status_path else default_status_path()).get("rules") or {}
    known = {d.get("id") for d in definitions}
    for rule_id in statuses:
        if rule_id not in known:
            raise RulesError(f"the review status names {rule_id}, which is not a setup-guide rule")
    rules = []
    for definition in definitions:
        merged = {**definition, **(statuses.get(definition["id"]) or {})}
        try:
            rules.append(Rule.model_validate(merged))
        except ValidationError as exc:
            problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            raise RulesError(f"{definition['id']}: {problems}") from exc
    ids = [r.id for r in rules]
    if len(ids) != len(set(ids)):
        raise RulesError("a rule id is used twice")
    by_id = {r.id: r for r in rules}
    for rule in rules:
        for part in rule.covered_by:
            if part not in by_id:
                raise RulesError(f"{rule.id} is covered by {part}, which is not a rule")
    return RuleSet(rules)


@lru_cache(maxsize=8)
def _cached(status: str, status_mtime: float, rules_mtime: float) -> RuleSet:
    return load_rules(Path(status))


def current_rules() -> RuleSet:
    """The rules as validate_spec uses them: reloaded when either file changes."""
    status = default_status_path()
    mtime = status.stat().st_mtime if status.exists() else 0.0
    return _cached(str(status), mtime, RULES_PATH.stat().st_mtime)


def check_reviewable(rule_id: str, by: str, status_path: Path | None = None) -> Rule:
    """Refuse, with the reason, a review that could not be recorded; return the rule otherwise."""
    rules = load_rules(Path(status_path) if status_path else default_status_path())
    rule = rules.by_id.get(rule_id)
    if rule is None:
        raise RulesError(f"no rule {rule_id}; `epl rules list` shows them")
    if not by or not by.strip():
        raise RulesError("say who is reviewing the rule with by")
    if rule.covered_by:
        raise RulesError(f"{rule_id} is covered by {', '.join(rule.covered_by)}; review those rules instead")
    if rule.group == "enforced":
        how = rule.enforcement or "existing"
        raise RulesError(f"{rule_id} is enforced by the {how} check and is always an error; there is nothing to review")
    if not rule.implemented:
        raise RulesError(f"{rule_id} is not implemented yet ({rule.needs}); it has no check to review")
    return rule


def review(
    rule_id: str, by: str, status: Status = "reviewed", status_path: Path | None = None, now: datetime | None = None
) -> Rule:
    """Record a person's review of a rule, or return it to draft. Only `epl rules review` calls this."""
    path = Path(status_path) if status_path else default_status_path()
    check_reviewable(rule_id, by, path)
    data = _read(path)
    entries: dict[str, Any] = dict(data.get("rules") or {})
    if status == "reviewed":
        stamp = (now or datetime.now(UTC)).replace(microsecond=0).isoformat()
        entries[rule_id] = {"status": "reviewed", "reviewed_by": by.strip(), "reviewed_on": stamp}
    else:
        entries.pop(rule_id, None)
    header = (
        "# Who reviewed which setup-guide rule, and when. Written only by `epl rules review`, run by a person in an\n"
        "# interactive terminal (D34 decision 4). A rule not listed here is `draft`: it gives a warning. A reviewed\n"
        "# rule gives an error. Do not edit by hand.\n"
    )
    body = yaml.safe_dump({"version": 1, "rules": entries}, sort_keys=True, default_flow_style=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".review-status.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(header + body)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return load_rules(path).by_id[rule_id]
