"""Phase 2: the human CLI. Approval exists only here, and only in an interactive terminal."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from epl_orchestrator import cli

FENCE = Path(__file__).resolve().parent / "fixtures" / "fence" / "items.json"


def _run(*args: str) -> int:
    return cli.main(list(args))


@pytest.fixture
def record(tmp_path: Path) -> Path:
    path = tmp_path / "record"
    assert _run("spec", "propose", "--record", str(path), "--file", str(FENCE)) == 0
    return path


def _confirm_everything(record: Path) -> None:
    for owner in ("tyler", "client"):
        assert _run("spec", "confirm", "--record", str(record), "--as", owner, "--by", "Test Person", "--all") == 0


def test_validate_passes_on_the_fence_spec(record: Path, capsys) -> None:
    # The fixture names no default permit status, so two draft setup-guide rules warn; a warning does not fail.
    assert _run("spec", "validate", "--record", str(record)) == 0
    out = capsys.readouterr().out
    assert "2 finding(s): 0 error(s), 2 warning(s)" in out
    assert "warning [setup_rule]" in out and "rule: permit-default-status-from-onboarding" in out


def test_validate_fails_with_findings(record: Path, capsys) -> None:
    path = record / "spec" / "draft" / "wc-fence-sample-residential.json"
    data = json.loads(path.read_text())
    data["attributes"]["workflow"] = "wf-missing"
    path.write_text(json.dumps(data))
    assert _run("spec", "validate", "--record", str(record)) == 1
    out = capsys.readouterr().out
    assert "wc-fence-sample-residential" in out and "attributes.workflow" in out


def test_approve_refuses_without_an_interactive_terminal(record: Path, monkeypatch, capsys) -> None:
    _confirm_everything(record)
    monkeypatch.setattr(cli, "_interactive", lambda: False)
    assert _run("spec", "approve", "--record", str(record), "--by", "Test Person") == 2
    assert "interactive terminal" in capsys.readouterr().err
    assert not (record / "spec" / "versions").exists()


def test_approve_needs_the_exact_phrase(record: Path, monkeypatch) -> None:
    _confirm_everything(record)
    monkeypatch.setattr(cli, "_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "yes")
    assert _run("spec", "approve", "--record", str(record), "--by", "Test Person") == 2
    assert not (record / "spec" / "versions").exists()


def test_approve_freezes_the_fence_spec_as_version_1(record: Path, monkeypatch, capsys) -> None:
    _confirm_everything(record)
    monkeypatch.setattr(cli, "_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "approve version 1")
    assert _run("spec", "approve", "--record", str(record), "--by", "Test Person") == 0
    manifest = json.loads((record / "spec" / "versions" / "1" / "manifest.json").read_text())
    assert manifest["version"] == 1 and manifest["item_count"] == 15
    assert "version 1" in capsys.readouterr().out


def test_approve_refuses_unconfirmed_items(record: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(cli, "_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "approve version 1")
    assert _run("spec", "approve", "--record", str(record), "--by", "Test Person") == 2
    assert "[approve]" in capsys.readouterr().err


def test_confirm_refuses_the_wrong_owner(record: Path, capsys) -> None:
    code = _run("spec", "confirm", "--record", str(record), "--as", "tyler", "--by", "Test Person", "it-final-fence")
    assert code == 2
    assert "[confirm]" in capsys.readouterr().err


def test_diff_names_the_changed_field(record: Path, monkeypatch, capsys) -> None:
    _confirm_everything(record)
    monkeypatch.setattr(cli, "_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "approve version 1")
    _run("spec", "approve", "--record", str(record), "--by", "Test Person")
    path = record / "spec" / "draft" / "it-final-fence.json"
    data = json.loads(path.read_text())
    data["status"] = "proposed"
    data["attributes"]["name"] = "Final Fence Check"
    path.write_text(json.dumps(data))
    capsys.readouterr()
    assert _run("spec", "diff", "--record", str(record), "--from", "1", "--to", "draft") == 0
    out = capsys.readouterr().out
    assert "it-final-fence" in out and "attributes.name" in out and "Final Fence Check" in out
