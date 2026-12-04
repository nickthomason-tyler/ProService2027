"""PreToolUse checks for the `epl-config` write tools (Phase 3, docs/ARCHITECTURE.md "Hooks", D38).

Three checks run on every `epl-config` tool, in this order, and each denial is one line with a reason:

1. Role. Only a configuration session, and (for a subagent) only the configuration agent, may call a write tool.
   Validation, Intake, Assess & Define and every consultant tool are denied (D6).
2. Target. The call names the environment the client record is bound to, that environment's kind is `sandbox`,
   `test` or `implementation`, and no server has recorded a fingerprint mismatch for it since its last clean check.
3. Spec item. The item is in an approved spec version, the version is the one pinned for the run (`EPL_SPEC_VERSION`,
   else the latest approved version), and the approved version still matches its content hash.

What the hook cannot see, the `epl-config` server checks itself (D20): the registry entry, a live fingerprint
comparison and schema validity. The hook runs on the system python3 with the standard library only, so it reads the
client record the server wrote (`client.json`, `audit/epl-read.jsonl`, `audit/epl-config.jsonl`) and the frozen
spec files, and it does not load the registry or the models.

Standard library only, Python 3.9.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from epl_delivery.guard import audit

CONFIG_PREFIX = "mcp__plugin_epl-delivery_epl-config__"
WRITE_ROLE = "configuration"
TARGET_KINDS = ("sandbox", "test", "implementation")
APPROVED_STATUSES = ("confirmed", "built", "validated")
SERVER_LOGS = ("epl-read.jsonl", "epl-config.jsonl")
ITEM_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
ENV_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,62}")
LOG_TAIL = 200


def is_config_tool(tool_name: Any) -> bool:
    return isinstance(tool_name, str) and tool_name.startswith(CONFIG_PREFIX)


def check(tool_input: Mapping[str, Any], payload: Mapping[str, Any], environ: Mapping[str, str]) -> str | None:
    """Return why this `epl-config` call is denied, or None."""
    return check_role(payload, environ) or check_target(tool_input, environ) or check_spec(tool_input, environ)


def check_role(payload: Mapping[str, Any], environ: Mapping[str, str]) -> str | None:
    agent = payload.get("agent_type")
    if agent is not None:
        if not isinstance(agent, str) or not agent:
            return "the calling agent's type is unreadable, so its role cannot be checked"
        name = agent.rsplit(":", 1)[-1]
        if name != WRITE_ROLE:
            return f"the {name} agent may not call a write tool; only the configuration agent writes"
    session = environ.get("EPL_ROLE") or "observer"
    if session != WRITE_ROLE:
        return f"this session runs as {session}, and only a configuration session may call a write tool"
    return None


def record_dir(environ: Mapping[str, str]) -> Path | None:
    value = environ.get("EPL_CLIENT_RECORD")
    return Path(value) if value else None


def check_target(tool_input: Mapping[str, Any], environ: Mapping[str, str]) -> str | None:
    env_id = tool_input.get("environment_id")
    if not isinstance(env_id, str) or not ENV_ID.fullmatch(env_id):
        return "epl-config tools take an environment_id of lowercase letters, digits and hyphens"
    record = record_dir(environ)
    if record is None:
        return "no client record is bound, so the target environment cannot be checked"
    client = _load(record / "client.json")
    if not isinstance(client, dict):
        return "the client record has no readable client.json, so the target environment cannot be checked"
    if client.get("environment_id") != env_id:
        return (f"environment {env_id} is not the environment this client record is bound to, so it is not a "
                "registered target for this run")
    kind = client.get("environment_kind")
    if kind not in TARGET_KINDS:
        shown = kind if isinstance(kind, str) and ENV_ID.fullmatch(kind) else "unreadable"
        return f"the environment's kind is {shown}; writes go only to {', '.join(TARGET_KINDS)} environments"
    if _fingerprint_refused(record, env_id):
        return (f"the last connection check for environment {env_id} found its fingerprint does not match the "
                "registry; a person must look at it (epl env check) before anything is written")
    return None


def _fingerprint_refused(record: Path, env_id: str) -> bool:
    """True when the newest server log line for this environment is a fingerprint refusal.

    Each server log is read for its newest line about the environment. Across logs the later `time` wins, and a
    refusal wins a tie or a missing time, so an unclear order never lets a write through.
    """
    newest: list[tuple[str, int]] = []
    for name in SERVER_LOGS:
        found: dict[str, Any] | None = None
        try:
            lines = audit._tail_lines(record / "audit" / name, LOG_TAIL)
        except OSError:
            continue
        for raw in lines:
            try:
                entry = json.loads(raw)
            except ValueError:
                continue
            if isinstance(entry, dict) and entry.get("environment_id") == env_id:
                found = entry
        if found is not None:
            refused = found.get("outcome") == "refused" and found.get("tag") == "fingerprint"
            when = found.get("time")
            newest.append((when if isinstance(when, str) else "", 1 if refused else 0))
    return bool(newest) and max(newest)[1] == 1


def check_spec(tool_input: Mapping[str, Any], environ: Mapping[str, str]) -> str | None:
    item_id = tool_input.get("spec_item_id")
    if not isinstance(item_id, str) or not ITEM_ID.fullmatch(item_id):
        return "epl-config tools take a spec_item_id of lowercase letters, digits and hyphens"
    version = tool_input.get("spec_version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        return "epl-config tools take a spec_version that is a whole number from 1"
    record = record_dir(environ)
    if record is None:
        return "no client record is bound, so the spec version cannot be checked"
    versions = record / "spec" / "versions"
    folder = versions / str(version)
    manifest = _load(folder / "manifest.json")
    if not isinstance(manifest, dict) or not (folder / "items").is_dir():
        return f"spec version {version} is not an approved version of this client's spec"
    pin = environ.get("EPL_SPEC_VERSION")
    if pin:
        if not pin.isdigit() or int(pin) != version:
            shown = pin if pin.isdigit() else "unreadable"
            return f"spec version {version} is not the version pinned for this run ({shown})"
    else:
        latest = _latest_version(versions)
        if version != latest:
            return f"spec version {version} is stale; the latest approved version is {latest}"
    if _hash_folder(folder / "items") != manifest.get("content_hash"):
        return f"spec version {version} was changed after approval and no longer matches its content hash"
    path = folder / "items" / f"{item_id}.json"
    item = _load(path)
    if not isinstance(item, dict):
        return f"item {item_id} is not in approved spec version {version}"
    if item.get("status") not in APPROVED_STATUSES:
        return f"item {item_id} is not confirmed in approved spec version {version}"
    return None


def _latest_version(versions: Path) -> int:
    try:
        numbers = [int(p.name) for p in versions.iterdir() if p.name.isdigit() and (p / "manifest.json").is_file()]
    except OSError:
        return 0
    return max(numbers, default=0)


def _hash_folder(folder: Path) -> str:
    """The same digest `FileSpecStore._hash_folder` wrote into the manifest at approval."""
    digest = hashlib.sha256()
    for path in sorted(folder.glob("*.json")):
        digest.update(path.name.encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def session_role(payload: Mapping[str, Any], environ: Mapping[str, str] = os.environ) -> str:
    """The role a hook event runs as: the subagent's type when it has one, else the session's `EPL_ROLE`."""
    agent = payload.get("agent_type")
    if isinstance(agent, str) and agent:
        return agent.rsplit(":", 1)[-1]
    return environ.get("EPL_ROLE") or "observer"
