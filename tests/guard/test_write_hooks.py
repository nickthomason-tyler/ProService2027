"""Phase 3: the write-side hooks, driven the way Claude Code drives them.

Every case builds a small client record (an approved spec version, `client.json`, optional logs), then runs
`scripts/hooks/run-guard.sh` as a subprocess under a bare environment (`PATH=/usr/bin:/bin`, the system python3),
so a pass is also the evidence that the hooks hold on a fresh machine. The three `epl-config` checks, the role check
and the Stop and SubagentStop checks are tables of (scenario, expected exit code, text the one-line reason holds).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from epl_delivery.spec.store import FileSpecStore, Role

REPO = Path(__file__).resolve().parents[2]
PLUGIN = REPO / "plugin" / "epl-delivery"
RUN_GUARD = PLUGIN / "scripts" / "hooks" / "run-guard.sh"
FENCE_ITEMS = REPO / "tests" / "fixtures" / "fence" / "items.json"
PREFIX = "[epl-delivery guard]"
CONFIG = "mcp__plugin_epl-delivery_epl-config__"
CREATE = CONFIG + "tyl_epl_config_change_set_create"
VOID = CONFIG + "tyl_epl_config_change_set_void"
DENY, ALLOW = 2, 0
ITEM = "pt-fence-sample"

pytestmark = pytest.mark.skipif(not Path("/usr/bin/python3").exists(), reason="needs the system python3")


# --- scenario building ----------------------------------------------------------------------

def _bare_env(tmp_path: Path, **extra: str) -> dict[str, str]:
    (tmp_path / "home").mkdir(exist_ok=True)
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path / "home"),
        "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
        "EPL_CLIENT_RECORD": str(tmp_path / "record"),
        "EPL_ROLE": "configuration",
    }
    env.update(extra)
    return {k: v for k, v in env.items() if v != ""}


def _run(event: str, payload: dict[str, Any], env: dict[str, str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([str(RUN_GUARD), event], input=json.dumps(payload).encode(), capture_output=True,
                          env=env, timeout=60, check=False)


def _approve(record: Path, versions: int = 1) -> None:
    person = FileSpecStore(record, Role.person)
    for item in json.loads(FENCE_ITEMS.read_text()):
        person.propose_item(item)
    for owner in ("tyler", "client"):
        ids = [i.id for i in person.list_items() if i.owner.value == owner and i.status.value == "proposed"]
        if ids:
            person.confirm(ids, as_owner=owner, by="Test Person")
    for _ in range(versions):
        person.approve(by="Test Person")


def _client(record: Path, environment: str = "echo-sandbox", kind: str = "sandbox") -> None:
    record.mkdir(parents=True, exist_ok=True)
    (record / "client.json").write_text(json.dumps({
        "client_id": "test-client", "environment_id": environment, "environment_kind": kind,
        "output_root": "clients/test-client/out",
    }))


def _jsonl(path: Path, *lines: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        for line in lines:
            fh.write(json.dumps(line) + "\n")


def _write_payload(tool: str = CREATE, **overrides: Any) -> dict[str, Any]:
    tool_input = {"environment_id": "echo-sandbox", "spec_item_id": ITEM, "spec_version": 1, "rows_expected": 0}
    agent = overrides.pop("agent", {})
    tool_input.update(overrides)
    for key in [k for k, v in tool_input.items() if v is None]:
        del tool_input[key]
    return {"session_id": "sess-1", "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input,
            "tool_use_id": "toolu_w1", **agent}


@pytest.fixture
def record(tmp_path: Path) -> Path:
    path = tmp_path / "record"
    _client(path)
    _approve(path)
    return path


def _audit(tmp_path: Path) -> list[dict]:
    log = tmp_path / "record" / "audit" / "tool-calls.jsonl"
    return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []


# --- the three PreToolUse checks on epl-config, and the role check ---------------------------

def _hash_break(record: Path) -> None:
    path = record / "spec" / "versions" / "1" / "items" / f"{ITEM}.json"
    path.chmod(0o644)
    path.write_text(path.read_text() + " ")


def _second_version(record: Path) -> None:
    FileSpecStore(record, Role.person).approve(by="Test Person")


def _mismatch(record: Path) -> None:
    _jsonl(record / "audit" / "epl-read.jsonl", {"environment_id": "echo-sandbox", "outcome": "refused",
                                                 "tag": "fingerprint", "reason": "does not match"})


def _mismatch_then_ok(record: Path) -> None:
    _mismatch(record)
    _jsonl(record / "audit" / "epl-read.jsonl", {"environment_id": "echo-sandbox", "outcome": "ok"})


def _other_environment_mismatch(record: Path) -> None:
    _jsonl(record / "audit" / "epl-read.jsonl", {"environment_id": "other-env", "outcome": "refused",
                                                 "tag": "fingerprint"})


def _kind(kind: str) -> Callable[[Path], None]:
    return lambda record: _client(record, kind=kind)


def _no_client(record: Path) -> None:
    (record / "client.json").unlink()


# id, setup, payload overrides, extra env, expected exit, text in the reason
WRITE_TABLE: list[tuple[str, Callable[[Path], None], dict[str, Any], dict[str, str], int, str]] = [
    ("approved-write-to-the-sandbox", lambda r: None, {}, {}, ALLOW, ""),
    ("approved-write-by-the-configuration-agent", lambda r: None,
     {"agent": {"agent_id": "a1", "agent_type": "configuration"}}, {}, ALLOW, ""),
    ("void-is-checked-like-create", lambda r: None, {}, {}, ALLOW, ""),
    ("unregistered-target", lambda r: None, {"environment_id": "not-registered"}, {}, DENY, "not the environment"),
    ("target-id-missing", lambda r: None, {"environment_id": None}, {}, DENY, "environment_id"),
    ("production-kind", _kind("production"), {}, {}, DENY, "kind"),
    ("an-unknown-kind", _kind("uat"), {}, {}, DENY, "kind"),
    ("test-kind-is-allowed", _kind("test"), {}, {}, ALLOW, ""),
    ("implementation-kind-is-allowed", _kind("implementation"), {}, {}, ALLOW, ""),
    ("fingerprint-mismatch", _mismatch, {}, {}, DENY, "fingerprint"),
    ("fingerprint-mismatch-then-a-clean-check", _mismatch_then_ok, {}, {}, ALLOW, ""),
    ("fingerprint-mismatch-on-another-environment", _other_environment_mismatch, {}, {}, ALLOW, ""),
    ("no-client-record-bound", _no_client, {}, {}, DENY, "client record"),
    ("unapproved-version", lambda r: None, {"spec_version": 2}, {}, DENY, "not an approved"),
    ("item-not-in-the-approved-version", lambda r: None, {"spec_item_id": "pt-not-there"}, {}, DENY, "not in"),
    ("item-id-is-not-an-id", lambda r: None, {"spec_item_id": "../x"}, {}, DENY, "spec_item_id"),
    ("version-is-not-a-number", lambda r: None, {"spec_version": "1"}, {}, DENY, "spec_version"),
    ("item-missing", lambda r: None, {"spec_item_id": None}, {}, DENY, "spec_item_id"),
    ("approved-version-changed-after-approval", _hash_break, {}, {}, DENY, "changed after approval"),
    ("stale-version-when-a-newer-one-exists", _second_version, {"spec_version": 1}, {}, DENY, "stale"),
    ("latest-version-is-current", _second_version, {"spec_version": 2}, {}, ALLOW, ""),
    ("pinned-version-wins-over-latest", _second_version, {"spec_version": 2}, {"EPL_SPEC_VERSION": "1"}, DENY,
     "pinned"),
    ("pinned-version-matches", _second_version, {"spec_version": 1}, {"EPL_SPEC_VERSION": "1"}, ALLOW, ""),
    ("validation-agent", lambda r: None, {"agent": {"agent_id": "a2", "agent_type": "validation"}}, {}, DENY,
     "validation"),
    ("validation-agent-with-a-plugin-prefix", lambda r: None,
     {"agent": {"agent_id": "a2", "agent_type": "epl-delivery:validation"}}, {}, DENY, "validation"),
    ("validation-session", lambda r: None, {}, {"EPL_ROLE": "validation"}, DENY, "validation"),
    ("consultant-tool", lambda r: None, {"agent": {"agent_id": "a3", "agent_type": "epl-delivery:permit-audit"}}, {},
     DENY, "permit-audit"),
    ("assess-define-agent", lambda r: None, {"agent": {"agent_id": "a4", "agent_type": "assess-define"}}, {}, DENY,
     "assess-define"),
    ("session-without-a-role", lambda r: None, {}, {"EPL_ROLE": ""}, DENY, "observer"),
    ("hook-script-exception", lambda r: None, {}, {"EPL_GUARD_TEST_RAISE": "1"}, DENY, "internal error"),
]


@pytest.mark.parametrize(("setup", "overrides", "extra_env", "expected", "reason"),
                         [row[1:] for row in WRITE_TABLE], ids=[row[0] for row in WRITE_TABLE])
def test_epl_config_pre_tool_use(tmp_path: Path, record: Path, setup: Callable[[Path], None],
                                 overrides: dict[str, Any], extra_env: dict[str, str], expected: int,
                                 reason: str) -> None:
    setup(record)
    overrides = dict(overrides)
    payload = _write_payload(**overrides)
    result = _run("pre", payload, _bare_env(tmp_path, **extra_env))
    stderr = result.stderr.decode()
    assert result.returncode == expected, stderr
    assert result.stdout == b""
    if expected == DENY:
        assert stderr.startswith(PREFIX) and len(stderr.strip().splitlines()) == 1, stderr
        assert reason.lower() in stderr.lower(), stderr
        (line,) = [x for x in _audit(tmp_path) if x["event"] == "pre_denied"]
        assert line["tool"] == CREATE
        assert line["tool_use_id"] == "toolu_w1"
    else:
        assert stderr == ""
        assert _audit(tmp_path) == []


def test_the_void_tool_is_checked_like_the_create_tool(tmp_path: Path, record: Path) -> None:
    assert _run("pre", _write_payload(VOID), _bare_env(tmp_path)).returncode == ALLOW
    denied = _run("pre", _write_payload(VOID, environment_id="not-registered"), _bare_env(tmp_path))
    assert denied.returncode == DENY


def test_an_unknown_epl_config_tool_is_checked_too(tmp_path: Path, record: Path) -> None:
    payload = _write_payload(CONFIG + "tyl_epl_config_anything_create", environment_id="not-registered")
    assert _run("pre", payload, _bare_env(tmp_path)).returncode == DENY


def test_a_read_tool_is_allowed_for_every_role(tmp_path: Path, record: Path) -> None:
    payload = {"session_id": "s", "hook_event_name": "PreToolUse", "tool_use_id": "t",
               "tool_name": "mcp__plugin_epl-delivery_epl-read__tyl_epl_db_named_query_get",
               "tool_input": {"query_id": "permit-inventory"}, "agent_id": "a", "agent_type": "validation"}
    result = _run("pre", payload, _bare_env(tmp_path, EPL_ROLE="validation"))
    assert result.returncode == ALLOW, result.stderr


def test_the_denial_does_not_leak_a_path_or_a_secret(tmp_path: Path, record: Path) -> None:
    result = _run("pre", _write_payload(environment_id="not-registered"), _bare_env(tmp_path))
    assert str(tmp_path) not in result.stderr.decode()


# --- the matchers in hooks.json -------------------------------------------------------------

def test_the_pre_tool_use_matcher_covers_epl_config_and_nothing_wider() -> None:
    matcher = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"][0]["matcher"]
    for tool in (CREATE, VOID, CONFIG + "tyl_epl_config_whatever_update"):
        assert re.search(matcher, tool), tool
    for tool in ("mcp__plugin_epl-delivery_spec-store__tyl_epl_spec_item_get", "TodoWrite",
                 "mcp__plugin_epl-delivery_epl-configx__tyl_epl_config_x"):
        assert not re.search(matcher, tool), tool


def test_the_stub_tool_names_are_real_tool_names() -> None:
    """The matcher was written from names the stub server registers, which the live session also shows."""
    from epl_delivery.config import server

    assert {CREATE.removeprefix(CONFIG), VOID.removeprefix(CONFIG)} == set(server.TOOL_NAMES)


def test_hooks_json_registers_stop_and_subagent_stop_to_fail_closed() -> None:
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
    for event, arg in (("Stop", "stop"), ("SubagentStop", "subagent_stop")):
        (group,) = hooks[event]
        (handler,) = group["hooks"]
        assert handler == {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/scripts/hooks/run-guard.sh",
                           "args": [arg], "timeout": 30, "onFailure": "block"}, event


# --- Stop and SubagentStop ------------------------------------------------------------------

def _result(item: str = ITEM, attempt: int = 1, passed: bool = False, version: int = 1, check: str = "state") -> dict:
    return {"spec_item_id": item, "spec_version": version, "check": check, "expected": 1, "observed": 0,
            "passed": passed, "evidence": [], "attempt": attempt, "timestamp": "2026-12-04T00:00:00Z"}


def _results(*rows: dict) -> Callable[[Path], None]:
    return lambda record: _jsonl(record / "results.jsonl", *rows)


def _committed_write(change_set: str = "cs-1", session: str = "sess-1", agent_id: str | None = None) -> dict:
    return {"event": "post", "session_id": session, "agent_id": agent_id, "tool": CREATE, "committed": True,
            "change_set_id": change_set, "rows_expected": 1, "rows_changed": 1}


def _change_log(change_set: str) -> dict:
    return {"change_set_id": change_set, "spec_item_id": ITEM, "spec_version": 1, "tool": CREATE, "parameters": {},
            "environment": "echo-sandbox", "before_snapshot": {}, "after_snapshot": {}, "rows_expected": 1,
            "rows_changed": 1, "timestamp": "2026-12-04T00:00:00Z", "agent_role": "configuration"}


def _audit_lines(*lines: dict) -> Callable[[Path], None]:
    return lambda record: _jsonl(record / "audit" / "tool-calls.jsonl", *lines)


def _both(*setups: Callable[[Path], None]) -> Callable[[Path], None]:
    def run(record: Path) -> None:
        for setup in setups:
            setup(record)

    return run


def _blocked(n: int, session: str = "sess-1") -> Callable[[Path], None]:
    return _audit_lines(*[{"event": "stop_blocked", "session_id": session} for _ in range(n)])


# id, setup, extra env, agent fields, expected exit, text in the reason
STOP_TABLE: list[tuple[str, Callable[[Path], None], dict[str, str], dict[str, Any], int, str]] = [
    ("nothing-open", lambda r: None, {}, {}, ALLOW, ""),
    ("an-open-failure-blocks-configuration", _results(_result()), {}, {}, DENY, ITEM),
    ("the-reason-names-the-attempt-and-the-cap", _results(_result(attempt=2)), {}, {}, DENY, "attempt 2 of 3"),
    ("a-failure-at-the-cap-is-an-escalation-not-a-block", _results(_result(attempt=3)), {}, {}, ALLOW, ""),
    ("the-cap-comes-from-the-environment", _results(_result(attempt=3)), {"EPL_FIX_CAP": "5"}, {}, DENY, "of 5"),
    ("a-later-pass-clears-the-failure", _results(_result(), _result(attempt=2, passed=True)), {}, {}, ALLOW, ""),
    ("a-pass-for-another-item-does-not-clear-it",
     _results(_result(), _result(item="wc-fence-sample-residential", passed=True)), {}, {}, DENY, ITEM),
    ("a-pass-of-another-check-does-not-clear-it",
     _results(_result(), _result(passed=True, check="e2e")), {}, {}, DENY, ITEM),
    ("an-open-failure-does-not-block-validation", _results(_result()), {"EPL_ROLE": "validation"}, {}, ALLOW, ""),
    ("an-open-failure-does-not-block-a-consultant-agent", _results(_result()), {},
     {"agent_id": "a", "agent_type": "epl-delivery:permit-audit"}, ALLOW, ""),
    ("a-committed-write-with-no-change-log-entry", _audit_lines(_committed_write()), {}, {}, DENY, "cs-1"),
    ("a-committed-write-with-its-change-log-entry",
     _both(_audit_lines(_committed_write()), lambda r: _jsonl(r / "change-log.jsonl", _change_log("cs-1"))),
     {}, {}, ALLOW, ""),
    ("a-write-that-did-not-commit-needs-no-entry",
     _audit_lines({**_committed_write(), "committed": False}), {}, {}, ALLOW, ""),
    ("a-write-from-another-session-is-not-this-sessions-to-explain",
     _audit_lines(_committed_write(session="old-session")), {}, {}, ALLOW, ""),
    ("stops-are-released-after-five-blocks", _both(_results(_result()), _blocked(5)), {}, {}, ALLOW, "released"),
    ("four-blocks-still-block", _both(_results(_result()), _blocked(4)), {}, {}, DENY, ITEM),
    ("blocks-in-another-session-do-not-count", _both(_results(_result()), _blocked(9, "old")), {}, {}, DENY, ITEM),
    ("hook-script-exception", _results(_result()), {"EPL_GUARD_TEST_RAISE": "1"}, {}, DENY, "internal error"),
]


def _stop_payload(event: str, **extra: Any) -> dict[str, Any]:
    return {"session_id": "sess-1", "hook_event_name": "Stop" if event == "stop" else "SubagentStop",
            "stop_hook_active": False, **extra}


@pytest.mark.parametrize("event", ["stop", "subagent_stop"])
@pytest.mark.parametrize(("setup", "extra_env", "agent", "expected", "reason"), [row[1:] for row in STOP_TABLE],
                         ids=[row[0] for row in STOP_TABLE])
def test_stop_hooks(tmp_path: Path, record: Path, event: str, setup: Callable[[Path], None],
                    extra_env: dict[str, str], agent: dict[str, Any], expected: int, reason: str) -> None:
    setup(record)
    payload = _stop_payload(event, **agent)
    result = _run(event, payload, _bare_env(tmp_path, **extra_env))
    stderr = result.stderr.decode()
    if expected == DENY:
        assert result.returncode == DENY, stderr
        assert stderr.startswith(PREFIX) and reason.lower() in stderr.lower(), stderr
        assert [x["event"] for x in _audit(tmp_path)][-1] == "stop_blocked"
    else:
        assert result.returncode == ALLOW, stderr
        assert result.stdout == b""
        if reason:  # a release is allowed, and says so on stderr and in the log
            assert reason in stderr
            assert [x["event"] for x in _audit(tmp_path)][-1] == "stop_released"


def test_an_open_failure_is_cleared_once_the_pass_is_recorded(tmp_path: Path, record: Path) -> None:
    """The Done-when line: blocks while the stubbed failure is open, allows once it is cleared."""
    env = _bare_env(tmp_path)
    _jsonl(record / "results.jsonl", _result())
    assert _run("stop", _stop_payload("stop"), env).returncode == DENY
    _jsonl(record / "results.jsonl", _result(attempt=2, passed=True))
    assert _run("stop", _stop_payload("stop"), env).returncode == ALLOW


def test_stop_with_no_record_bound_lets_an_unrelated_session_finish(tmp_path: Path) -> None:
    env = _bare_env(tmp_path)
    del env["EPL_CLIENT_RECORD"]
    assert _run("stop", _stop_payload("stop"), env).returncode == ALLOW


def test_a_stop_hook_that_cannot_read_the_results_blocks(tmp_path: Path, record: Path) -> None:
    (record / "results.jsonl").write_text("{not json\n")
    result = _run("stop", _stop_payload("stop"), _bare_env(tmp_path))
    assert result.returncode == DENY
    assert result.stderr.decode().startswith(PREFIX)


# --- PostToolUse: rows changed against rows expected ---------------------------------------

def _post(tmp_path: Path, response: Any, tool: str = CREATE) -> subprocess.CompletedProcess[bytes]:
    payload = _write_payload(tool)
    payload.update(hook_event_name="PostToolUse", tool_response=response)
    return _run("post", payload, _bare_env(tmp_path))


def _mcp(body: dict) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(body)}], "structuredContent": body}


@pytest.mark.parametrize("shape", ["plain", "mcp-content"])
def test_a_row_count_mismatch_is_logged_and_flagged_to_the_agent(tmp_path: Path, shape: str) -> None:
    body = {"change_set_id": "cs-9", "committed": False, "rows_expected": 3, "rows_changed": 5}
    result = _post(tmp_path, body if shape == "plain" else _mcp(body))
    assert result.returncode == ALLOW, result.stderr
    (line,) = _audit(tmp_path)
    assert (line["rows_expected"], line["rows_changed"], line["row_mismatch"]) == (3, 5, True)
    assert (line["change_set_id"], line["committed"]) == ("cs-9", False)
    out = json.loads(result.stdout)
    assert out["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    context = out["hookSpecificOutput"]["additionalContext"]
    assert "3" in context and "5" in context and "cs-9" in context


def test_matching_row_counts_are_logged_without_a_flag(tmp_path: Path) -> None:
    result = _post(tmp_path, {"change_set_id": "cs-1", "committed": True, "rows_expected": 2, "rows_changed": 2})
    assert result.returncode == ALLOW and result.stdout == b""
    (line,) = _audit(tmp_path)
    assert (line["rows_expected"], line["rows_changed"], line["row_mismatch"]) == (2, 2, False)


def test_a_write_response_without_row_counts_is_flagged(tmp_path: Path) -> None:
    result = _post(tmp_path, {"change_set_id": "cs-1", "committed": True})
    assert result.returncode == ALLOW
    (line,) = _audit(tmp_path)
    assert line["row_mismatch"] is True
    assert json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


def test_the_audit_line_for_a_write_holds_no_result_data(tmp_path: Path) -> None:
    body = {"change_set_id": "cs-1", "committed": True, "rows_expected": 1, "rows_changed": 1,
            "after_snapshot": {"secret-looking": "WRITE-CANARY-VALUE"}}
    _post(tmp_path, body)
    assert "WRITE-CANARY-VALUE" not in (tmp_path / "record" / "audit" / "tool-calls.jsonl").read_text()


def test_post_for_a_read_tool_is_unchanged(tmp_path: Path) -> None:
    payload = {"session_id": "s", "hook_event_name": "PostToolUse", "tool_use_id": "t", "tool_name": "Bash",
               "tool_input": {"command": "ls"}, "tool_response": {"stdout": "x"}}
    result = _run("post", payload, _bare_env(tmp_path))
    assert result.returncode == ALLOW and result.stdout == b""
    (line,) = _audit(tmp_path)
    assert "row_mismatch" not in line


def test_every_call_of_a_session_is_in_the_audit_log_in_order(tmp_path: Path, record: Path) -> None:
    """A denied write, then an allowed write and its result: a `pre_denied` line, then `post`, in call order."""
    env = _bare_env(tmp_path)
    assert _run("pre", _write_payload(environment_id="not-registered"), env).returncode == DENY
    assert _run("pre", _write_payload(), env).returncode == ALLOW
    post = _write_payload()
    post.update(hook_event_name="PostToolUse", tool_response={"change_set_id": "cs-1", "committed": False,
                                                                "rows_expected": 0, "rows_changed": 0})
    assert _run("post", post, env).returncode == ALLOW
    assert [x["event"] for x in _audit(tmp_path)] == ["pre_denied", "post"]
    assert os.path.getsize(tmp_path / "record" / "audit" / "tool-calls.jsonl") > 0
