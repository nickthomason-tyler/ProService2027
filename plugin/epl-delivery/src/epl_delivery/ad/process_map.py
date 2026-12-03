"""Process maps: the As-Is and To-Be of one in-scope process (Phase 9, `process-mapping`).

A map is documentation for the workshops, not configuration, so it is a file under
`<client out>/ad/process-maps/<process_id>.json` rather than a spec item. Every As-Is step traces to profile
items and carries an evidence state; every To-Be step is a proposal with its reason. `check` compares a map
with the profile, the spec and the decision log; the A&D documents read the maps.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ..spec.models import EvidenceState, ItemId


class ProcessMapError(Exception):
    pass


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AsIsStep(Strict):
    order: int = Field(ge=1)
    actor: str = Field(min_length=1, max_length=100)
    action: str = Field(min_length=1, max_length=500)
    system: str | None = Field(default=None, max_length=100)  # the tool or paper form used today
    evidence: EvidenceState
    derived_from: list[ItemId] = Field(min_length=1)  # profile items this step comes from


class ToBeStep(Strict):
    order: int = Field(ge=1)
    actor: str = Field(min_length=1, max_length=100)
    action: str = Field(min_length=1, max_length=500)
    rationale: str = Field(min_length=1, max_length=1000)  # why A&D proposes it
    derived_from: list[ItemId] = Field(default_factory=list)  # profile items behind it
    spec_items: list[ItemId] = Field(default_factory=list)  # the spec items that would implement it


class ProcessMap(Strict):
    process_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    as_is: list[AsIsStep] = Field(default_factory=list)
    to_be: list[ToBeStep] = Field(default_factory=list)
    pain_points: list[str] = Field(default_factory=list)
    open_points: list[ItemId] = Field(default_factory=list)  # decision ids the map leans on

    @model_validator(mode="after")
    def _orders_are_unique(self) -> ProcessMap:
        for label, steps in (("as_is", self.as_is), ("to_be", self.to_be)):
            orders = [s.order for s in steps]
            if len(orders) != len(set(orders)):
                raise ValueError(f"{label} step order values must be unique")
        return self


def folder(out_root: Path) -> Path:
    return Path(out_root) / "ad" / "process-maps"


def save(pmap: ProcessMap, out_root: Path) -> Path:
    target = folder(out_root) / f"{pmap.process_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{pmap.process_id}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(pmap.model_dump(mode="json", exclude_none=True), indent=1) + "\n")
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return target


def load(maps_folder: Path | str, process_id: str) -> ProcessMap:
    path = Path(maps_folder) / f"{process_id}.json"
    return _read(path)


def _read(path: Path) -> ProcessMap:
    try:
        pmap = ProcessMap.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (ValidationError, json.JSONDecodeError) as exc:
        raise ProcessMapError(f"{path.name}: {exc}") from exc
    if pmap.process_id != path.stem:
        raise ProcessMapError(f"{path.name}: the file name must be the process_id, not {pmap.process_id}")
    return pmap


def load_all(path_or_out_root: Path | str) -> dict[str, ProcessMap]:
    """Every map in a maps folder, or under a client's out root. A map that does not parse stops the load."""
    root = Path(path_or_out_root)
    maps_folder = root if root.name == "process-maps" else folder(root)
    if not maps_folder.exists():
        maps_folder = root  # a folder of maps given directly
    out: dict[str, ProcessMap] = {}
    for path in sorted(maps_folder.glob("*.json")):
        pmap = _read(path)
        out[pmap.process_id] = pmap
    return out


def check(
    pmap: ProcessMap, *, profile_ids: set[str], spec_ids: set[str], decision_ids: set[str], process_ids: set[str],
    profile_states: dict[str, str],
) -> list[str]:
    """Problems a map has against the profile, spec and decisions. Empty means the map holds together."""
    problems: list[str] = []
    if pmap.process_id not in process_ids:
        problems.append(f"{pmap.process_id}: no process with this process_id in the profile")
    for step in pmap.as_is:
        for ref in step.derived_from:
            if ref not in profile_ids:
                problems.append(f"As-Is step order {step.order}: {ref} is not a profile item")
        if step.evidence == "Confirmed":
            weak = [r for r in step.derived_from if r in profile_states and profile_states[r] != "Confirmed"]
            if weak and len(weak) == len(step.derived_from):
                problems.append(f"As-Is step order {step.order} is marked Confirmed, but every item it cites "
                                f"({', '.join(weak)}) is not")
    for step in pmap.to_be:
        for ref in step.derived_from:
            if ref not in profile_ids:
                problems.append(f"To-Be step order {step.order}: {ref} is not a profile item")
        for ref in step.spec_items:
            if ref not in spec_ids:
                problems.append(f"To-Be step order {step.order}: {ref} is not a spec item")
    for ref in pmap.open_points:
        if ref not in decision_ids:
            problems.append(f"open point {ref} is not a decision in the spec")
    return problems


def summarize(maps: dict[str, ProcessMap]) -> dict[str, Any]:
    return {pid: {"as_is": len(m.as_is), "to_be": len(m.to_be)} for pid, m in sorted(maps.items())}
