"""Phase 8b: the one-time comparison treats formatting differences as equal and real differences as not."""

from __future__ import annotations

import sys
from pathlib import Path

from scripts.evidence import cityview_compare as cmp


def test_numbers_and_dates_compare_by_value() -> None:
    assert cmp.norm("75.0000") == cmp.norm("75") == cmp.norm("75.00")
    assert cmp.norm("2019-03-04 10:22:33.000") == cmp.norm("2019-03-04 10:22:33")
    assert cmp.norm("12.5") == cmp.norm("12.50")
    assert cmp.norm("BLD-RES") == "BLD-RES" and cmp.norm("0012") != cmp.norm("BLD")


def _write(folder: Path, body: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in cmp.FILES:
        (folder / name).write_text(body, encoding="utf-8-sig")


def test_folders_match_after_sorting_and_differ_on_a_changed_value(tmp_path: Path, monkeypatch, capsys) -> None:
    _write(tmp_path / "a", "Code,Count\nB,2.0\nA,1\n")
    _write(tmp_path / "o", "Code,Count\nA,1.0000\nB,2\n")
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path / "a"), str(tmp_path / "o")])
    assert cmp.main() == 0
    (tmp_path / "o" / "5_fee_catalog.csv").write_text("Code,Count\nA,1\nB,3\n", encoding="utf-8-sig")
    assert cmp.main() == 1
    out = capsys.readouterr().out
    assert "1 only in the adapter, 1 only in the original" in out and "B,3" not in out
