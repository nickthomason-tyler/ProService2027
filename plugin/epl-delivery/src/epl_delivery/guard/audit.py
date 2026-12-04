"""Tool-call audit log (R1, docs/ARCHITECTURE.md "Hooks", PostToolUse row).

One JSON line per event, appended to `$EPL_CLIENT_RECORD/audit/tool-calls.jsonl` when a client
record is bound, else to `$CLAUDE_PLUGIN_DATA/audit/unbound.jsonl`, else to
`~/.claude/plugins/data/epl-delivery/audit/unbound.jsonl`. Each line is written by one `write`
under an exclusive `flock`, because specialists run in parallel.

A line holds the tool inputs (any string longer than 500 characters replaced by its sha256 and
length) and a sha256 of the result. It never holds the result. For `epl-read` tools it also holds
`environment_id`, `row_count` and `correlation_id` from the response's top-level `audit` object,
and the SQL `login` the server logged under that correlation id.

Standard library only, Python 3.9 (the hooks run it with the system python3).
"""

from __future__ import annotations

import fcntl
import getpass
import hashlib
import json
import os
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EPL_READ_PREFIX = "mcp__plugin_epl-delivery_epl-read__"
SERVER_LOGS = {EPL_READ_PREFIX: "epl-read.jsonl", "mcp__plugin_epl-delivery_legacy-read__": "legacy-read.jsonl"}
EPL_READ_FIELDS = ("environment_id", "row_count", "correlation_id")
CONFIG_PREFIX = "mcp__plugin_epl-delivery_epl-config__"
SERVER_LOG = "epl-read.jsonl"
MAX_INPUT_STRING = 500
SERVER_LOG_TAIL = 200
_MAX_AUDIT_STRING = 200
_MAX_TAIL_BYTES = 8 * 1024 * 1024
_MAX_DEPTH = 6


def audit_path(environ: Mapping[str, str] | None = None) -> Path:
    """Where this process appends its audit lines."""
    env = os.environ if environ is None else environ
    record = env.get("EPL_CLIENT_RECORD")
    if record:
        return Path(record) / "audit" / "tool-calls.jsonl"
    data = env.get("CLAUDE_PLUGIN_DATA")
    if data:
        return Path(data) / "audit" / "unbound.jsonl"
    home = env.get("HOME") or str(Path.home())
    return Path(home) / ".claude" / "plugins" / "data" / "epl-delivery" / "audit" / "unbound.jsonl"


def record(
    event: str,
    payload: Mapping[str, Any],
    environ: Mapping[str, str] | None = None,
    reason: str | None = None,
) -> Path:
    """Build the audit line for one hook event, append it, and return the log path."""
    env = os.environ if environ is None else environ
    path = audit_path(env)
    append_line(build_line(event, payload, env, reason), path)
    return path


def record_line(
    event: str,
    payload: Mapping[str, Any],
    environ: Mapping[str, str] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    """Like `record`, but returns the line it appended, so a hook can act on what the line says."""
    env = os.environ if environ is None else environ
    line = build_line(event, payload, env, reason)
    append_line(line, audit_path(env))
    return line


def build_line(
    event: str,
    payload: Mapping[str, Any],
    environ: Mapping[str, str] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    env = os.environ if environ is None else environ
    tool = payload.get("tool_name")
    line: dict[str, Any] = {
        "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "event": event,
        "session_id": _scalar(payload.get("session_id")),
        "tool_use_id": _scalar(payload.get("tool_use_id")),
        "agent_id": _scalar(payload.get("agent_id")),
        "agent_type": _scalar(payload.get("agent_type")),
        "tool": _scalar(tool),
        "inputs": redact_inputs(payload.get("tool_input")),
        "result_sha256": result_sha256(event, payload),
        "os_user": _os_user(),
    }
    duration = payload.get("duration_ms")
    if isinstance(duration, (int, float)) and not isinstance(duration, bool):
        line["duration_ms"] = duration
    if reason is not None:
        line["reason"] = reason
    prefix = next((p for p in SERVER_LOGS if isinstance(tool, str) and tool.startswith(p)), None)
    if prefix is not None:
        source = payload.get("error") if event == "post_failure" else payload.get("tool_response")
        fields = epl_read_fields(source)
        line.update(fields)
        line["login"] = lookup_login(env.get("EPL_CLIENT_RECORD"), fields.get("correlation_id"), SERVER_LOGS[prefix])
    if event == "post" and isinstance(tool, str) and tool.startswith(CONFIG_PREFIX):
        line.update(config_fields(payload.get("tool_response")))
    return line


def append_line(line: Mapping[str, Any], path: Path) -> None:
    """Append one JSON line under an exclusive lock: open, lock, write, flush, unlock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # ASCII only, so no character in the line can read as a line break to any reader.
    data = (json.dumps(line, ensure_ascii=True, separators=(",", ":"), default=str) + "\n").encode("ascii")
    fd = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            view = memoryview(data)
            while view:  # unbuffered os.write: nothing is left to flush when the loop ends
                written = os.write(fd, view)
                view = view[written:]
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def redact_inputs(value: Any) -> Any:
    """Copy tool inputs, replacing every string longer than 500 characters by its digest."""
    if isinstance(value, str):
        if len(value) > MAX_INPUT_STRING:
            return {"sha256": hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest(), "length": len(value)}
        return value
    if isinstance(value, Mapping):
        return {str(k): redact_inputs(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_inputs(v) for v in value]
    return value


def canonical_sha256(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def result_sha256(event: str, payload: Mapping[str, Any]) -> str | None:
    """sha256 of the result: the canonical JSON of `tool_response`, or the `error` text."""
    if event == "post_failure":
        if "error" not in payload:
            return None
        error = payload["error"]
        if isinstance(error, str):
            return hashlib.sha256(error.encode("utf-8", "surrogatepass")).hexdigest()
        return canonical_sha256(error)
    if event == "post" and "tool_response" in payload:
        return canonical_sha256(payload["tool_response"])
    return None


def epl_read_fields(response: Any) -> dict[str, Any]:
    """`environment_id`, `row_count` and `correlation_id` from the response's `audit` object.

    MCP tool responses reach hooks in shapes the docs do not pin down, so this accepts a dict with
    `audit`, a dict with `structuredContent.audit`, content blocks whose `text` is JSON with
    `audit`, and a JSON string of any of these. Only short scalar values are copied.
    """
    found = _find_audit(response, 0)
    fields: dict[str, Any] = {}
    for key in EPL_READ_FIELDS:
        value = found.get(key) if found else None
        fields[key] = value if _is_audit_scalar(value) else None
    return fields


def config_fields(response: Any) -> dict[str, Any]:
    """The change set, whether it committed, and rows expected against rows changed, from an `epl-config` response.

    Only these short scalars are copied, never a snapshot or a row value. `row_mismatch` is true when the counts
    differ and also when either is missing, because a write that does not say what it changed cannot be trusted.
    """
    found = _find_with_key(response, "change_set_id", 0) or {}
    change_set = found.get("change_set_id")
    committed = found.get("committed")
    expected, changed = found.get("rows_expected"), found.get("rows_changed")
    counts = [n for n in (expected, changed) if isinstance(n, int) and not isinstance(n, bool)]
    return {
        "change_set_id": change_set if isinstance(change_set, str) and len(change_set) <= _MAX_AUDIT_STRING else None,
        "committed": committed if isinstance(committed, bool) else None,
        "rows_expected": expected if len(counts) == 2 else None,
        "rows_changed": changed if len(counts) == 2 else None,
        "row_mismatch": len(counts) != 2 or expected != changed,
    }


def _find_with_key(value: Any, key: str, depth: int) -> dict[str, Any] | None:
    """The mapping that holds `key`, found through the same response shapes `_find_audit` accepts."""
    if depth > _MAX_DEPTH:
        return None
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError):
            return None
        return _find_with_key(parsed, key, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, Mapping):
        if key in value:
            return dict(value)
        for name in ("structuredContent", "structured_content", "content"):
            if name in value:
                found = _find_with_key(value[name], key, depth + 1)
                if found is not None:
                    return found
        return None
    if isinstance(value, list):
        for block in value:
            if isinstance(block, Mapping) and isinstance(block.get("text"), str):
                found = _find_with_key(block["text"], key, depth + 1)
                if found is not None:
                    return found
    return None


def lookup_login(record_dir: str | None, correlation_id: Any, log_name: str = SERVER_LOG) -> str | None:
    """The `login` a database server (epl-read or legacy-read) logged for this correlation id, from its last
    200 lines."""
    if not record_dir or not isinstance(correlation_id, str) or not correlation_id:
        return None
    path = Path(record_dir) / "audit" / log_name
    try:
        lines = _tail_lines(path, SERVER_LOG_TAIL)
    except OSError:
        return None
    for raw in reversed(lines):
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("correlation_id") == correlation_id:
            login = entry.get("login")
            return login if isinstance(login, str) and len(login) <= _MAX_AUDIT_STRING else None
    return None


def _find_audit(value: Any, depth: int) -> dict[str, Any] | None:
    if depth > _MAX_DEPTH:
        return None
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError):
            return None
        return _find_audit(parsed, depth + 1) if not isinstance(parsed, str) else None
    if isinstance(value, Mapping):
        audit = value.get("audit")
        if isinstance(audit, Mapping):
            return dict(audit)
        for key in ("structuredContent", "structured_content", "content"):
            if key in value:
                found = _find_audit(value[key], depth + 1)
                if found is not None:
                    return found
        return None
    if isinstance(value, list):
        for block in value:
            if isinstance(block, Mapping) and isinstance(block.get("text"), str):
                found = _find_audit(block["text"], depth + 1)
                if found is not None:
                    return found
    return None


def _tail_lines(path: Path, count: int) -> list[str]:
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        pos = fh.tell()
        data = b""
        while pos > 0 and data.count(b"\n") <= count and len(data) < _MAX_TAIL_BYTES:
            step = min(65536, pos)
            pos -= step
            fh.seek(pos)
            data = fh.read(step) + data
    lines = data.splitlines()
    if pos > 0 and lines:
        lines = lines[1:]  # the first line read may be partial
    return [line.decode("utf-8", "replace") for line in lines[-count:]]


def _is_audit_scalar(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, str) and len(value) <= _MAX_AUDIT_STRING


def _scalar(value: Any) -> Any:
    return value if value is None or isinstance(value, (str, int, float, bool)) else str(value)


def _os_user() -> str:
    try:
        return getpass.getuser()
    except Exception:  # no USER/LOGNAME and no passwd entry
        return "unknown"
