"""Phase 4d: an operation that adds role security also queues the application's role cache clear rows.

The Admin UI writes one `CACHECLEARQUEUE` row per role (area 3, business object Role, the role id in `ADDITIONALID`)
when it saves an inspection type, and the application's service sends them to its servers about half a minute later;
that is what makes the new type show in the UI. The role procedure does not write them, so the engine does, after the
procedure and, for a void, from the roles read before the delete. The catalog here is a small one built for the test.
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
from fake_write_db import FakeWriteDb

TYPE_ID = str(uuid.UUID(int=0xA1))
USER = str(uuid.UUID(int=0xB2))
PROC = "SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE"
ROLE_IDS = [str(uuid.UUID(int=0x1000 + i)) for i in range(3)]

APPLY = """
IF EXISTS (SELECT 1 FROM PMPERMITTYPE WHERE PMPERMITTYPEID = @TypeId) THROW 52821, 'already exists', 1;
INSERT INTO PMPERMITTYPE (PMPERMITTYPEID, NAME, LASTCHANGEDBY) VALUES (@TypeId, @Name, @ChangedBy);
"""
ROLLBACK = """
DELETE FROM ROLERECORDTYPEXREF WHERE RECORDTYPEID = @TypeId AND MODULERECORDTYPEID = 4;
DELETE FROM PMPERMITTYPE WHERE PMPERMITTYPEID = @TypeId;
"""
IN_BOUNDS: dict[str, Any] = {
    "version": 3,
    "tables": [{"name": "PMPERMITTYPE", "operations": ["insert", "delete"]},
               {"name": "ROLERECORDTYPEXREF", "operations": ["delete"]},
               {"name": "CACHECLEARQUEUE", "operations": ["insert"]},
               {"name": "OBJECTCACHESTAGING", "operations": ["insert"]}],
    "procedures": [{"name": "USP_OBJECTCACHESTAGING_INSERT_BULK"}, {"name": PROC}],
    "ddl": [], "endpoints": []}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def manifest_entry(**changes: Any) -> dict[str, Any]:
    entry = {
        "id": "type-create", "version": 1, "kind": "inspection_type", "status": "draft", "description": "Test type.",
        "parameters": [{"name": "TypeId", "type": "guid", "description": "id"},
                       {"name": "ChangedBy", "type": "guid", "description": "author"},
                       {"name": "Name", "type": "text", "max_length": 50, "description": "name"}],
        "writes": [
            {"table": "PMPERMITTYPE", "operations": ["insert", "delete"], "key_column": "PMPERMITTYPEID",
             "key_param": "TypeId", "expect": {"fixed": 1}},
            {"table": "ROLERECORDTYPEXREF", "operations": ["delete"], "key_column": "RECORDTYPEID",
             "key_param": "TypeId", "expect": {"min": 1}, "procedure": PROC}],
        "ddl": [], "endpoints": [],
        "procedures": [{"name": PROC, "args": {"@MODULERECORDTYPEID": 4, "@RECORDTYPEID": "TypeId"}}],
        "role_cache_clear": {"record_type": "TypeId", "module_record_type": 4},
        "cache_classes": ["EnerGovBusiness.Inspections.ReadOnlyInspectionSecondaryData"],
        "apply": {"file": "sql/type.apply.sql", "sha256": sha(APPLY)},
        "rollback": {"file": "sql/type.rollback.sql", "sha256": sha(ROLLBACK), "refuses_when": ["a thing uses it"]}}
    entry.update(changes)
    return entry


def load_entry(tmp_path: Path, bounds: dict[str, Any] | None = None, **changes: Any) -> loader.Operation:
    root = tmp_path / "catalog"
    (root / "sql").mkdir(parents=True, exist_ok=True)
    (root / "sql" / "type.apply.sql").write_text(APPLY)
    (root / "sql" / "type.rollback.sql").write_text(ROLLBACK)
    (root / "manifest.json").write_text(json.dumps({"version": 1, "operations": [manifest_entry(**changes)]}))
    path = tmp_path / "in_bounds.yaml"
    path.write_text(yaml.safe_dump(bounds or IN_BOUNDS))
    return loader.load(root, path).get("type-create")


@pytest.fixture
def entry(tmp_path: Path) -> loader.Operation:
    return load_entry(tmp_path)


def values() -> dict[str, Any]:
    return {"TypeId": TYPE_ID, "ChangedBy": USER, "Name": "Final"}


def script_effect(db: FakeWriteDb, sql: str, params: tuple) -> None:
    if "DELETE FROM ROLERECORDTYPEXREF" in sql:
        db.tables["ROLERECORDTYPEXREF"] = [r for r in db.tables["ROLERECORDTYPEXREF"] if r["RECORDTYPEID"] != params[0]]
        db.tables["PMPERMITTYPE"] = [r for r in db.tables["PMPERMITTYPE"] if r["PMPERMITTYPEID"] != params[0]]
        return
    db.tables["PMPERMITTYPE"].append({"PMPERMITTYPEID": params[0], "NAME": params[2]})


def world(roles: list[str] | None = None) -> FakeWriteDb:
    roles = ROLE_IDS if roles is None else roles
    db = FakeWriteDb()
    db.tables["CACHECLEARQUEUE"] = []
    db.effect = script_effect

    def procedure(db: FakeWriteDb, text: str, params: tuple) -> None:
        for i, role in enumerate(roles):
            db.tables["ROLERECORDTYPEXREF"].append({"ROLERECORDTYPEXREFID": f"x{i}", "RECORDTYPEID": params[1],
                                                    "ROLEID": role, "MODULERECORDTYPEID": params[0]})

    db.on_procedure = procedure
    return db


def test_an_apply_queues_one_clear_row_per_role_after_the_procedure_and_before_the_cache(entry) -> None:
    db = world()
    out = engine.run(db, entry, values(), "apply", allow_draft_scripts=True, author=USER)
    assert out.committed, (out.refused, out.problems)
    assert db.log == ["xact_abort", "begin", "context", "script", "procedure", "roles_read", "cache_clear", "cache",
                      "context_clear", "commit"]
    assert sorted(r["ADDITIONALID"] for r in db.tables["CACHECLEARQUEUE"]) == sorted(ROLE_IDS)
    kinds = {(r["CREATEDBYBUSINESSOBJECT"], r["CACHECLEARAREAID"]) for r in db.tables["CACHECLEARQUEUE"]}
    assert kinds == {("Role", 3)}


def test_the_clear_rows_are_the_applications_own_utc_stamped_statement(entry) -> None:
    db = world()
    engine.run(db, entry, values(), "apply", allow_draft_scripts=True, author=USER)
    text = next(s for s in db.sql if s.startswith("INSERT INTO CACHECLEARQUEUE"))
    assert "GETDATE()" in text and "GETUTCDATE" not in text  # the application stamps local time
    assert "'Role'" in text and ", 3," in text and ROLE_IDS[0] not in text


def test_a_void_reads_the_roles_before_the_script_deletes_them_and_queues_the_same_rows(entry) -> None:
    db = world()
    assert engine.run(db, entry, values(), "apply", allow_draft_scripts=True, author=USER).committed
    db.tables["CACHECLEARQUEUE"].clear()
    db.log.clear()
    out = engine.run(db, entry, values(), "rollback", allow_draft_scripts=True, author=USER)
    assert out.committed, (out.refused, out.problems)
    assert db.log == ["xact_abort", "begin", "context", "roles_read", "script", "cache_clear", "cache",
                      "context_clear", "commit"]
    assert sorted(r["ADDITIONALID"] for r in db.tables["CACHECLEARQUEUE"]) == sorted(ROLE_IDS)
    assert db.tables["ROLERECORDTYPEXREF"] == []


def test_a_clear_row_count_that_is_not_the_role_count_rolls_back(entry) -> None:
    db = world()
    original = db.cursor
    skip = {"done": False}

    def cursor():
        cur = original()
        execute = cur.execute

        def run(sql, params=()):
            if "INSERT INTO CACHECLEARQUEUE" in sql and not skip["done"]:
                skip["done"] = True  # the statement adds nothing
                return
            execute(sql, params)

        cur.execute = run
        return cur

    db.cursor = cursor
    out = engine.run(db, entry, values(), "apply", allow_draft_scripts=True, author=USER)
    assert not out.committed and db.commits == 0 and db.count("PMPERMITTYPE") == 0
    assert any("CACHECLEARQUEUE" in p for p in out.problems), out.problems


def test_an_operation_without_the_setting_queues_no_clear_rows(tmp_path: Path) -> None:
    entry = load_entry(tmp_path)
    plain = load_entry(tmp_path / "plain", **{"role_cache_clear": None})
    db = world()
    assert engine.run(db, plain, values(), "apply", allow_draft_scripts=True, author=USER).committed
    assert db.tables["CACHECLEARQUEUE"] == [] and "cache_clear" not in db.log
    assert entry.role_cache_clear == {"record_type": "TypeId", "module_record_type": 4}
    assert plain.role_cache_clear is None


# --- the catalog's checks of the setting ------------------------------------------------------------------

def refused(tmp_path: Path, text: str, bounds: dict[str, Any] | None = None, **changes: Any) -> None:
    with pytest.raises(loader.CatalogError) as caught:
        load_entry(tmp_path, bounds, **changes)
    assert text.lower() in str(caught.value).lower(), str(caught.value)


def test_the_queue_table_must_be_on_the_in_bounds_list(tmp_path: Path) -> None:
    bounds = {**IN_BOUNDS, "tables": [t for t in IN_BOUNDS["tables"] if t["name"] != "CACHECLEARQUEUE"]}
    refused(tmp_path, "CACHECLEARQUEUE", bounds)


def test_the_queue_table_may_only_be_inserted_into(tmp_path: Path) -> None:
    delete_only = {"name": "CACHECLEARQUEUE", "operations": ["delete"]}
    bounds = {**IN_BOUNDS, "tables": [delete_only if t["name"] == "CACHECLEARQUEUE" else t
                                      for t in IN_BOUNDS["tables"]]}
    refused(tmp_path, "CACHECLEARQUEUE", bounds)


def test_the_record_type_must_be_a_declared_guid_parameter(tmp_path: Path) -> None:
    refused(tmp_path, "record_type", role_cache_clear={"record_type": "Name", "module_record_type": 4})
    refused(tmp_path, "record_type", role_cache_clear={"record_type": "Missing", "module_record_type": 4})


def test_the_setting_must_match_the_role_procedure_call(tmp_path: Path) -> None:
    refused(tmp_path, "role procedure", role_cache_clear={"record_type": "TypeId", "module_record_type": 1})
    refused(tmp_path, "role procedure", procedures=[])


def test_the_setting_takes_only_its_two_keys(tmp_path: Path) -> None:
    refused(tmp_path, "role_cache_clear", role_cache_clear={"record_type": "TypeId", "module_record_type": 4,
                                                            "area": 9})
    refused(tmp_path, "role_cache_clear", role_cache_clear="yes")
