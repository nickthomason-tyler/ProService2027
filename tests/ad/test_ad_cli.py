"""Phase 9: `epl ad generate` writes the A&D documents for a client record, prints the counts and the worklist.

It changes nothing in the record: it reads the profile, the draft spec and the maps, and writes only under the
output folder."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import sample_record
from epl_orchestrator import cli


def _run(*args: str) -> int:
    return cli.main(list(args))


@pytest.fixture
def record(tmp_path: Path) -> tuple[Path, Path]:
    return sample_record.build(tmp_path)


def _snapshot(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def test_generate_writes_the_documents_and_prints_counts_and_the_worklist(record, tmp_path, capsys) -> None:
    rec, out = record
    target = tmp_path / "docs"
    assert _run("ad", "generate", "--record", str(rec), "--out", str(target)) == 0
    printed = capsys.readouterr().out
    files = {p.name for p in target.glob("*.docx")}
    assert "discovery-report.docx" in files and "decision-log.docx" in files
    assert any(name.startswith("requirements-spec-") for name in files)
    report = json.loads((target / "report.json").read_text())
    totals = report["totals"]
    assert f"{totals['plain']} plain" in printed and f"{totals['tbd']} TBD" in printed
    assert f"{totals['verify']} verify" in printed and f"{totals['conflict']} conflict" in printed
    assert "worklist" in printed.lower() and report["worklist"][0]["item_id"] in printed


def test_generate_defaults_to_the_client_out_folder(record, capsys) -> None:
    rec, out = record
    assert _run("ad", "generate", "--record", str(rec)) == 0
    assert (rec.parent / "out" / "ad" / "documents" / "report.json").exists()


def test_generate_never_changes_the_record(record, tmp_path) -> None:
    rec, out = record
    before = _snapshot(rec)
    assert _run("ad", "generate", "--record", str(rec), "--out", str(tmp_path / "docs")) == 0
    assert _snapshot(rec) == before


def test_generate_names_what_is_missing_instead_of_a_traceback(tmp_path, capsys) -> None:
    assert _run("ad", "generate", "--record", str(tmp_path / "no-such-record")) == 2
    assert "record" in capsys.readouterr().err
