"""Phase 4b: the engine runs a listed procedure after the script and compares a table it writes by a minimum count.

A permit type gets its role security from `SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE`, which inserts one row per role,
so the count is the environment's, not the manifest's. The engine checks that the procedure added at least the
minimum, that every row it added is a row of this call's key, and that nothing else moved. The catalog here is a small
one built for the test; the real permit type operation is proven against the sandbox.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

import pytest
import yaml
from epl_delivery.catalog import loader
from epl_delivery.config import engine
from fake_write_db import FakeWriteDb, ScriptError

TYPE_ID = str(uuid.UUID(int=0xA1))
USER = str(uuid.UUID(int=0xB2))
ROLES = 14
PROC = "SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE"

APPLY = """
IF EXISTS (SELECT 1 FROM PMPERMITTYPE WHERE PMPERMITTYPEID = @PermitTypeId) THROW 52821, 'already exists', 1;
INSERT INTO PMPERMITTYPE (PMPERMITTYPEID, NAME, LASTCHANGEDBY) VALUES (@PermitTypeId, @Name, @ChangedBy);
"""
ROLLBACK = """
DELETE FROM ROLERECORDTYPEXREF WHERE RECORDTYPEID = @PermitTypeId;
DELETE FROM PMPERMITTYPE WHERE PMPERMITTYPEID = @PermitTypeId;
"""
IN_BOUNDS = {
    "version": 1,
    "tables": [{"name": "PMPERMITTYPE", "operations": ["insert", "delete"]},
               {"name": "ROLERECORDTYPEXREF", "operations": ["delete"]},
               {"name": "OBJECTCACHESTAGING", "operations": ["insert"]}],
    "procedures": [{"name": "USP_OBJECTCACHESTAGING_INSERT_BULK"}, {"name": PROC}],
    "ddl": [], "endpoints": []}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def entry(tmp_path: Path) -> loader.Operation:
    root = tmp_path / "catalog"
    (root / "sql").mkdir(parents=True)
    (root / "sql" / "type.apply.sql").write_text(APPLY)
    (root / "sql" / "type.rollback.sql").write_text(ROLLBACK)
    manifest = {"version": 1, "operations": [{
        "id": "type-create", "version": 1, "kind": "permit_type", "status": "draft", "description": "Test type.",
        "parameters": [{"name": "PermitTypeId", "type": "guid", "description": "id"},
                       {"name": "ChangedBy", "type": "guid", "description": "author"},
                       {"name": "Name", "type": "text", "max_length": 50, "description": "name"}],
        "writes": [
            {"table": "PMPERMITTYPE", "operations": ["insert", "delete"], "key_column": "PMPERMITTYPEID",
             "key_param": "PermitTypeId", "expect": {"fixed": 1}},
            {"table": "ROLERECORDTYPEXREF", "operations": ["delete"], "key_column": "RECORDTYPEID",
             "key_param": "PermitTypeId", "expect": {"min": 1}, "procedure": PROC}],
        "ddl": [], "endpoints": [],
        "procedures": [{"name": PROC, "args": {"@MODULERECORDTYPEID": 1, "@RECORDTYPEID": "PermitTypeId"}}],
        "cache_classes": ["EnerGovBusiness.PermitManagement.PermitTypeSecondaryData"],
        "apply": {"file": "sql/type.apply.sql", "sha256": sha(APPLY)},
        "rollback": {"file": "sql/type.rollback.sql", "sha256": sha(ROLLBACK), "refuses_when": ["a permit exists"]}}]}
    (root / "manifest.json").write_text(json.dumps(manifest))
    bounds = tmp_path / "in_bounds.yaml"
    bounds.write_text(yaml.safe_dump(IN_BOUNDS))
    return loader.load(root, bounds).get("type-create")


def values() -> dict[str, Any]:
    return {"PermitTypeId": TYPE_ID, "ChangedBy": USER, "Name": "Fence Permit"}


def script_effect(db: FakeWriteDb, sql: str, params: tuple) -> None:
    if "DELETE FROM ROLERECORDTYPEXREF" in sql:
        db.tables["ROLERECORDTYPEXREF"] = [r for r in db.tables["ROLERECORDTYPEXREF"] if r["RECORDTYPEID"] != params[0]]
        db.tables["PMPERMITTYPE"] = [r for r in db.tables["PMPERMITTYPE"] if r["PMPERMITTYPEID"] != params[0]]
        return
    db.tables["PMPERMITTYPE"].append({"PMPERMITTYPEID": params[0], "NAME": params[2]})


def add_roles(n: int, stray: int = 0):
    def procedure(db: FakeWriteDb, text: str, params: tuple) -> None:
        for i in range(n):
            db.tables["ROLERECORDTYPEXREF"].append({"ROLERECORDTYPEXREFID": f"r{i}", "RECORDTYPEID": params[1]})
        for i in range(stray):
            db.tables["ROLERECORDTYPEXREF"].append({"ROLERECORDTYPEXREFID": f"s{i}", "RECORDTYPEID": "another-type"})

    return procedure


def world(roles: int = ROLES, stray: int = 0) -> FakeWriteDb:
    db = FakeWriteDb()
    db.effect = script_effect
    db.on_procedure = add_roles(roles, stray)
    return db


def apply(db: FakeWriteDb, entry: loader.Operation) -> engine.Outcome:
    return engine.run(db, entry, values(), "apply", allow_draft_scripts=True, author=USER)


def test_the_procedure_runs_after_the_script_and_before_the_cache_with_bound_arguments(entry) -> None:
    db = world()
    out = apply(db, entry)
    assert out.committed, (out.refused, out.problems)
    assert db.log == ["xact_abort", "begin", "context", "script", "procedure", "cache", "context_clear", "commit"]
    ((text, params),) = db.procedure_calls
    assert text == f"EXEC dbo.{PROC} @MODULERECORDTYPEID = %s, @RECORDTYPEID = %s"
    assert params == (1, TYPE_ID) and TYPE_ID not in text


def test_rows_expected_takes_in_the_rows_the_procedure_added_once_they_are_proven(entry) -> None:
    out = apply(world(), entry)
    assert (out.rows_expected, out.rows_changed) == (1 + ROLES, 1 + ROLES)
    assert out.observed == {"PMPERMITTYPE": 1, "ROLERECORDTYPEXREF": ROLES}
    assert out.after["ROLERECORDTYPEXREF"]["count"] == ROLES


def test_a_procedure_that_adds_nothing_is_a_mismatch(entry) -> None:
    db = world(roles=0)
    out = apply(db, entry)
    assert not out.committed and db.commits == 0 and db.count("PMPERMITTYPE") == 0
    assert any("ROLERECORDTYPEXREF" in p and "at least 1" in p for p in out.problems), out.problems


def test_a_procedure_that_also_adds_rows_for_another_record_type_is_a_mismatch(entry) -> None:
    db = world(stray=1)
    out = apply(db, entry)
    assert not out.committed and db.commits == 0 and db.rollbacks == 1
    assert db.count("ROLERECORDTYPEXREF") == 0
    assert any("ROLERECORDTYPEXREF" in p for p in out.problems), out.problems


def test_a_procedure_error_rolls_back_the_script_too_and_shows_only_the_class(entry) -> None:
    db = world()

    def boom(db: FakeWriteDb, text: str, params: tuple) -> None:
        raise RuntimeError("Login failed for user 'svc' on db.example.com")

    db.on_procedure = boom
    out = apply(db, entry)
    assert not out.committed and db.count("PMPERMITTYPE") == 0 and not db.in_tran
    assert out.refused is not None and "RuntimeError" in out.refused and "svc" not in out.refused


def test_a_procedure_that_throws_a_guard_code_passes_its_message(entry) -> None:
    db = world()

    def guard(db: FakeWriteDb, text: str, params: tuple) -> None:
        raise ScriptError(52850, "no roles are defined")

    db.on_procedure = guard
    out = apply(db, entry)
    assert out.refused == "no roles are defined" and db.count("PMPERMITTYPE") == 0


def test_rollback_removes_the_type_and_every_role_row_and_runs_no_procedure(entry) -> None:
    db = world()
    assert apply(db, entry).committed
    db.procedure_calls.clear()
    db.log.clear()
    out = engine.run(db, entry, values(), "rollback", allow_draft_scripts=True, author=USER)
    assert out.committed, (out.refused, out.problems)
    assert "procedure" not in db.log and db.procedure_calls == []
    assert (db.count("PMPERMITTYPE"), db.count("ROLERECORDTYPEXREF")) == (0, 0)
    assert (out.rows_expected, out.rows_changed) == (1 + ROLES, 1 + ROLES)
    assert out.observed == {"PMPERMITTYPE": -1, "ROLERECORDTYPEXREF": -ROLES}


def test_a_rollback_that_leaves_a_role_row_behind_is_a_mismatch(entry) -> None:
    db = world()
    assert apply(db, entry).committed

    def leaves_one(db: FakeWriteDb, sql: str, params: tuple) -> None:
        script_effect(db, sql, params)
        db.tables["ROLERECORDTYPEXREF"].append({"ROLERECORDTYPEXREFID": "left", "RECORDTYPEID": TYPE_ID})

    db.effect = leaves_one
    out = engine.run(db, entry, values(), "rollback", allow_draft_scripts=True, author=USER)
    assert not out.committed and db.count("PMPERMITTYPE") == 1 and db.count("ROLERECORDTYPEXREF") == ROLES
    assert any("ROLERECORDTYPEXREF" in p for p in out.problems), out.problems


def test_a_rollback_that_also_deletes_a_row_of_another_record_type_is_a_mismatch(entry) -> None:
    db = world()
    assert apply(db, entry).committed
    db.tables["ROLERECORDTYPEXREF"].append({"ROLERECORDTYPEXREFID": "other", "RECORDTYPEID": "another-type"})

    def deletes_everything(db: FakeWriteDb, sql: str, params: tuple) -> None:
        script_effect(db, sql, params)
        db.tables["ROLERECORDTYPEXREF"] = []

    db.effect = deletes_everything
    out = engine.run(db, entry, values(), "rollback", allow_draft_scripts=True, author=USER)
    assert not out.committed and db.count("PMPERMITTYPE") == 1 and db.count("ROLERECORDTYPEXREF") == ROLES + 1
    assert any("ROLERECORDTYPEXREF" in p and "expected" in p for p in out.problems), out.problems


def test_an_apply_that_finds_role_rows_for_the_key_already_there_is_a_mismatch(entry) -> None:
    db = world()
    db.tables["ROLERECORDTYPEXREF"].append({"ROLERECORDTYPEXREFID": "pre", "RECORDTYPEID": TYPE_ID})
    out = apply(db, entry)
    assert not out.committed and any("existed before" in p for p in out.problems), out.problems
