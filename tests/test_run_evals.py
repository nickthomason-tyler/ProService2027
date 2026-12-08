"""`scripts/run_evals.sh` builds a fresh throwaway client record, then runs `claude plugin eval` on the plugin.

The config evals set `EVAL_EPL_CLIENT_RECORD: /tmp/epl-eval-record`, and the hooks append to that record's audit log,
so a run on a stale record is not a clean run. The wrapper makes the rebuild impossible to forget. A fake `claude`
on PATH records what it was asked to run."""

from __future__ import annotations

import json
import os
import stat
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WRAPPER = REPO / "scripts" / "run_evals.sh"


def _run(tmp_path: Path, *args: str, stale: bool = False) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    record = tmp_path / "record"
    if stale:
        (record / "audit").mkdir(parents=True)
        (record / "client.json").write_text("{}")
        (record / "audit" / "tool-calls.jsonl").write_text('{"stale": true}\n')
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "claude"
    fake.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{tmp_path}/argv"\nls "$EPL_EVAL_RECORD" > "{tmp_path}/seen"\n')
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "EPL_EVAL_RECORD": str(record)}
    result = subprocess.run([str(WRAPPER), *args], env=env, capture_output=True, text=True, timeout=120, check=False)
    argv = (tmp_path / "argv").read_text().splitlines() if (tmp_path / "argv").exists() else []
    return result, argv


def test_it_builds_the_record_and_runs_the_eval_without_publishing(tmp_path: Path) -> None:
    result, argv = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert argv[:3] == ["plugin", "eval", "plugin/epl-delivery"]
    assert "--no-publish" in argv  # D26: a run never publishes its prompts and outputs
    assert "client.json" in (tmp_path / "seen").read_text()  # the record existed when claude started
    assert json.loads((tmp_path / "record" / "client.json").read_text())["environment_kind"] == "sandbox"


def test_it_replaces_a_stale_record(tmp_path: Path) -> None:
    result, _ = _run(tmp_path, stale=True)
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "record" / "audit" / "tool-calls.jsonl").exists()


def test_it_passes_its_arguments_through_and_runs_one_case_at_a_time(tmp_path: Path) -> None:
    _, argv = _run(tmp_path, "--case", "config-fees-*", "--runs", "1")
    assert argv[-4:] == ["--case", "config-fees-*", "--runs", "1"]
    assert argv[argv.index("--concurrency") + 1] == "1"  # the cases share one record


def test_it_stops_when_the_record_cannot_be_built(tmp_path: Path) -> None:
    occupied = tmp_path / "record"
    occupied.mkdir()
    (occupied / "notes.txt").write_text("not an eval record")
    result, argv = _run(tmp_path)
    assert result.returncode != 0
    assert argv == []  # claude never ran
