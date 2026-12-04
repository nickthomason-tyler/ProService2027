"""R1: recorded hook input fed to the real hook wrapper, as Claude Code would run it.

Every case runs `scripts/hooks/run-guard.sh` as a subprocess under a bare environment
(`PATH=/usr/bin:/bin`, a tmp `HOME`, no project virtual environment), so `python3` is the system
interpreter. A pass here is the evidence that the deny holds on a fresh machine. The wrapper
failure tests show that a guard whose interpreter or script is missing, or that crashes, blocks
the call (exit 2) instead of letting it through.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PLUGIN = REPO / "plugin" / "epl-delivery"
RUN_GUARD = PLUGIN / "scripts" / "hooks" / "run-guard.sh"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "hook-input"
PREFIX = "[epl-delivery guard]"

DENY, ALLOW = 2, 0

# fixture file, extra environment, expected exit code
TABLE = [
    ("bash-sqlcmd.json", {}, DENY),
    ("bash-bcp.json", {}, DENY),
    ("bash-bash-c-sqlcmd.json", {}, DENY),
    ("bash-driver-import.json", {}, DENY),
    ("bash-epl-sql.json", {}, DENY),
    ("bash-env.json", {}, DENY),
    ("read-env.json", {}, DENY),
    ("grep-env.json", {}, DENY),
    ("grep-env-glob.json", {}, DENY),
    ("bash-ls.json", {"EPL_GUARD_TEST_RAISE": "1"}, DENY),
    ("epl-read-delete.json", {}, DENY),
    ("epl-read-named-bad-id.json", {}, DENY),
    ("epl-read-select.json", {}, ALLOW),
    ("epl-read-named-ok.json", {}, ALLOW),
    ("epl-read-table-get.json", {}, ALLOW),
    ("legacy-read-sync-ok.json", {}, ALLOW),
    ("legacy-read-bad-adapter.json", {}, DENY),
    ("legacy-read-bad-env.json", {}, DENY),
    ("bash-ls.json", {}, ALLOW),
    ("bash-git-status.json", {}, ALLOW),
    ("read-normal.json", {}, ALLOW),
    ("grep-normal.json", {}, ALLOW),
]


def _bare_env(tmp_path: Path, **extra: str) -> dict[str, str]:
    (tmp_path / "home").mkdir(exist_ok=True)
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path / "home"),
        "CLAUDE_PLUGIN_ROOT": str(PLUGIN),
        "EPL_CLIENT_RECORD": str(tmp_path / "record"),
    }
    env.update(extra)
    return env


def _run(argv: list[str], stdin: bytes, env: dict[str, str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(argv, input=stdin, capture_output=True, env=env, timeout=60, check=False)


def _audit_lines(tmp_path: Path) -> list[dict]:
    log = tmp_path / "record" / "audit" / "tool-calls.jsonl"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


pytestmark = pytest.mark.skipif(not Path("/usr/bin/python3").exists(), reason="needs the system python3")


def test_every_fixture_is_in_the_table() -> None:
    assert {p.name for p in FIXTURES.glob("*.json")} == {name for name, _, _ in TABLE}


def test_python3_resolves_to_the_system_interpreter_outside_any_venv(tmp_path: Path) -> None:
    env = _bare_env(tmp_path)
    found = _run(["/bin/sh", "-c", "command -v python3"], b"", env).stdout.decode().strip()
    assert found == "/usr/bin/python3"
    prefix = _run([found, "-I", "-c", "import sys; print(sys.prefix)"], b"", env).stdout.decode().strip()
    assert not prefix.startswith(str(REPO)), "the hook must not depend on the project's virtual environment"


@pytest.mark.parametrize(
    ("fixture", "extra_env", "expected"),
    TABLE,
    ids=[f"{name.removesuffix('.json')}{'+raise' if env else ''}" for name, env, _ in TABLE],
)
def test_recorded_hook_input(tmp_path: Path, fixture: str, extra_env: dict[str, str], expected: int) -> None:
    payload = (FIXTURES / fixture).read_bytes()
    result = _run([str(RUN_GUARD), "pre"], payload, _bare_env(tmp_path, **extra_env))
    stderr = result.stderr.decode()
    assert result.returncode == expected, stderr
    assert result.stdout == b""
    if expected == DENY:
        assert stderr.startswith(PREFIX), stderr
        assert len(stderr.strip().splitlines()) == 1, "the reason is one line"
        (line,) = _audit_lines(tmp_path)
        assert line["event"] == "pre_denied"
        assert line["tool"] == json.loads(payload)["tool_name"]
        assert line["tool_use_id"] == json.loads(payload)["tool_use_id"]
    else:
        assert stderr == ""
        assert _audit_lines(tmp_path) == []


@pytest.mark.parametrize("event", ["post", "post_failure"])
def test_post_events_append_one_audit_line(tmp_path: Path, event: str) -> None:
    payload = json.loads((FIXTURES / "bash-ls.json").read_text())
    payload["hook_event_name"] = "PostToolUse" if event == "post" else "PostToolUseFailure"
    if event == "post":
        payload["tool_response"] = {"stdout": "total 0", "stderr": "", "interrupted": False}
    else:
        payload["error"] = "Exit code 1"
    result = _run([str(RUN_GUARD), event], json.dumps(payload).encode(), _bare_env(tmp_path))
    assert result.returncode == 0, result.stderr.decode()
    (line,) = _audit_lines(tmp_path)
    assert line["event"] == event


@pytest.mark.parametrize("stdin", [b"", b"not json", b"[1, 2]", b'{"tool_name": "Bash"', b"\xff\xfe"])
def test_malformed_stdin_blocks(tmp_path: Path, stdin: bytes) -> None:
    result = _run([str(RUN_GUARD), "pre"], stdin, _bare_env(tmp_path))
    assert result.returncode == 2
    assert result.stderr.decode().startswith(PREFIX)


def test_a_missing_tool_input_blocks(tmp_path: Path) -> None:
    payload = json.loads((FIXTURES / "bash-ls.json").read_text())
    del payload["tool_input"]
    assert _run([str(RUN_GUARD), "pre"], json.dumps(payload).encode(), _bare_env(tmp_path)).returncode == 2


@pytest.mark.parametrize("argv", [[], ["unknown"], ["PreToolUse"]])
def test_an_unknown_event_blocks(tmp_path: Path, argv: list[str]) -> None:
    payload = (FIXTURES / "bash-ls.json").read_bytes()
    result = _run([str(RUN_GUARD), *argv], payload, _bare_env(tmp_path))
    assert result.returncode == 2
    assert result.stderr.decode().startswith(PREFIX)


def test_no_python3_on_path_blocks(tmp_path: Path) -> None:
    payload = (FIXTURES / "bash-ls.json").read_bytes()
    result = _run(["/bin/sh", str(RUN_GUARD), "pre"], payload, _bare_env(tmp_path, PATH="/nonexistent"))
    assert result.returncode == 2
    assert "python3" in result.stderr.decode()


def _copy_scripts(tmp_path: Path) -> Path:
    root = tmp_path / "plugin-copy"
    shutil.copytree(PLUGIN / "scripts", root / "scripts")
    return root


@pytest.mark.parametrize("set_root", [True, False], ids=["CLAUDE_PLUGIN_ROOT-set", "root-from-script-path"])
def test_a_missing_guard_script_blocks(tmp_path: Path, set_root: bool) -> None:
    root = _copy_scripts(tmp_path)
    (root / "scripts" / "hooks" / "guard.py").unlink()
    env = _bare_env(tmp_path)
    if set_root:
        env["CLAUDE_PLUGIN_ROOT"] = str(root)
    else:
        del env["CLAUDE_PLUGIN_ROOT"]
    payload = (FIXTURES / "bash-ls.json").read_bytes()
    result = _run(["/bin/sh", str(root / "scripts" / "hooks" / "run-guard.sh"), "pre"], payload, env)
    assert result.returncode == 2
    assert "guard.py" in result.stderr.decode()


def test_a_guard_that_cannot_import_its_package_blocks(tmp_path: Path) -> None:
    root = _copy_scripts(tmp_path)  # scripts only: no src/ next to them
    env = _bare_env(tmp_path, CLAUDE_PLUGIN_ROOT=str(root))
    payload = (FIXTURES / "bash-ls.json").read_bytes()
    result = _run([str(root / "scripts" / "hooks" / "run-guard.sh"), "pre"], payload, env)
    assert result.returncode == 2
    assert result.stderr.decode().startswith(PREFIX)


def test_the_wrapper_is_an_executable_posix_script() -> None:
    assert RUN_GUARD.stat().st_mode & 0o111
    assert RUN_GUARD.read_text().startswith("#!/bin/sh\n")


HOOK_COMMAND = "${CLAUDE_PLUGIN_ROOT}/scripts/hooks/run-guard.sh"


def test_hooks_json_registers_every_guard_to_fail_closed() -> None:
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
    expected = {"PreToolUse": "pre", "PostToolUse": "post", "PostToolUseFailure": "post_failure", "Stop": "stop",
                "SubagentStop": "subagent_stop"}
    assert set(hooks) == set(expected)
    for event, arg in expected.items():
        (group,) = hooks[event]
        (handler,) = group["hooks"]
        assert handler == {
            "type": "command",
            "command": HOOK_COMMAND,
            "args": [arg],
            "timeout": 30,
            "onFailure": "block",
        }, event
    assert hooks["PostToolUse"][0]["matcher"] == "*"
    assert hooks["PostToolUseFailure"][0]["matcher"] == "*"


@pytest.mark.parametrize(
    ("tool", "matched"),
    [
        ("Bash", True),
        ("Read", True),
        ("Grep", True),
        ("Edit", True),
        ("Write", True),
        ("MultiEdit", True),
        ("NotebookEdit", True),
        ("mcp__plugin_epl-delivery_epl-read__tyl_epl_db_query_search", True),
        ("mcp__plugin_epl-delivery_epl-read__tyl_epl_db_named_query_get", True),
        ("mcp__plugin_epl-delivery_legacy-read__tyl_epl_legacy_config_sync", True),
        ("mcp__plugin_epl-delivery_epl-config__tyl_epl_config_change_set_create", True),
        ("mcp__plugin_epl-delivery_epl-config__tyl_epl_config_change_set_void", True),
        ("mcp__plugin_epl-delivery_spec-store__tyl_epl_profile_item_get", False),
        ("TodoWrite", False),
        ("Glob", False),
    ],
)
def test_pre_tool_use_matcher(tool: str, matched: bool) -> None:
    import re

    matcher = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"][0]["matcher"]
    # Claude Code evaluates a matcher with any character outside [A-Za-z0-9_ ,|-] as an unanchored
    # JavaScript regular expression; Python's re.search agrees with it for this pattern.
    assert bool(re.search(matcher, tool)) is matched


def test_manifest_requires_a_claude_code_that_honors_on_failure() -> None:
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
    assert manifest["engines"] == {"claude-code": ">=2.1.323"}
