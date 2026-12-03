"""The baseline export reads only what the schema notes prove, through the read-only seam, and round-trips."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pytest
from epl_delivery.baseline import export, load
from epl_delivery.baseline.build import build
from epl_delivery.db import allowlist
from epl_delivery.guard import sqllex
from test_build import CAPTURED, GUID, raw


def _tables(sql: str) -> set[str]:
    return {m.upper() for m in re.findall(r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)", sql, re.I)}


def test_every_read_passes_the_read_only_lexer_and_names_only_allowlisted_tables() -> None:
    tables = allowlist.load().tables
    for key, sql in {**export.READS, "release": export.RELEASE}.items():
        sqllex.check_read_only(sql)
        assert _tables(sql), key
        assert _tables(sql) <= set(tables), (key, _tables(sql) - set(tables))
        assert "LASTCHANGEDBY" not in sql.upper(), key
        assert not re.search(r"\b(order|default|key|values)\s*(,|\bFROM\b)", sql.replace(" AS ", " "), re.I), key


def test_every_read_alias_is_a_key_the_mapping_uses() -> None:
    wanted = {"statuses": {"id", "name"}, "fees": {"fee_template", "sort_order", "name", "setups"}}
    for key, aliases in wanted.items():
        found = set(re.findall(r"\bAS (\w+)", export.READS[key]))
        assert aliases <= found, key


class FakeSession:
    def __init__(self, data: dict[str, list[dict]], version: str = "2026.1.1.17") -> None:
        self.data, self.version, self.calls = data, version, []

    def fixed_read(self, sql: str, max_rows: int):
        self.calls.append(sql)
        if sql == export.RELEASE:
            return ["version", "changed"], [(self.version, None)]
        key = next(k for k, v in export.READS.items() if v == sql)
        rows = self.data[key]
        columns = list(rows[0]) if rows else []
        return columns, [tuple(r[c] for c in columns) for r in rows]


def test_extract_runs_every_read_and_returns_the_build() -> None:
    session = FakeSession(raw())
    version, rows = export.extract(session)
    assert version == "2026.1.1.17" and set(rows) == set(export.READS)
    assert len(session.calls) == len(export.READS) + 1


def test_an_unreadable_build_stops_the_export() -> None:
    with pytest.raises(export.ExportError):
        export.extract(FakeSession(raw(), version="not a build"))


def test_write_then_load_round_trips_and_a_new_build_does_not_replace_the_old(tmp_path: Path) -> None:
    built = build(raw(), environment="epl-baseline", build="2026.1.1.17", captured=CAPTURED)
    folder = export.write(built, tmp_path, environment="epl-baseline", build_version="2026.1.1.17", captured=CAPTURED)
    export.write(built, tmp_path, environment="epl-baseline", build_version="2026.2.0.3", captured=date(2027, 1, 5))
    assert load.builds(tmp_path) == ["2026.1.1.17", "2026.2.0.3"]
    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["build"] == "2026.1.1.17" and manifest["counts"]["permit_type"] == 2
    assert set(manifest["files"]) >= {"permit_type.json", "workflow.json", "skipped.json"}
    baseline = load.load("2026.1.1.17", tmp_path)
    assert len(baseline.items) == len(built.items)
    assert [i.id for i in baseline.find("permit_type", " fence ")] == ["pt-fence"]
    assert load.load(root=tmp_path).build == "2026.2.0.3"  # the latest build by default
    with pytest.raises(load.BaselineMissing):
        load.load("1.0", tmp_path)
    for path in folder.glob("*.json"):
        assert not GUID.search(path.read_text())


def test_loading_an_empty_root_says_to_export_first(tmp_path: Path) -> None:
    with pytest.raises(load.BaselineMissing, match="export"):
        load.load(root=tmp_path)


def test_only_a_baseline_sandbox_can_be_exported() -> None:
    class Env:
        purpose, system, kind, id = "build", "epl", "sandbox", "echo-sandbox"

    class Reg:
        def get(self, _):
            return Env()

    with pytest.raises(export.ExportError, match="baseline"):
        export.export("echo-sandbox", reg=Reg())
