"""Stop and SubagentStop checks (Phase 3, docs/ARCHITECTURE.md "Hooks", D38).

A configuration agent may not finish while either of these is true:

- a spec item has an open failed check inside the fix-loop cap (O6: 3 attempts, `EPL_FIX_CAP` to change it). A failure
  whose attempt number has reached the cap is an escalation for a person, and no longer blocks the agent;
- a write this session committed has no change log entry (`change-log.jsonl`) with the same `change_set_id`.

Every other role finishes freely: Validation records failures, so an open failure must not hold it back, and a
consultant tool writes nothing to the environment.

A block feeds the reason back to the agent and keeps it working. To keep a failure the agent cannot clear from
holding a session forever, the sixth consecutive block in one session is released instead, with a `stop_released`
audit line and a message that a person has to look at the record.

Standard library only, Python 3.9.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, NamedTuple

from epl_delivery.guard import audit, write

DEFAULT_CAP = 3
MAX_BLOCKS = 5
MAX_LISTED = 5
AUDIT_TAIL = 20000


class Decision(NamedTuple):
    kind: str  # allow, block or release
    message: str = ""


ALLOW = Decision("allow")


def evaluate(event: str, payload: Mapping[str, Any], environ: Mapping[str, str]) -> Decision:
    if environ.get("EPL_GUARD_TEST_RAISE") == "1":
        raise RuntimeError("EPL_GUARD_TEST_RAISE=1 made the check raise (test seam)")
    if write.session_role(payload, environ) != write.WRITE_ROLE:
        return ALLOW
    record = write.record_dir(environ)
    if record is None:
        return ALLOW
    problems = _open_failures(record, _cap(environ)) + _missing_change_log(event, record, payload)
    if not problems:
        return ALLOW
    more = f"; and {len(problems) - MAX_LISTED} more" if len(problems) > MAX_LISTED else ""
    reason = "; ".join(problems[:MAX_LISTED]) + more
    session = payload.get("session_id")
    if _blocks_so_far(record, session) >= MAX_BLOCKS:
        return Decision("release", f"stop released after {MAX_BLOCKS} blocks in this session; a person must look "
                                   f"at the record: {reason}")
    return Decision("block", f"cannot finish yet: {reason}")


def _cap(environ: Mapping[str, str]) -> int:
    value = environ.get("EPL_FIX_CAP", "")
    return int(value) if value.isdigit() and int(value) >= 1 else DEFAULT_CAP


def _open_failures(record: Path, cap: int) -> list[str]:
    path = record / "results.jsonl"
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    latest: dict[tuple[Any, Any, Any], dict[str, Any]] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
        except ValueError as exc:
            raise ValueError(f"results.jsonl line {number} is not JSON") from exc
        if not isinstance(row, dict):
            raise ValueError(f"results.jsonl line {number} is not an object")
        latest[(row.get("spec_item_id"), row.get("spec_version"), row.get("check"))] = row
    out = []
    for (item, _version, check), row in latest.items():
        attempt = row.get("attempt")
        if row.get("passed") is True or not isinstance(attempt, int) or isinstance(attempt, bool):
            continue
        if attempt < cap:
            out.append(f"{item} has an open failed {check} check (attempt {attempt} of {cap}); "
                       "fix it and record a pass")
    return sorted(out)


def _missing_change_log(event: str, record: Path, payload: Mapping[str, Any]) -> list[str]:
    session = payload.get("session_id")
    agent_id = payload.get("agent_id") if event == "subagent_stop" else None
    try:
        lines = audit._tail_lines(record / "audit" / "tool-calls.jsonl", AUDIT_TAIL)
    except OSError:
        return []
    committed: list[str] = []
    for raw in lines:
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(line, dict) or line.get("event") != "post" or not write.is_config_tool(line.get("tool")):
            continue
        if line.get("committed") is not True or line.get("session_id") != session:
            continue
        if agent_id and line.get("agent_id") != agent_id:
            continue
        change_set = line.get("change_set_id")
        if isinstance(change_set, str) and change_set:
            committed.append(change_set)
    if not committed:
        return []
    logged = _logged_change_sets(record / "change-log.jsonl")
    return [f"change set {c} was committed with no change log entry"
            for c in dict.fromkeys(committed) if c not in logged]


def _logged_change_sets(path: Path) -> set[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return set()
    found = set()
    for raw in text.splitlines():
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("change_set_id"), str):
            found.add(row["change_set_id"])
    return found


def _blocks_so_far(record: Path, session: Any) -> int:
    try:
        lines = audit._tail_lines(record / "audit" / "tool-calls.jsonl", AUDIT_TAIL)
    except OSError:
        return 0
    count = 0
    for raw in lines:
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(line, dict) or line.get("session_id") != session:
            continue
        if line.get("event") == "stop_blocked":
            count += 1
        elif line.get("event") == "stop_released":
            count = 0
    return count

