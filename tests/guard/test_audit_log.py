"""R1: the PostToolUse audit log (`epl_delivery.guard.audit`).

One JSON line per tool call, appended under a lock because specialists run in parallel. The log
holds the inputs (long strings hashed) and a sha256 of the result, never the result itself.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest
from epl_delivery.guard import audit, hook

PLUGIN = Path(__file__).resolve().parents[2] / "plugin" / "epl-delivery"
RUN_GUARD = PLUGIN / "scripts" / "hooks" / "run-guard.sh"
EPL_READ_QUERY = "mcp__plugin_epl-delivery_epl-read__tyl_epl_db_query_search"
RESULT_MARKER = "ZZ-RESULT-MARKER-7731"


def _payload(tool_use_id: str = "toolu_01AuditTest0001", **extra: object) -> dict:
    payload: dict = {
        "session_id": "r1-audit-session",
        "transcript_path": "/Users/example/.claude/projects/-Users-example-proj/r1-audit-session.jsonl",
        "cwd": "/Users/example/proj",
        "permission_mode": "default",
        "hook_event_name": "PostToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "ls -la", "description": "List files"},
        "tool_response": {"stdout": f"total 0 {RESULT_MARKER}", "stderr": "", "interrupted": False},
        "tool_use_id": tool_use_id,
        "duration_ms": 12,
    }
    payload.update(extra)
    return payload


def _environ(record: Path, **extra: str) -> dict[str, str]:
    env = {"EPL_CLIENT_RECORD": str(record), "HOME": str(record.parent / "home")}
    env.update(extra)
    return env


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def _canonical_sha(value: object) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_log_path_is_under_the_client_record(tmp_path: Path) -> None:
    record = tmp_path / "record"
    assert audit.audit_path(_environ(record)) == record / "audit" / "tool-calls.jsonl"


def test_log_path_falls_back_to_plugin_data_then_home(tmp_path: Path) -> None:
    data = tmp_path / "data"
    assert audit.audit_path({"CLAUDE_PLUGIN_DATA": str(data), "HOME": str(tmp_path)}) == (
        data / "audit" / "unbound.jsonl"
    )
    assert audit.audit_path({"HOME": str(tmp_path)}) == (
        tmp_path / ".claude" / "plugins" / "data" / "epl-delivery" / "audit" / "unbound.jsonl"
    )


def test_lines_are_appended_in_order_with_every_field(tmp_path: Path) -> None:
    record = tmp_path / "record"
    for n in range(5):
        audit.record("post", _payload(f"toolu_{n:04d}", agent_id="agent-7", agent_type="intake"), _environ(record))
    lines = _lines(record / "audit" / "tool-calls.jsonl")
    assert [line["tool_use_id"] for line in lines] == [f"toolu_{n:04d}" for n in range(5)]
    first = lines[0]
    assert first["event"] == "post"
    assert first["session_id"] == "r1-audit-session"
    assert first["agent_id"] == "agent-7"
    assert first["agent_type"] == "intake"
    assert first["tool"] == "Bash"
    assert first["inputs"] == {"command": "ls -la", "description": "List files"}
    assert first["duration_ms"] == 12
    assert first["os_user"]
    assert first["time"].endswith("Z") and "T" in first["time"]
    assert first["result_sha256"] == _canonical_sha(_payload()["tool_response"])


def test_twenty_concurrent_processes_write_twenty_intact_lines(tmp_path: Path) -> None:
    record = tmp_path / "record"
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "CLAUDE_PLUGIN_ROOT": str(PLUGIN)}
    env["EPL_CLIENT_RECORD"] = str(record)
    # Each line is large (about 120 KB), so an unlocked append would interleave.
    big_input = {"chunks": [f"{n:03d}" + "x" * 400 for n in range(300)]}
    procs = []
    for n in range(20):
        proc = subprocess.Popen(
            [str(RUN_GUARD), "post"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        procs.append((n, proc))
    for n, proc in procs:
        proc.stdin.write(json.dumps(_payload(f"toolu_concurrent_{n:02d}", tool_input=big_input)).encode())
        proc.stdin.close()
    for _, proc in procs:
        assert proc.wait(timeout=60) == 0, proc.stderr.read().decode()
        proc.stdout.close()
        proc.stderr.close()
    raw = (record / "audit" / "tool-calls.jsonl").read_text()
    lines = raw.splitlines()
    assert len(lines) == 20
    parsed = [json.loads(line) for line in lines]
    assert sorted(p["tool_use_id"] for p in parsed) == [f"toolu_concurrent_{n:02d}" for n in range(20)]
    assert all(p["inputs"] == big_input for p in parsed)


def test_the_result_never_appears_in_the_log(tmp_path: Path) -> None:
    record = tmp_path / "record"
    audit.record("post", _payload(), _environ(record))
    failure = _payload("toolu_fail", hook_event_name="PostToolUseFailure", error=f"Exit code 1\n{RESULT_MARKER}")
    del failure["tool_response"]
    audit.record("post_failure", failure, _environ(record))
    text = (record / "audit" / "tool-calls.jsonl").read_text()
    assert RESULT_MARKER not in text
    lines = _lines(record / "audit" / "tool-calls.jsonl")
    assert lines[1]["event"] == "post_failure"
    assert lines[1]["result_sha256"] == hashlib.sha256(failure["error"].encode("utf-8")).hexdigest()


def test_long_input_strings_are_hashed(tmp_path: Path) -> None:
    record = tmp_path / "record"
    long_text = "y" * 501
    kept = "z" * 500
    edits = [{"old_string": kept, "new_string": long_text}]
    tool_input = {"file_path": "/x/a.md", "content": long_text, "edits": edits}
    audit.record("post", _payload(tool_name="Write", tool_input=tool_input), _environ(record))
    (line,) = _lines(record / "audit" / "tool-calls.jsonl")
    digest = {"sha256": hashlib.sha256(long_text.encode("utf-8")).hexdigest(), "length": 501}
    assert line["inputs"]["content"] == digest
    assert line["inputs"]["edits"] == [{"old_string": kept, "new_string": digest}]
    assert line["inputs"]["file_path"] == "/x/a.md"
    assert long_text not in (record / "audit" / "tool-calls.jsonl").read_text()


AUDIT = {"environment_id": "sandbox-epl", "row_count": 3, "correlation_id": "corr-0001"}
BODY = {"columns": ["NAME"], "rows": [[RESULT_MARKER]], "audit": AUDIT}

RESPONSE_SHAPES = {
    "dict-with-audit": BODY,
    "structured-content": {"structuredContent": BODY, "content": [{"type": "text", "text": json.dumps(BODY)}]},
    "content-blocks": [{"type": "text", "text": json.dumps(BODY)}],
    "call-tool-result": {"content": [{"type": "text", "text": json.dumps(BODY)}], "isError": False},
    "json-string": json.dumps(BODY),
}


@pytest.mark.parametrize("shape", sorted(RESPONSE_SHAPES))
def test_epl_read_fields_come_from_every_response_shape(tmp_path: Path, shape: str) -> None:
    record = tmp_path / "record"
    payload = _payload(
        tool_name=EPL_READ_QUERY,
        tool_input={"sql": "SELECT NAME FROM PMPERMITTYPE"},
        tool_response=RESPONSE_SHAPES[shape],
    )
    audit.record("post", payload, _environ(record))
    (line,) = _lines(record / "audit" / "tool-calls.jsonl")
    assert line["environment_id"] == "sandbox-epl"
    assert line["row_count"] == 3
    assert line["correlation_id"] == "corr-0001"
    assert RESULT_MARKER not in (record / "audit" / "tool-calls.jsonl").read_text()


def test_epl_read_fields_are_null_when_the_response_has_no_audit(tmp_path: Path) -> None:
    record = tmp_path / "record"
    payload = _payload(tool_name=EPL_READ_QUERY, tool_input={"sql": "SELECT 1"}, tool_response="not json")
    audit.record("post", payload, _environ(record))
    (line,) = _lines(record / "audit" / "tool-calls.jsonl")
    assert line["environment_id"] is None and line["row_count"] is None and line["correlation_id"] is None
    assert line["login"] is None


def test_epl_read_audit_values_that_are_not_scalars_are_dropped(tmp_path: Path) -> None:
    record = tmp_path / "record"
    body = {"audit": {"environment_id": {"rows": [RESULT_MARKER]}, "row_count": [1], "correlation_id": "c-1"}}
    audit.record("post", _payload(tool_name=EPL_READ_QUERY, tool_response=body), _environ(record))
    (line,) = _lines(record / "audit" / "tool-calls.jsonl")
    assert line["environment_id"] is None and line["row_count"] is None and line["correlation_id"] == "c-1"
    assert RESULT_MARKER not in (record / "audit" / "tool-calls.jsonl").read_text()


def _write_server_log(record: Path, entries: list[dict]) -> None:
    log = record / "audit" / "epl-read.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("".join(json.dumps(e) + "\n" for e in entries))


def test_login_is_copied_from_the_server_log_by_correlation_id(tmp_path: Path) -> None:
    record = tmp_path / "record"
    entries = [{"correlation_id": f"corr-{n:04d}", "login": f"login-{n:04d}"} for n in range(250)]
    _write_server_log(record, entries)
    body = {"audit": {"environment_id": "sandbox-epl", "row_count": 1, "correlation_id": "corr-0100"}}
    audit.record("post", _payload(tool_name=EPL_READ_QUERY, tool_response=body), _environ(record))
    (line,) = _lines(record / "audit" / "tool-calls.jsonl")
    assert line["login"] == "login-0100"


def test_login_lookup_reads_only_the_last_200_lines(tmp_path: Path) -> None:
    record = tmp_path / "record"
    entries = [{"correlation_id": f"corr-{n:04d}", "login": f"login-{n:04d}"} for n in range(250)]
    _write_server_log(record, entries)
    body = {"audit": {"environment_id": "sandbox-epl", "row_count": 1, "correlation_id": "corr-0010"}}
    audit.record("post", _payload(tool_name=EPL_READ_QUERY, tool_response=body), _environ(record))
    (line,) = _lines(record / "audit" / "tool-calls.jsonl")
    assert line["login"] is None


def test_login_is_null_without_a_server_log_or_a_match(tmp_path: Path) -> None:
    record = tmp_path / "record"
    body = {"audit": {"environment_id": "sandbox-epl", "row_count": 1, "correlation_id": "corr-9999"}}
    audit.record("post", _payload(tool_name=EPL_READ_QUERY, tool_response=body), _environ(record))
    _write_server_log(record, [{"correlation_id": "corr-0001", "login": "login-0001"}, {"bad": "line"}])
    with (record / "audit" / "epl-read.jsonl").open("a") as fh:
        fh.write("{not json\n")
    audit.record("post", _payload(tool_name=EPL_READ_QUERY, tool_response=body), _environ(record))
    lines = _lines(record / "audit" / "tool-calls.jsonl")
    assert [line["login"] for line in lines] == [None, None]


def test_non_epl_read_tools_carry_no_epl_read_fields(tmp_path: Path) -> None:
    record = tmp_path / "record"
    audit.record("post", _payload(), _environ(record))
    (line,) = _lines(record / "audit" / "tool-calls.jsonl")
    assert not {"environment_id", "row_count", "correlation_id", "login"} & set(line)


def test_a_denial_writes_a_pre_denied_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    record = tmp_path / "record"
    monkeypatch.setenv("EPL_CLIENT_RECORD", str(record))
    payload = _payload(hook_event_name="PreToolUse", tool_input={"command": "sqlcmd -S h"})
    del payload["tool_response"]
    monkeypatch.setattr("sys.stdin", _Stdin(json.dumps(payload)))
    assert hook.main(["pre"]) == 2
    assert capsys.readouterr().err.startswith("[epl-delivery guard]")
    (line,) = _lines(record / "audit" / "tool-calls.jsonl")
    assert line["event"] == "pre_denied"
    assert line["tool"] == "Bash"
    assert line["inputs"] == {"command": "sqlcmd -S h"}
    assert line["reason"]
    assert line["result_sha256"] is None


def test_post_events_exit_zero_and_print_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    record = tmp_path / "record"
    monkeypatch.setenv("EPL_CLIENT_RECORD", str(record))
    monkeypatch.setattr("sys.stdin", _Stdin(json.dumps(_payload())))
    assert hook.main(["post"]) == 0
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""
    assert len(_lines(record / "audit" / "tool-calls.jsonl")) == 1


def test_an_unwritable_log_fails_the_hook(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    record = tmp_path / "record"
    record.mkdir()
    (record / "audit").write_text("a file where the folder should be")
    monkeypatch.setenv("EPL_CLIENT_RECORD", str(record))
    monkeypatch.setattr("sys.stdin", _Stdin(json.dumps(_payload())))
    assert hook.main(["post"]) == 2
    assert capsys.readouterr().err.startswith("[epl-delivery guard]")


class _Stdin:
    """Minimal stand-in for sys.stdin with a binary buffer, as the hook reads bytes."""

    def __init__(self, text: str) -> None:
        import io

        self.buffer = io.BytesIO(text.encode("utf-8"))

    def read(self) -> str:
        return self.buffer.read().decode("utf-8")


def test_log_file_is_private(tmp_path: Path) -> None:
    record = tmp_path / "record"
    path = audit.record("post", _payload(), _environ(record))
    assert path == record / "audit" / "tool-calls.jsonl"
    assert oct(os.stat(path).st_mode & 0o777) == oct(0o600)
