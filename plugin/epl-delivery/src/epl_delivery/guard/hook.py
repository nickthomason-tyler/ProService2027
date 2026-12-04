"""Hook entry point for the plugin's guards (R1, docs/ARCHITECTURE.md "Hooks").

`scripts/hooks/guard.py` calls `main(argv)` with the hook JSON on stdin and one event argument:

- `pre` (PreToolUse): the Bash database-client deny, the `.env` deny, and the `epl-read` and
  `legacy-read` input pre-checks. A denial prints one line starting `[epl-delivery guard]` on stderr, appends a
  `pre_denied` audit line and exits 2.
  Phase 3 adds the `epl-config` write checks (role, target environment, spec item and version): `guard/write.py`.
- `post` (PostToolUse) and `post_failure` (PostToolUseFailure): append one audit line, exit 0. For an `epl-config`
  tool the line also holds the change set and rows expected against rows changed; a mismatch is flagged to the agent
  as `additionalContext` on stdout.
- `stop` and `subagent_stop` (Stop, SubagentStop): `guard/stop.py`. A configuration agent may not finish with an open
  failure inside the fix-loop cap or a committed write missing from the change log. A block appends a `stop_blocked`
  audit line and exits 2.

It fails closed: unreadable stdin, an unknown event or any internal error prints a reason on
stderr and exits 2, which blocks the call on PreToolUse. Setting `EPL_GUARD_TEST_RAISE=1` makes
the pre-check raise, so tests can prove that path; it can only make the guard stricter.

Every check here is also enforced inside the server it protects (D20).

Standard library only, Python 3.9 (the hooks run it with the system python3).
"""

from __future__ import annotations

import json
import os
import re
import sys
from typing import Any

from epl_delivery.guard import audit, bash, envfile, stop, write

PREFIX = "[epl-delivery guard]"
EVENTS = ("pre", "post", "post_failure", "stop", "subagent_stop")
EPL_READ = "mcp__plugin_epl-delivery_epl-read__"
EPL_READ_QUERY = EPL_READ + "tyl_epl_db_query_search"
EPL_READ_NAMED_QUERY = EPL_READ + "tyl_epl_db_named_query_get"
LEGACY_READ = "mcp__plugin_epl-delivery_legacy-read__"
LEGACY_SYNC = LEGACY_READ + "tyl_epl_legacy_config_sync"
LEGACY_ADAPTERS = ("cityview",)
ENV_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,62}")
QUERY_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
TEST_RAISE_ENV = "EPL_GUARD_TEST_RAISE"
_MAX_MESSAGE = 600


class _BadInput(Exception):
    """The hook input could not be read as a JSON object."""


def check_pre(tool_name: Any, tool_input: Any, payload: Any = None) -> str | None:
    """Return why a PreToolUse call is denied, or None to let it through."""
    if os.environ.get(TEST_RAISE_ENV) == "1":
        raise RuntimeError(f"{TEST_RAISE_ENV}=1 made the check raise (test seam)")
    if not isinstance(tool_name, str) or not tool_name:
        return "the hook input has no tool name"
    if not isinstance(tool_input, dict):
        return "the hook input has no tool_input object"
    if write.is_config_tool(tool_name):
        return write.check(tool_input, payload if isinstance(payload, dict) else {}, os.environ)
    if tool_name == "Bash":
        return bash.check_command(tool_input.get("command")) or envfile.check_tool(tool_name, tool_input)
    if tool_name == EPL_READ_QUERY:
        return _check_ad_hoc_sql(tool_input)
    if tool_name == EPL_READ_NAMED_QUERY:
        return _check_query_id(tool_input)
    if tool_name.startswith(LEGACY_READ):
        return _check_legacy(tool_name, tool_input)
    return envfile.check_tool(tool_name, tool_input)


def _check_legacy(tool_name: str, tool_input: dict) -> str | None:
    """legacy-read has one tool and no free-form input: an adapter name and an optional environment id."""
    if tool_name != LEGACY_SYNC:
        return "legacy-read serves only tyl_epl_legacy_config_sync"
    unknown = sorted(set(tool_input) - {"adapter", "environment_id"})
    if unknown:
        return f"legacy-read takes only adapter and environment_id, not {', '.join(unknown)}"
    adapter = tool_input.get("adapter", "cityview")
    if adapter not in LEGACY_ADAPTERS:
        return f"legacy-read has no adapter {adapter!r}; adapters: {', '.join(LEGACY_ADAPTERS)}"
    env_id = tool_input.get("environment_id")
    if env_id is not None and (not isinstance(env_id, str) or not ENV_ID.fullmatch(env_id)):
        return "legacy-read takes an environment id of lowercase letters, digits and hyphens"
    return None


def _check_ad_hoc_sql(tool_input: dict) -> str | None:
    sql = tool_input.get("sql")
    if not isinstance(sql, str):
        return "epl-read query_search takes the SQL as a string"
    # Imported here, not at the top: only this tool needs the lexer, and a lexer that fails to
    # import then blocks only epl-read queries (fail closed) instead of every tool call.
    from epl_delivery.guard import sqllex

    try:
        sqllex.check_ad_hoc(sql)
    except sqllex.SqlRefused as exc:
        return f"epl-read refuses this SQL: {exc}"
    return None


def _check_query_id(tool_input: dict) -> str | None:
    query_id = tool_input.get("query_id")
    if not isinstance(query_id, str) or not QUERY_ID.fullmatch(query_id):
        return "epl-read named queries take a query_id of lowercase letters, digits and hyphens, at most 64 characters"
    return None


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    event = args[0] if args else None
    payload: Any = None
    try:
        if event not in EVENTS:
            return _block(f"unknown hook event {event!r} (expected one of {', '.join(EVENTS)}), so the call is blocked")
        payload = _read_payload()
        if event == "pre":
            return _pre(payload)
        if event in ("stop", "subagent_stop"):
            return _stop(event, payload)
        line = audit.record_line(event, payload)
        if event == "post" and line.get("row_mismatch") is True:
            _flag_row_mismatch(line)
        return 0
    except _BadInput as exc:
        return _block(f"unreadable hook input, so the call is blocked: {exc}")
    except BaseException as exc:  # fail closed on anything, including SystemExit from a dependency
        message = f"internal error, so the call is blocked: {type(exc).__name__}: {exc}"
        if event == "pre" and isinstance(payload, dict):
            message += _audit_denial(payload, message)
        if event in ("stop", "subagent_stop") and isinstance(payload, dict):
            message += _audit_denial(payload, message, "stop_blocked")
        return _block(message)


def _read_payload() -> dict:
    raw = sys.stdin.buffer.read()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise _BadInput(f"not UTF-8 JSON ({exc})") from exc
    if not isinstance(payload, dict):
        raise _BadInput("not a JSON object")
    return payload


def _pre(payload: dict) -> int:
    tool = payload.get("tool_name")
    reason = check_pre(tool, payload.get("tool_input"), payload)
    if reason is None:
        return 0
    message = f"{tool} denied: {reason}"
    return _block(message + _audit_denial(payload, message))


def _stop(event: str, payload: dict) -> int:
    decision = stop.evaluate(event, payload, os.environ)
    if decision.kind == "allow":
        return 0
    if decision.kind == "release":
        note = _audit_denial(payload, decision.message, "stop_released")
        sys.stderr.write(f"{PREFIX} {' '.join((decision.message + note).split())[:_MAX_MESSAGE]}\n")
        sys.stderr.flush()
        return 0
    return _block(decision.message + _audit_denial(payload, decision.message, "stop_blocked"))


def _flag_row_mismatch(line: dict) -> None:
    """Tell the agent, through PostToolUse `additionalContext`, that a write's row counts do not agree."""
    expected, changed = line.get("rows_expected"), line.get("rows_changed")
    change_set = line.get("change_set_id") or "unknown"
    if expected is None or changed is None:
        detail = "did not report both rows expected and rows changed"
    else:
        detail = f"changed {changed} rows where {expected} were expected"
    text = f"{PREFIX} change set {change_set} {detail}. Do not treat it as done: check the state before going on."
    sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))
    sys.stdout.flush()


def _audit_denial(payload: dict, reason: str, event: str = "pre_denied") -> str:
    """Append the denial line (`pre_denied` by default). Returns a note for stderr if it could not be written."""
    try:
        audit.record(event, payload, reason=reason)
    except Exception as exc:
        return f" (audit line not written: {type(exc).__name__}: {exc})"
    return ""


def _block(message: str) -> int:
    line = " ".join(message.split())
    if len(line) > _MAX_MESSAGE:
        line = line[: _MAX_MESSAGE - 3] + "..."
    sys.stderr.write(f"{PREFIX} {line}\n")
    sys.stderr.flush()
    return 2
