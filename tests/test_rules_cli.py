"""Phase 9 (D34 decision 4): `epl rules` lists the setup-guide rules; only a person, in an interactive terminal
with a typed phrase, reviews one."""

from __future__ import annotations

from pathlib import Path

import pytest
from epl_delivery.spec import setup_rules
from epl_orchestrator import cli, rules


def _run(*args: str) -> int:
    return cli.main(list(args))


@pytest.fixture
def status(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "review-status.yaml"
    monkeypatch.setenv(setup_rules.STATUS_ENV, str(path))
    return path


def test_list_shows_every_rule_with_status_and_how_it_is_checked(status: Path, capsys) -> None:
    assert _run("rules", "list") == 0
    out = capsys.readouterr().out
    assert out.count("\n") >= 22
    assert "permit-workclass-link-fees" in out and "PermitManagementSetupGuide-2025.docx" in out
    assert "draft" in out and "reviewed" not in out
    assert "not implemented" in out and "fees-adjustable-tier-required" in out


def test_review_refuses_without_an_interactive_terminal(status: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(rules, "_interactive", lambda: False)
    monkeypatch.setattr("builtins.input", lambda prompt="": pytest.fail("must not prompt"))
    assert _run("rules", "review", "--rule", "permit-workclass-link-fees", "--by", "Test Person") == 2
    assert "interactive terminal" in capsys.readouterr().err
    assert not status.exists()


def test_review_needs_the_typed_phrase(status: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(rules, "_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "yes")
    assert _run("rules", "review", "--rule", "permit-workclass-link-fees", "--by", "Test Person") == 2
    assert "phrase did not match" in capsys.readouterr().err
    assert not status.exists()


def test_review_records_who_and_when_and_list_then_shows_reviewed(status: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(rules, "_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "review permit-workclass-link-fees")
    assert _run("rules", "review", "--rule", "permit-workclass-link-fees", "--by", "Test Person") == 0
    rule = setup_rules.load_rules().by_id["permit-workclass-link-fees"]
    assert (rule.status, rule.reviewed_by) == ("reviewed", "Test Person") and rule.reviewed_on
    capsys.readouterr()
    assert _run("rules", "list") == 0
    assert "reviewed" in capsys.readouterr().out


def test_review_back_to_draft_and_refusals_exit_2(status: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(rules, "_interactive", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "review permit-workclass-link-fees")
    assert _run("rules", "review", "--rule", "permit-workclass-link-fees", "--by", "Test Person") == 0
    monkeypatch.setattr("builtins.input", lambda prompt="": "return permit-workclass-link-fees to draft")
    assert _run("rules", "review", "--rule", "permit-workclass-link-fees", "--by", "Test Person", "--draft") == 0
    assert setup_rules.load_rules().by_id["permit-workclass-link-fees"].status == "draft"
    capsys.readouterr()
    assert _run("rules", "review", "--rule", "fees-adjustable-tier-required", "--by", "Test Person") == 2
    assert "not implemented" in capsys.readouterr().err
    assert _run("rules", "review", "--rule", "nope", "--by", "Test Person") == 2
