"""The spec store: a draft, frozen numbered versions, and the lifecycle enforced by role.

Default storage (decision O2): one directory per client record, one JSON file per item, and an
append-only event log.

    <record>/spec/draft/<item-id>.json
    <record>/spec/versions/<n>/items/<item-id>.json     read-only once written
    <record>/spec/versions/<n>/manifest.json            version, approver, content hash
    <record>/spec/events.jsonl                          every change to the spec, in order
    <record>/change-log.jsonl                           Configuration's writes (never returned to Validation)
    <record>/results.jsonl                              Validation's test results

The lifecycle table in docs/ARCHITECTURE.md is enforced here, by role. A refusal raises
LifecycleError naming the rule, so the caller knows why it was stopped.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel

from .models import (
    Confirmation,
    Owner,
    Status,
    content_of,
    parse_change_entry,
    parse_item,
    parse_test_result,
)
from .profile import parse_profile_item
from .validate import Finding, validate_profile, validate_spec


class Role(StrEnum):
    intake = "intake"
    assess_define = "assess_define"
    configuration = "configuration"
    validation = "validation"
    person = "person"
    observer = "observer"


COLLECTIONS = ("spec", "profile")
# Who may propose and edit items in each collection (docs/ARCHITECTURE.md, Agents).
EDITORS: dict[str, frozenset[Role]] = {
    "spec": frozenset({Role.assess_define, Role.person}),
    "profile": frozenset({Role.intake, Role.person}),
}


class LifecycleError(Exception):
    def __init__(self, rule: str, message: str) -> None:
        self.rule = rule
        super().__init__(f"[{rule}] {message}")


class VersionManifest(BaseModel):
    version: int
    approved_by: str
    approved_at: datetime
    content_hash: str
    item_count: int
    item_ids: list[str]


class SpecStore(Protocol):
    """The interface every storage back end implements (decision O2 may replace the file store)."""

    def get_item(self, item_id: str, version: int | str = "draft") -> Any: ...
    def list_items(self, kind: str | None = None, status: str | None = None,
                   version: int | str = "draft") -> list[Any]: ...
    def propose_item(self, data: dict[str, Any]) -> Any: ...
    def update_item(self, data: dict[str, Any]) -> Any: ...
    def confirm(self, item_ids: Iterable[str], as_owner: str, by: str, via: str = "cli") -> list[Any]: ...
    def set_status(self, item_id: str, status: str) -> Any: ...
    def validate(self, version: int | str = "draft") -> list[Finding]: ...
    def approve(self, by: str, require_all_confirmed: bool = True) -> VersionManifest: ...
    def diff(self, from_version: int | str, to_version: int | str = "draft") -> dict[str, Any]: ...
    def log_change(self, data: dict[str, Any]) -> Any: ...
    def record_result(self, data: dict[str, Any]) -> Any: ...
    def items_as_built(self, version: int | str) -> list[Any]: ...
    def logged_changes(self, version: int | str) -> dict[str, str]: ...


def _canonical(data: Any) -> str:
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(tmp, path)


def _append(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")


def _flatten(prefix: str, value: Any, out: dict[str, Any]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            _flatten(f"{prefix}.{key}" if prefix else key, child, out)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _flatten(f"{prefix}[{index}]", child, out)
    else:
        out[prefix] = value


class FileSpecStore:
    def __init__(
        self, record_dir: Path, role: Role, clock: Callable[[], datetime] | None = None, collection: str = "spec"
    ) -> None:
        if collection not in COLLECTIONS:
            raise ValueError(f"collection must be one of {', '.join(COLLECTIONS)}")
        self.record = Path(record_dir)
        self.role = Role(role)
        self.collection = collection
        self._clock = clock or (lambda: datetime.now(UTC))
        self._parse = parse_item if collection == "spec" else parse_profile_item
        self._editors = EDITORS[collection]
        self.spec_dir = self.record / collection
        self.draft_dir = self.spec_dir / "draft"
        self.versions_dir = self.spec_dir / "versions"
        self.events_path = self.spec_dir / "events.jsonl"
        self.changes_path = self.record / "change-log.jsonl"
        self.results_path = self.record / "results.jsonl"

    # --- versions ----------------------------------------------------------------------------

    def latest_version(self) -> int:
        if not self.versions_dir.exists():
            return 0
        numbers = [int(p.name) for p in self.versions_dir.iterdir() if p.name.isdigit()]
        return max(numbers, default=0)

    def draft_version(self) -> int:
        return self.latest_version() + 1

    def _items_dir(self, version: int | str) -> Path:
        if str(version) == "draft":
            return self.draft_dir
        number = int(version)
        folder = self.versions_dir / str(number) / "items"
        if not folder.exists():
            raise KeyError(f"spec version {number} does not exist")
        return folder

    def raw_items(self, version: int | str = "draft") -> list[dict[str, Any]]:
        folder = self._items_dir(version)
        if not folder.exists():
            return []
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]

    def manifest(self, version: int) -> VersionManifest:
        path = self.versions_dir / str(int(version)) / "manifest.json"
        return VersionManifest.model_validate_json(path.read_text(encoding="utf-8"))

    def _hash_folder(self, folder: Path) -> str:
        digest = hashlib.sha256()
        for path in sorted(folder.glob("*.json")):
            digest.update(path.name.encode())
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
        return digest.hexdigest()

    def verify_version(self, version: int) -> bool:
        folder = self._items_dir(int(version))
        return self._hash_folder(folder) == self.manifest(int(version)).content_hash

    # --- reading -----------------------------------------------------------------------------

    def get_item(self, item_id: str, version: int | str = "draft") -> Any:
        path = self._items_dir(version) / f"{item_id}.json"
        if not path.exists():
            raise KeyError(f"item {item_id} is not in spec version {version}")
        return self._parse(json.loads(path.read_text(encoding="utf-8")))

    def list_items(self, kind: str | None = None, status: str | None = None,
                   version: int | str = "draft") -> list[Any]:
        items = [self._parse(raw) for raw in self.raw_items(version)]
        if kind:
            items = [i for i in items if i.kind == kind]
        if status:
            items = [i for i in items if i.status.value == status]
        return items

    def ledger_rows(self) -> list[dict[str, Any]]:
        path = self.record / "sources" / "ledger.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def _profile_index(self) -> dict[str, set[str]] | None:
        """Process ids and item ids of the client profile, from its latest frozen version (Gate 1) or its
        draft when none is frozen. None when the record has no profile, as in the fence spec fixture."""
        profile = FileSpecStore(self.record, Role.observer, collection="profile")
        version = profile.latest_version() or "draft"
        try:
            raw = profile.raw_items(version)
        except KeyError:
            return None
        if not raw:
            return None
        return {
            "process_ids": {r["attributes"]["process_id"] for r in raw
                            if r.get("kind") == "process" and isinstance(r.get("attributes"), dict)},
            "item_ids": {r["id"] for r in raw if isinstance(r.get("id"), str)},
        }

    def _validate_raw(self, raw: list[dict[str, Any]]) -> list[Finding]:
        if self.collection == "profile":
            return validate_profile(raw, self.ledger_rows())
        return validate_spec(raw, profile=self._profile_index())

    def validate(self, version: int | str = "draft") -> list[Finding]:
        return self._validate_raw(self.raw_items(version))

    def diff(self, from_version: int | str, to_version: int | str = "draft") -> dict[str, Any]:
        def load(version: int | str) -> dict[str, dict[str, Any]]:
            out: dict[str, dict[str, Any]] = {}
            for raw in self.raw_items(version):
                flat: dict[str, Any] = {}
                _flatten("", raw, flat)
                out[raw["id"]] = flat
            return out

        before, after = load(from_version), load(to_version)
        changed: dict[str, list[dict[str, Any]]] = {}
        for item_id in sorted(set(before) & set(after)):
            fields = sorted(set(before[item_id]) | set(after[item_id]))
            rows = [
                {"field": f, "from": before[item_id].get(f), "to": after[item_id].get(f)}
                for f in fields if before[item_id].get(f) != after[item_id].get(f)
            ]
            if rows:
                changed[item_id] = rows
        return {
            "from": str(from_version), "to": str(to_version),
            "added": sorted(set(after) - set(before)),
            "removed": sorted(set(before) - set(after)),
            "changed": changed,
        }

    # --- writing the draft -------------------------------------------------------------------

    def _now(self) -> datetime:
        return self._clock()

    def _event(self, action: str, item_id: str | None, **detail: Any) -> None:
        _append(self.events_path, {
            "at": self._now().isoformat(), "role": self.role.value, "action": action,
            "item_id": item_id, **detail,
        })

    def _write_draft(self, item: Any) -> None:
        _atomic_write(self.draft_dir / f"{item.id}.json", _canonical(item.model_dump(mode="json")))

    def propose_item(self, data: dict[str, Any]) -> Any:
        kind = data.get("kind")
        if self.role not in self._editors:
            writers = "Intake or a person" if self.collection == "profile" else "Assess & Define or a person"
            raise LifecycleError("propose", (
                f"{self.role.value} may not propose a {kind} item in the {self.collection}; {writers} does"
            ))
        item = self._parse({**data, "status": "proposed", "confirmation": None, "version": self.draft_version()})
        if (self.draft_dir / f"{item.id}.json").exists():
            raise LifecycleError("propose", f"item {item.id} already exists; edit it with update_item")
        self._write_draft(item)
        self._event("propose", item.id, kind=item.kind)
        return item

    def update_item(self, data: dict[str, Any]) -> Any:
        if self.role not in self._editors:
            writers = "Intake or a person" if self.collection == "profile" else "Assess & Define or a person"
            raise LifecycleError("edit", (
                f"{self.role.value} may not edit {self.collection} items; {writers} edits an item, "
                "which returns it to proposed"
            ))
        item_id = data.get("id")
        current = self.get_item(item_id)
        if data.get("kind") != current.kind:
            raise LifecycleError("edit", f"item {item_id} is a {current.kind}; its kind cannot change")
        item = self._parse({**data, "status": "proposed", "confirmation": None, "version": self.draft_version()})
        self._write_draft(item)
        self._event("edit", item.id, previous_status=current.status.value)
        return item

    def confirm(self, item_ids: Iterable[str], as_owner: str, by: str, via: str = "cli") -> list[Any]:
        if self.role != Role.person:
            raise LifecycleError("confirm", (
                "only a person confirms an item, through `epl spec confirm` or an imported review; "
                f"{self.role.value} may not"
            ))
        owner = Owner(as_owner)
        items = [self.get_item(i) for i in item_ids]
        for item in items:
            if item.owner != owner:
                raise LifecycleError("confirm", (
                    f"{item.id} is owned by {item.owner.value}; the {item.owner.value} must confirm it, "
                    f"not the {owner.value}"
                ))
            if item.status != Status.proposed:
                raise LifecycleError("confirm", f"{item.id} is {item.status.value}; only a proposed item is confirmed")
            if item.kind == "decision":
                raise LifecycleError("confirm", (
                    f"{item.id} is a decision; a person answers or defers it with `epl decision answer` or "
                    "`epl decision defer`"
                ))
        blockers = self._open_blockers()
        for item in items:
            if blockers.get(item.id):
                raise LifecycleError("confirm", (
                    f"{item.id} is blocked by open decision(s) {', '.join(blockers[item.id])}; "
                    "answer or defer them first"
                ))
        confirmed = []
        for item in items:
            updated = item.model_copy(update={
                "status": Status.confirmed,
                "confirmation": Confirmation(by=by, as_owner=owner, at=self._now(), via=via),
            })
            self._write_draft(updated)
            self._event("confirm", item.id, by=by, as_owner=owner.value, via=via)
            confirmed.append(updated)
        return confirmed

    # --- decisions (Phase 9, D34) -------------------------------------------------------------

    def _open_blockers(self) -> dict[str, list[str]]:
        if self.collection != "spec":
            return {}
        blockers: dict[str, list[str]] = {}
        for raw in self.raw_items("draft"):
            attributes = raw.get("attributes") or {}
            if raw.get("kind") == "decision" and attributes.get("state", "open") == "open":
                for target in attributes.get("blocks", []):
                    blockers.setdefault(target, []).append(raw["id"])
        return blockers

    def _settle_decision(self, decision_id: str, by: str, **attributes: Any) -> Any:
        if self.role != Role.person:
            raise LifecycleError("decide", (
                "only a person answers or defers a decision, through `epl decision answer` or `epl decision defer`; "
                f"{self.role.value} may not"
            ))
        item = self.get_item(decision_id)
        if item.kind != "decision":
            raise LifecycleError("decide", f"{decision_id} is a {item.kind}, not a decision")
        if item.attributes.state != "open":
            raise LifecycleError("decide", f"{decision_id} is already {item.attributes.state}")
        data = item.model_dump(mode="json")
        data["attributes"].update(attributes)
        data.update(status="confirmed", confirmation={
            "by": by, "as_owner": item.owner.value, "at": self._now().isoformat(), "via": "cli"})
        settled = self._parse(data)
        self._write_draft(settled)
        self._event("decide", decision_id, by=by, state=attributes["state"])
        return settled

    def answer_decision(self, decision_id: str, answer: str, by: str) -> Any:
        return self._settle_decision(decision_id, by, state="answered", answer=answer)

    def defer_decision(self, decision_id: str, reason: str, by: str) -> Any:
        return self._settle_decision(decision_id, by, state="deferred", defer_reason=reason)

    # --- approval ----------------------------------------------------------------------------

    def approve(self, by: str, require_all_confirmed: bool = True) -> VersionManifest:
        """Freeze the draft as the next numbered version.

        Spec approval needs every item confirmed. Gate 1 freezes the client profile as it stands
        (require_all_confirmed=False): the gate checks its own conditions first, and the client
        confirms findings in the Assess & Define workshops that follow.
        """
        if self.role != Role.person:
            raise LifecycleError("approve", (
                f"only a person approves a spec version, through `epl spec approve`; {self.role.value} may not"
            ))
        raw = self.raw_items("draft")
        if not raw:
            raise LifecycleError("approve", "the draft is empty")
        proposed = sorted(r["id"] for r in raw if r.get("status") == Status.proposed.value)
        if proposed and require_all_confirmed:
            raise LifecycleError("approve", (
                f"every item must be confirmed before approval; still proposed: {', '.join(proposed)}"
            ))
        tbd = sorted(r["id"] for r in raw if r.get("tbd"))
        if tbd:
            raise LifecycleError("approve", f"TBD values remain on {', '.join(tbd)}; Gate 2 needs every value")
        findings = [f for f in self._validate_raw(raw) if f.severity == "error"]
        if findings:
            raise LifecycleError("approve", (
                f"validate_spec reports {len(findings)} error(s); fix them first "
                f"(first: {findings[0].item_id} {findings[0].field}: {findings[0].message})"
            ))
        number = self.draft_version()
        folder = self.versions_dir / str(number) / "items"
        folder.mkdir(parents=True, exist_ok=False)
        for record in raw:
            path = folder / f"{record['id']}.json"
            path.write_text(_canonical(record), encoding="utf-8")
            path.chmod(0o444)
        manifest = VersionManifest(
            version=number, approved_by=by, approved_at=self._now(), content_hash=self._hash_folder(folder),
            item_count=len(raw), item_ids=sorted(r["id"] for r in raw),
        )
        manifest_path = folder.parent / "manifest.json"
        manifest_path.write_text(_canonical(manifest.model_dump(mode="json")), encoding="utf-8")
        manifest_path.chmod(0o444)
        self._event("approve", None, version=number, by=by, content_hash=manifest.content_hash)
        return manifest

    # --- build and validation ----------------------------------------------------------------

    def _approved_copy(self, item: Any) -> tuple[int, Any]:
        latest = self.latest_version()
        if latest == 0:
            raise KeyError("no spec version has been approved")
        approved = self.get_item(item.id, latest)
        return latest, approved

    def items_as_built(self, version: int | str) -> list[Any]:
        """The items of an approved version, with the build status the draft holds laid over them.

        An approved version is frozen, so `built` and `validated` are written to the draft only. The status counts
        only for the latest version, and only while the draft item still has the approved content.
        """
        items = self.list_items(version=version)
        if version != self.latest_version():
            return items
        result = []
        for item in items:
            try:
                draft = self.get_item(item.id)
            except KeyError:
                draft = None
            if draft is not None and draft.status in (Status.built, Status.validated) \
                    and content_of(draft) == content_of(item):
                item = item.model_copy(update={"status": draft.status})
            result.append(item)
        return result

    def logged_changes(self, version: int | str) -> dict[str, str]:
        """Item id to the change set logged for it at `version`, leaving out a change set that was voided."""
        if not self.changes_path.exists():
            return {}
        entries = [parse_change_entry(json.loads(line)) for line in self.changes_path.read_text().splitlines() if line]
        entries = [e for e in entries if e.spec_version == version]
        voided = {e.parameters.get("voids") for e in entries}
        return {e.spec_item_id: e.change_set_id for e in entries
                if e.change_set_id not in voided and not e.parameters.get("voids")}

    def _changes_for(self, item_id: str, version: int) -> list[Any]:
        if not self.changes_path.exists():
            return []
        entries = [parse_change_entry(json.loads(line)) for line in self.changes_path.read_text().splitlines() if line]
        return [e for e in entries if e.spec_item_id == item_id and e.spec_version == version]

    def _results_for(self, item_id: str, version: int) -> list[Any]:
        if not self.results_path.exists():
            return []
        results = [parse_test_result(json.loads(line)) for line in self.results_path.read_text().splitlines() if line]
        return [r for r in results if r.spec_item_id == item_id and r.spec_version == version]

    def set_status(self, item_id: str, status: str) -> Any:
        target = Status(status)
        item = self.get_item(item_id)
        if target == Status.proposed:
            raise LifecycleError("edit", "an item returns to proposed only when it is edited (update_item)")
        if target == Status.confirmed:
            raise LifecycleError("confirm", "only a person confirms an item, through `epl spec confirm`")
        if self.collection == "profile":
            rule = "build" if target == Status.built else "validate"
            raise LifecycleError(rule, "client profile items are confirmed by their owner, never built or validated")
        if target == Status.built:
            self._check_build(item)
        else:
            self._check_validated(item)
        updated = item.model_copy(update={"status": target})
        self._write_draft(updated)
        self._event("set_status", item.id, from_status=item.status.value, to_status=target.value)
        return updated

    def _check_build(self, item: Any) -> None:
        if self.role != Role.configuration:
            raise LifecycleError("build", f"only Configuration marks an item built; {self.role.value} may not")
        if item.status != Status.confirmed:
            raise LifecycleError("build", f"{item.id} is {item.status.value}; only a confirmed item is built")
        try:
            version, approved = self._approved_copy(item)
        except KeyError as exc:
            raise LifecycleError("build", f"{item.id} is not in an approved spec version") from exc
        if content_of(approved) != content_of(item):
            raise LifecycleError("build", f"{item.id} changed after version {version} was approved")
        if not self._changes_for(item.id, version):
            raise LifecycleError("build", (
                f"no change log entry for {item.id} at spec version {version}; log the change first"
            ))

    def _check_validated(self, item: Any) -> None:
        if self.role != Role.validation:
            raise LifecycleError("validate", f"only Validation marks an item validated; {self.role.value} may not")
        if item.status != Status.built:
            raise LifecycleError("validate", f"{item.id} is {item.status.value}; only a built item is validated")
        version, _ = self._approved_copy(item)
        results = self._results_for(item.id, version)
        if not results:
            raise LifecycleError("validate", f"no test result for {item.id} at spec version {version}")
        failed = [r for r in results if not r.passed]
        if failed:
            raise LifecycleError("validate", f"{len(failed)} check(s) for {item.id} failed at spec version {version}")
        if any(not r.evidence for r in results):
            raise LifecycleError("validate", f"every check for {item.id} needs evidence")

    def _check_logged_item(self, rule: str, item_id: str, version: int) -> None:
        latest = self.latest_version()
        if version != latest:
            raise LifecycleError(rule, (
                f"spec_version {version} is not the latest approved version ({latest or 'none'})"
            ))
        try:
            self.get_item(item_id, latest)
        except KeyError as exc:
            raise LifecycleError(rule, f"{item_id} is not in spec version {latest}") from exc

    def log_change(self, data: dict[str, Any]) -> Any:
        if self.collection != "spec":
            raise LifecycleError("log_change", "the change log belongs to the spec, not the client profile")
        if self.role != Role.configuration:
            raise LifecycleError("log_change", f"only Configuration writes the change log; {self.role.value} may not")
        entry = parse_change_entry(data)
        self._check_logged_item("log_change", entry.spec_item_id, entry.spec_version)
        _append(self.changes_path, entry.model_dump(mode="json"))
        self._event("log_change", entry.spec_item_id, change_set_id=entry.change_set_id)
        return entry

    def record_result(self, data: dict[str, Any]) -> Any:
        if self.collection != "spec":
            raise LifecycleError("record_result", "test results belong to the spec, not the client profile")
        if self.role != Role.validation:
            raise LifecycleError("record_result", f"only Validation records test results; {self.role.value} may not")
        result = parse_test_result(data)
        self._check_logged_item("record_result", result.spec_item_id, result.spec_version)
        _append(self.results_path, result.model_dump(mode="json"))
        self._event("record_result", result.spec_item_id, check=result.check, passed=result.passed)
        return result
