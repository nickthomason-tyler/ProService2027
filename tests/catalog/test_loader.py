"""Phase 4: the catalog manifest and loader (docs/design/epl-config.md section 3).

Every case builds a small catalog in a temp folder, with the in-bounds list it is checked against, and loads it.
The good catalog is the fee template operation in the shape the real one will have.
"""

from __future__ import annotations

import copy
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

import pytest
import yaml
from epl_delivery.catalog import loader

GUID_A = str(uuid.UUID(int=0xA1))
GUID_B = str(uuid.UUID(int=0xB2))
GUID_C = str(uuid.UUID(int=0xC3))
GUID_D = str(uuid.UUID(int=0xD4))

APPLY = """
IF NOT EXISTS (SELECT 1 FROM USERS WHERE SUSERGUID = @ChangedBy) THROW 52801, 'user not found', 1;
IF EXISTS (SELECT 1 FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId) THROW 52802, 'already exists', 1;
INSERT INTO CAFEETEMPLATE (CAFEETEMPLATEID, CAFEETEMPLATENAME, LASTCHANGEDBY) VALUES (@TemplateId, @Name, @ChangedBy);
INSERT INTO CACONDITIONGROUP (CACONDITIONGROUPID, ISORGROUP)
SELECT j.GroupId, 0 FROM OPENJSON(@Fees) WITH (GroupId char(36) '$.group_id') j;
INSERT INTO CAFEETEMPLATEFEE (CAFEETEMPLATEFEEID, CAFEETEMPLATEID, CAFEEID)
SELECT j.Id, @TemplateId, j.FeeId FROM OPENJSON(@Fees) WITH (Id char(36) '$.id', FeeId char(36) '$.fee_id') j;
"""
ROLLBACK = """
IF EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS WHERE CAFEETEMPLATEID = @TemplateId) THROW 52851, 'in use', 1;
DELETE FROM CAFEETEMPLATEFEE WHERE CAFEETEMPLATEID = @TemplateId;
DELETE FROM CACONDITIONGROUP WHERE CACONDITIONGROUPID IN
    (SELECT GroupId FROM OPENJSON(@Fees) WITH (GroupId char(36) '$.group_id'));
DELETE FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId;
"""

IN_BOUNDS: dict[str, Any] = {
    "version": 1,
    "tables": [
        {"name": "CAFEETEMPLATE", "operations": ["insert", "delete"]},
        {"name": "CACONDITIONGROUP", "operations": ["insert", "delete"]},
        {"name": "CAFEETEMPLATEFEE", "operations": ["insert", "delete"]},
        {"name": "PMPERMITTYPE", "operations": ["insert", "delete"]},
        {"name": "OBJECTCACHESTAGING", "operations": ["insert"]},
        {"name": "ROLERECORDTYPEXREF", "operations": ["delete"]},
    ],
    "procedures": [{"name": "USP_OBJECTCACHESTAGING_INSERT_BULK"},
                   {"name": "SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE"}],
    "ddl": [{"statement": "ALTER TABLE CUSTOMSAVERPERMITMANAGEMENT ADD <column> <type> NULL"},
            {"statement": "ALTER TABLE CUSTOMSAVERPERMITMANAGEMENT DROP COLUMN <column>"}],
    "endpoints": [{"call": "POST globalsetup/api/fees"}],
}


def entry_dict(apply_sha: str, rollback_sha: str) -> dict[str, Any]:
    return {
        "id": "fee-template-create", "version": 1, "kind": "fee_template", "status": "draft",
        "description": "Creates a fee template with its fees, one empty condition group per fee.",
        "parameters": [
            {"name": "TemplateId", "type": "guid", "description": "Id of the new template"},
            {"name": "ChangedBy", "type": "guid", "description": "Application user recorded as the author"},
            {"name": "Name", "type": "text", "max_length": 30, "description": "Template name"},
            {"name": "Fees", "type": "json", "description": "One object per template fee",
             "fields": {"id": "guid", "fee_id": "guid", "group_id": "guid"}},
        ],
        "writes": [
            {"table": "CAFEETEMPLATE", "operations": ["insert", "delete"], "key_column": "CAFEETEMPLATEID",
             "key_param": "TemplateId", "expect": {"fixed": 1}},
            {"table": "CACONDITIONGROUP", "operations": ["insert", "delete"], "key_column": "CACONDITIONGROUPID",
             "key_param": "Fees.group_id", "expect": {"per": "Fees"}},
            {"table": "CAFEETEMPLATEFEE", "operations": ["insert", "delete"], "key_column": "CAFEETEMPLATEFEEID",
             "key_param": "Fees.id", "expect": {"per": "Fees"}},
        ],
        "ddl": [], "procedures": [], "endpoints": [],
        "cache_classes": ["EnerGovBusiness.PermitManagement.PermitTypeSecondaryData"],
        "apply": {"file": "sql/fee-template-create.apply.sql", "sha256": apply_sha},
        "rollback": {"file": "sql/fee-template-create.rollback.sql", "sha256": rollback_sha,
                     "refuses_when": ["a work class uses the template"]},
    }


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def build(tmp_path: Path, mutate=None, apply_sql: str = APPLY, rollback_sql: str = ROLLBACK,
          in_bounds: dict[str, Any] | None = None) -> tuple[Path, Path]:
    root = tmp_path / "catalog"
    (root / "sql").mkdir(parents=True)
    (root / "sql" / "fee-template-create.apply.sql").write_text(apply_sql)
    (root / "sql" / "fee-template-create.rollback.sql").write_text(rollback_sql)
    entry = entry_dict(sha(APPLY), sha(ROLLBACK))
    if mutate:
        mutate(entry)
    (root / "manifest.json").write_text(json.dumps({"version": 1, "operations": [entry]}))
    bounds = tmp_path / "in_bounds_objects.yaml"
    bounds.write_text(yaml.safe_dump(in_bounds or IN_BOUNDS))
    return root, bounds


def load(tmp_path: Path, **kwargs: Any) -> loader.Catalog:
    root, bounds = build(tmp_path, **kwargs)
    return loader.load(root, bounds)


def refuses(tmp_path: Path, text: str, **kwargs: Any) -> None:
    with pytest.raises(loader.CatalogError) as caught:
        load(tmp_path, **kwargs)
    assert text.lower() in str(caught.value).lower(), str(caught.value)


# --- a good catalog --------------------------------------------------------------------------

def test_a_good_catalog_loads(tmp_path: Path) -> None:
    catalog = load(tmp_path)
    entry = catalog.get("fee-template-create")
    assert (entry.kind, entry.status, entry.version) == ("fee_template", "draft", 1)
    assert [p.name for p in entry.parameters] == ["TemplateId", "ChangedBy", "Name", "Fees"]
    assert catalog.version == 1 and catalog.in_bounds_version == 1


def test_listing_gives_an_agent_nothing_but_the_operation_and_its_inputs(tmp_path: Path) -> None:
    (row,) = load(tmp_path).listing()
    assert set(row) == {"id", "version", "kind", "status", "description", "parameters"}
    assert "sql" not in json.dumps(row).lower() or "sql" in row["description"].lower()


def test_an_unknown_operation_is_named(tmp_path: Path) -> None:
    with pytest.raises(loader.CatalogError, match="no catalog operation 'nope'"):
        load(tmp_path).get("nope")


# --- the file and its hash -------------------------------------------------------------------

def test_a_changed_apply_script_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "sha256", apply_sql=APPLY + "\n-- edited after review\n")


def test_a_changed_rollback_script_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "sha256", rollback_sql=ROLLBACK + "\n-- edited\n")


def test_a_missing_script_is_refused(tmp_path: Path) -> None:
    root, bounds = build(tmp_path)
    (root / "sql" / "fee-template-create.rollback.sql").unlink()
    with pytest.raises(loader.CatalogError, match="missing"):
        loader.load(root, bounds)


def test_a_script_path_outside_the_catalog_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "inside the catalog", mutate=lambda e: e["apply"].update(file="../../etc/passwd"))


def test_a_hash_that_is_not_a_hash_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "sha256", mutate=lambda e: e["apply"].update(sha256="abc"))


# --- the in-bounds list ----------------------------------------------------------------------

def _drop_table(bounds: dict[str, Any], name: str) -> dict[str, Any]:
    bounds = copy.deepcopy(bounds)
    bounds["tables"] = [t for t in bounds["tables"] if t["name"] != name]
    return bounds


def test_a_table_outside_the_in_bounds_list_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "CACONDITIONGROUP", in_bounds=_drop_table(IN_BOUNDS, "CACONDITIONGROUP"))


def test_an_operation_the_in_bounds_list_does_not_allow_is_refused(tmp_path: Path) -> None:
    bounds = copy.deepcopy(IN_BOUNDS)
    bounds["tables"][0]["operations"] = ["insert"]
    refuses(tmp_path, "delete", in_bounds=bounds)


def test_a_procedure_outside_the_in_bounds_list_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "SP_SOMETHING_ELSE", mutate=lambda e: e["procedures"].append(
        {"name": "SP_SOMETHING_ELSE", "args": {}}))


def test_an_in_bounds_procedure_is_accepted(tmp_path: Path) -> None:
    load(tmp_path, mutate=lambda e: e["procedures"].append(
        {"name": "SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE", "args": {"@RECORDTYPEID": "TemplateId"}}))


def test_a_ddl_step_on_a_table_outside_the_list_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "PMPERMITTYPE", mutate=lambda e: e["ddl"].append(
        {"kind": "add_column", "table": "PMPERMITTYPE", "column_param": "Name", "type": "int"}))


def test_a_ddl_step_on_an_in_bounds_table_is_accepted(tmp_path: Path) -> None:
    load(tmp_path, mutate=lambda e: e["ddl"].append(
        {"kind": "add_column", "table": "CUSTOMSAVERPERMITMANAGEMENT", "column_param": "Name", "type": "int"}))


def test_a_ddl_column_type_that_is_not_proven_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "type", mutate=lambda e: e["ddl"].append(
        {"kind": "add_column", "table": "CUSTOMSAVERPERMITMANAGEMENT", "column_param": "Name",
         "type": "varbinary(max)"}))


def test_an_endpoint_outside_the_list_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "DELETE globalsetup/api/fees", mutate=lambda e: e["endpoints"].append(
        {"call": "DELETE globalsetup/api/fees", "payload": "payloads/x.json"}))


def test_cache_classes_need_the_cache_procedure_on_the_list(tmp_path: Path) -> None:
    bounds = copy.deepcopy(IN_BOUNDS)
    bounds["procedures"] = [{"name": "SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE"}]
    refuses(tmp_path, "USP_OBJECTCACHESTAGING_INSERT_BULK", in_bounds=bounds)


# --- what the script touches must be what the entry declares ---------------------------------

def test_a_script_that_writes_an_undeclared_table_is_refused(tmp_path: Path) -> None:
    extra = "\nINSERT INTO PMPERMITTYPE (PMPERMITTYPEID) VALUES (@TemplateId);"
    refuses(tmp_path, "PMPERMITTYPE", apply_sql=APPLY + extra)


def test_a_declared_table_the_scripts_never_write_is_refused(tmp_path: Path) -> None:
    def add(e: dict[str, Any]) -> None:
        e["writes"].append({"table": "PMPERMITTYPE", "operations": ["insert", "delete"], "key_column": "PMPERMITTYPEID",
                            "key_param": "TemplateId", "expect": {"fixed": 1}})

    refuses(tmp_path, "never writes", mutate=add)


def test_a_declared_operation_the_scripts_never_use_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "never", mutate=lambda e: e["writes"][0].update(operations=["insert", "delete", "update"]),
            in_bounds={**IN_BOUNDS, "tables": [{"name": "CAFEETEMPLATE", "operations": ["insert", "delete", "update"]},
                                               *IN_BOUNDS["tables"][1:]]})


def test_a_script_with_a_commit_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "COMMIT", apply_sql=APPLY + "\nCOMMIT;")


def test_a_script_with_an_exec_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "EXEC", rollback_sql=ROLLBACK + "\nEXEC dbo.USP_OBJECTCACHESTAGING_INSERT_BULK @NAMES = @n;")


def test_a_script_that_uses_an_undeclared_parameter_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "@Other", apply_sql=APPLY + "\nIF @Other IS NULL THROW 50000, 'x', 1;")


def test_a_declared_parameter_no_script_uses_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "Unused", mutate=lambda e: e["parameters"].append(
        {"name": "Unused", "type": "int", "description": "x"}))


def test_a_key_parameter_must_exist(tmp_path: Path) -> None:
    refuses(tmp_path, "key_param", mutate=lambda e: e["writes"][0].update(key_param="Missing"))


def test_a_json_key_field_must_exist(tmp_path: Path) -> None:
    refuses(tmp_path, "key_param", mutate=lambda e: e["writes"][1].update(key_param="Fees.nope"))


# --- the entry itself ------------------------------------------------------------------------

def test_a_reviewed_entry_needs_a_reviewer_and_a_date(tmp_path: Path) -> None:
    refuses(tmp_path, "reviewer", mutate=lambda e: e.update(status="reviewed"))


def test_a_reviewed_entry_with_a_reviewer_loads(tmp_path: Path) -> None:
    catalog = load(tmp_path, mutate=lambda e: e.update(status="reviewed", reviewer="Nick", reviewed_at="2026-12-04"))
    assert catalog.get("fee-template-create").status == "reviewed"


def test_an_unknown_status_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "status", mutate=lambda e: e.update(status="approved"))


@pytest.mark.parametrize("bad", ["Fee Template", "fee_template", "-x", "x" * 65, ""])
def test_a_bad_id_is_refused(tmp_path: Path, bad: str) -> None:
    refuses(tmp_path, "id", mutate=lambda e: e.update(id=bad))


def test_a_duplicate_id_is_refused(tmp_path: Path) -> None:
    root, bounds = build(tmp_path)
    data = json.loads((root / "manifest.json").read_text())
    data["operations"].append(copy.deepcopy(data["operations"][0]))
    (root / "manifest.json").write_text(json.dumps(data))
    with pytest.raises(loader.CatalogError, match="duplicate"):
        loader.load(root, bounds)


def test_every_problem_is_listed_not_only_the_first(tmp_path: Path) -> None:
    with pytest.raises(loader.CatalogError) as caught:
        load(tmp_path, apply_sql=APPLY + "\nCOMMIT;", mutate=lambda e: e.update(status="reviewed"))
    text = str(caught.value)
    assert "COMMIT" in text and "reviewer" in text


# --- where it may run ------------------------------------------------------------------------

def test_a_draft_runs_only_where_the_environment_allows_drafts(tmp_path: Path) -> None:
    entry = load(tmp_path).get("fee-template-create")
    entry.check_runnable(allow_draft_scripts=True)
    with pytest.raises(loader.CatalogError, match="draft"):
        entry.check_runnable(allow_draft_scripts=False)


def test_a_reviewed_entry_runs_anywhere(tmp_path: Path) -> None:
    entry = load(tmp_path, mutate=lambda e: e.update(status="reviewed", reviewer="Nick", reviewed_at="2026-12-04")
                 ).get("fee-template-create")
    entry.check_runnable(allow_draft_scripts=False)


def test_the_script_is_rechecked_against_its_hash_each_time_it_is_read(tmp_path: Path) -> None:
    root, bounds = build(tmp_path)
    entry = loader.load(root, bounds).get("fee-template-create")
    assert entry.apply_text().startswith("\nIF NOT EXISTS")
    (root / "sql" / "fee-template-create.apply.sql").write_text(APPLY + "\n-- tampered after load\n")
    with pytest.raises(loader.CatalogError, match="sha256"):
        entry.apply_text()


# --- binding values --------------------------------------------------------------------------

VALUES = {"TemplateId": GUID_A, "ChangedBy": GUID_B, "Name": "Fence Permit",
          "Fees": [{"id": GUID_C, "fee_id": GUID_D, "group_id": GUID_A},
                   {"id": GUID_D, "fee_id": GUID_C, "group_id": GUID_B}]}


def test_values_are_bound_never_spliced(tmp_path: Path) -> None:
    sql, bound = load(tmp_path).get("fee-template-create").bind(VALUES, "apply")
    assert sql.startswith("DECLARE @TemplateId char(36) = %s;\nDECLARE @ChangedBy char(36) = %s;\n"
                          "DECLARE @Name nvarchar(30) = %s;\nDECLARE @Fees nvarchar(max) = %s;\n")
    assert bound[:3] == (GUID_A, GUID_B, "Fence Permit")
    assert json.loads(bound[3]) == VALUES["Fees"]
    assert "Fence Permit" not in sql and GUID_A not in sql


def test_a_percent_in_the_script_is_doubled_for_the_driver(tmp_path: Path) -> None:
    text = APPLY + "\nIF @Name LIKE 'a%' THROW 50000, 'x', 1;"
    root, bounds = build(tmp_path)
    (root / "sql" / "fee-template-create.apply.sql").write_text(text)
    data = json.loads((root / "manifest.json").read_text())
    data["operations"][0]["apply"]["sha256"] = sha(text)
    (root / "manifest.json").write_text(json.dumps(data))
    sql, _ = loader.load(root, bounds).get("fee-template-create").bind(VALUES, "apply")
    assert "LIKE 'a%%'" in sql


@pytest.mark.parametrize(("change", "text"), [
    ({"TemplateId": "not-a-guid"}, "TemplateId"),
    ({"TemplateId": GUID_A.upper().replace("1", "G")}, "TemplateId"),
    ({"Name": "x" * 31}, "Name"),
    ({"Name": 5}, "Name"),
    ({"Fees": "not a list"}, "Fees"),
    ({"Fees": [{"id": GUID_A}]}, "fee_id"),
    ({"Fees": [{"id": GUID_A, "fee_id": GUID_B, "group_id": GUID_C, "extra": 1}]}, "extra"),
    ({"Fees": [{"id": "x", "fee_id": GUID_B, "group_id": GUID_C}]}, "id"),
    ({"Fees": []}, "Fees"),
])
def test_bad_values_are_refused(tmp_path: Path, change: dict[str, Any], text: str) -> None:
    with pytest.raises(loader.CatalogError) as caught:
        load(tmp_path).get("fee-template-create").bind({**VALUES, **change}, "apply")
    assert text in str(caught.value)


def test_a_missing_or_unknown_value_is_refused(tmp_path: Path) -> None:
    entry = load(tmp_path).get("fee-template-create")
    with pytest.raises(loader.CatalogError, match="needs a value for Name"):
        entry.bind({k: v for k, v in VALUES.items() if k != "Name"}, "apply")
    with pytest.raises(loader.CatalogError, match="no parameter Surprise"):
        entry.bind({**VALUES, "Surprise": 1}, "apply")


def test_apply_and_rollback_bind_the_same_values(tmp_path: Path) -> None:
    entry = load(tmp_path).get("fee-template-create")
    assert entry.bind(VALUES, "rollback")[1] == entry.bind(VALUES, "apply")[1]
    assert "DELETE FROM CAFEETEMPLATE" in entry.bind(VALUES, "rollback")[0]


# --- expected changes ------------------------------------------------------------------------

def test_expected_row_changes_follow_the_values(tmp_path: Path) -> None:
    entry = load(tmp_path).get("fee-template-create")
    assert entry.expected_changes(VALUES, "apply") == {"CAFEETEMPLATE": 1, "CACONDITIONGROUP": 2, "CAFEETEMPLATEFEE": 2}
    assert entry.expected_changes(VALUES, "rollback") == {"CAFEETEMPLATE": -1, "CACONDITIONGROUP": -2,
                                                           "CAFEETEMPLATEFEE": -2}
    assert entry.rows_expected(VALUES) == 5


def test_key_values_name_the_rows_a_snapshot_reads(tmp_path: Path) -> None:
    keys = load(tmp_path).get("fee-template-create").key_values(VALUES)
    assert keys == {"CAFEETEMPLATE": ("CAFEETEMPLATEID", [GUID_A]),
                    "CACONDITIONGROUP": ("CACONDITIONGROUPID", [GUID_A, GUID_B]),
                    "CAFEETEMPLATEFEE": ("CAFEETEMPLATEFEEID", [GUID_C, GUID_D])}


def test_a_script_that_inserts_and_deletes_the_same_table_has_no_expected_change(tmp_path: Path) -> None:
    refuses(tmp_path, "both inserts into and deletes from",
            apply_sql=APPLY + "\nDELETE FROM CAFEETEMPLATEFEE WHERE CAFEETEMPLATEID = @TemplateId;")


# --- cache classes ---------------------------------------------------------------------------

def test_a_cache_class_may_carry_a_guid_parameter_in_brackets(tmp_path: Path) -> None:
    entry = load(tmp_path, mutate=lambda e: e["cache_classes"].append(
        "EnerGovBusiness.Cashier.WorkflowCAFeeTemplate [{TemplateId}]")).get("fee-template-create")
    assert entry.cache_names(VALUES) == [
        "EnerGovBusiness.PermitManagement.PermitTypeSecondaryData",
        f"EnerGovBusiness.Cashier.WorkflowCAFeeTemplate [{GUID_A}]"]


@pytest.mark.parametrize("name", ["X.Y [{Missing}]", "X.Y [{Name}]", "X.Y [{Fees}]", "X.Y [{TemplateId}",
                                  "X.Y {TemplateId}", "X.Y [{TemplateId}] extra", "x y", ""])
def test_a_cache_class_placeholder_must_name_a_declared_guid_parameter(tmp_path: Path, name: str) -> None:
    refuses(tmp_path, "cache_classes", mutate=lambda e: e["cache_classes"].append(name))


def test_cache_names_without_placeholders_are_returned_as_written(tmp_path: Path) -> None:
    assert load(tmp_path).get("fee-template-create").cache_names(VALUES) == [
        "EnerGovBusiness.PermitManagement.PermitTypeSecondaryData"]


# --- procedures that write a table, and counts that are not fixed (Phase 4b) ---------------------------------------

ROLE_PROC = {"name": "SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE",
             "args": {"@MODULERECORDTYPEID": 1, "@RECORDTYPEID": "TemplateId"}}
ROLE_WRITE = {"table": "ROLERECORDTYPEXREF", "operations": ["delete"], "key_column": "RECORDTYPEID",
              "key_param": "TemplateId", "expect": {"min": 1}, "procedure": "SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE"}
ROLE_DELETE = "\nDELETE FROM ROLERECORDTYPEXREF WHERE RECORDTYPEID = @TemplateId;"


def _with_role_security(e: dict[str, Any]) -> None:
    e["procedures"].append(copy.deepcopy(ROLE_PROC))
    e["writes"].append(copy.deepcopy(ROLE_WRITE))


def _roles(tmp_path: Path, mutate=None, **kwargs: Any) -> loader.Operation:
    def both(e: dict[str, Any]) -> None:
        _with_role_security(e)
        if mutate:
            mutate(e)

    root, bounds = build(tmp_path, mutate=both, rollback_sql=ROLLBACK + ROLE_DELETE, **kwargs)
    # the pinned hash must be that of the rollback text with the extra delete
    manifest = json.loads((root / "manifest.json").read_text())
    manifest["operations"][0]["rollback"]["sha256"] = sha(ROLLBACK + ROLE_DELETE)
    (root / "manifest.json").write_text(json.dumps(manifest))
    return loader.load(root, bounds).get("fee-template-create")


def test_a_table_written_by_a_listed_procedure_with_a_minimum_count_loads(tmp_path: Path) -> None:
    entry = _roles(tmp_path)
    (role,) = [w for w in entry.writes if w.table == "ROLERECORDTYPEXREF"]
    assert (role.minimum, role.procedure) == (1, "SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE")
    assert entry.procedures[0]["args"] == {"@MODULERECORDTYPEID": 1, "@RECORDTYPEID": "TemplateId"}


def test_the_expected_change_of_a_procedure_table_is_its_minimum_in_the_sign_of_the_direction(tmp_path: Path) -> None:
    entry = _roles(tmp_path)
    values = {"TemplateId": GUID_A, "ChangedBy": GUID_B, "Name": "N",
              "Fees": [{"id": GUID_C, "fee_id": GUID_D, "group_id": GUID_A}]}
    assert entry.expected_changes(values, "apply")["ROLERECORDTYPEXREF"] == 1
    assert entry.expected_changes(values, "rollback")["ROLERECORDTYPEXREF"] == -1
    assert entry.rows_expected(values) == 4


def test_a_procedure_named_by_a_write_must_be_one_the_entry_lists(tmp_path: Path) -> None:
    def drop(e: dict[str, Any]) -> None:
        e["procedures"].clear()

    with pytest.raises(loader.CatalogError, match="not listed"):
        _roles(tmp_path, mutate=drop)


def test_a_minimum_cannot_be_combined_with_a_fixed_or_per_count(tmp_path: Path) -> None:
    def both(e: dict[str, Any]) -> None:
        e["writes"][-1]["expect"] = {"min": 1, "fixed": 1}

    with pytest.raises(loader.CatalogError, match="min"):
        _roles(tmp_path, mutate=both)


@pytest.mark.parametrize("bad", [-1, True, "1", 1.5])
def test_a_minimum_must_be_a_whole_number_from_zero(tmp_path: Path, bad: Any) -> None:
    def set_min(e: dict[str, Any]) -> None:
        e["writes"][-1]["expect"] = {"min": bad}

    with pytest.raises(loader.CatalogError, match="min"):
        _roles(tmp_path, mutate=set_min)


def test_a_procedure_on_a_write_needs_a_minimum_count(tmp_path: Path) -> None:
    def fixed(e: dict[str, Any]) -> None:
        e["writes"][-1]["expect"] = {"fixed": 14}

    with pytest.raises(loader.CatalogError, match="needs expect.min"):
        _roles(tmp_path, mutate=fixed)


def test_a_procedure_argument_must_be_a_constant_whole_number_or_a_declared_parameter(tmp_path: Path) -> None:
    def bad(e: dict[str, Any]) -> None:
        e["procedures"][-1]["args"]["@RECORDTYPEID"] = "NoSuchParameter"

    with pytest.raises(loader.CatalogError, match="declared parameter"):
        _roles(tmp_path, mutate=bad)


@pytest.mark.parametrize("name", ["RECORDTYPEID", "@A; DROP TABLE X", "@1x", "@"])
def test_a_procedure_argument_name_must_be_a_plain_variable_name(tmp_path: Path, name: str) -> None:
    def bad(e: dict[str, Any]) -> None:
        e["procedures"][-1]["args"] = {name: "TemplateId"}

    with pytest.raises(loader.CatalogError, match="argument name"):
        _roles(tmp_path, mutate=bad)


# --- DDL for a list of columns (custom field storage) ----------------------------------------------

COLUMNS = {"name": "Columns", "type": "json", "description": "Storage columns to add",
           "fields": {"name": "text", "type": "text"}}
PER_STEPS = [{"kind": "add_column", "table": "CUSTOMSAVERPERMITMANAGEMENT", "per": "Columns",
              "column_field": "name", "type_field": "type"},
             {"kind": "drop_column", "table": "CUSTOMSAVERPERMITMANAGEMENT", "per": "Columns",
              "column_field": "name"}]


def with_columns(entry: dict[str, Any], steps: list[dict[str, Any]] | None = None) -> None:
    entry["parameters"].append(copy.deepcopy(COLUMNS))
    entry["ddl"].extend(copy.deepcopy(PER_STEPS if steps is None else steps))


def entry_with_columns(tmp_path: Path) -> loader.Operation:
    return load(tmp_path, mutate=with_columns).get("fee-template-create")


def column_values(*columns: tuple[str, str]) -> dict[str, Any]:
    return {"TemplateId": GUID_A, "ChangedBy": GUID_B, "Name": "T",
            "Fees": [{"id": GUID_C, "fee_id": GUID_D, "group_id": GUID_A}],
            "Columns": [{"name": n, "type": t} for n, t in columns]}


def test_a_ddl_step_over_a_list_of_columns_is_accepted(tmp_path: Path) -> None:
    entry_with_columns(tmp_path)


def test_a_ddl_step_over_a_list_that_is_not_a_json_parameter_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "json parameter", mutate=lambda e: with_columns(e, [
        {"kind": "add_column", "table": "CUSTOMSAVERPERMITMANAGEMENT", "per": "Name", "column_field": "name",
         "type_field": "type"}]))


def test_a_ddl_step_naming_a_field_the_list_lacks_is_refused(tmp_path: Path) -> None:
    refuses(tmp_path, "type_field", mutate=lambda e: with_columns(e, [
        {"kind": "add_column", "table": "CUSTOMSAVERPERMITMANAGEMENT", "per": "Columns", "column_field": "name",
         "type_field": "kind"}]))


def test_the_steps_to_run_follow_the_direction(tmp_path: Path) -> None:
    entry = entry_with_columns(tmp_path)
    values = column_values(("HeightFence", "int"), ("MaterialFence", "nvarchar(36)"))
    assert entry.ddl_steps(values, "apply") == [
        loader.DdlStep("add_column", "CUSTOMSAVERPERMITMANAGEMENT", "HeightFence", "int"),
        loader.DdlStep("add_column", "CUSTOMSAVERPERMITMANAGEMENT", "MaterialFence", "nvarchar(36)")]
    assert entry.ddl_steps(values, "rollback") == [
        loader.DdlStep("drop_column", "CUSTOMSAVERPERMITMANAGEMENT", "HeightFence", None),
        loader.DdlStep("drop_column", "CUSTOMSAVERPERMITMANAGEMENT", "MaterialFence", None)]


@pytest.mark.parametrize("name", ["x]; DROP TABLE USERS; --", "1Height", "has space", "", "a" * 65, "Height_Fence"])
def test_a_column_name_that_is_not_a_plain_name_is_refused_when_the_values_are_bound(tmp_path: Path, name: str) -> None:
    entry = entry_with_columns(tmp_path)
    with pytest.raises(loader.CatalogError, match="column name"):
        entry.ddl_steps(column_values((name, "int")), "apply")


@pytest.mark.parametrize("kind", ["varchar(max)", "int; DROP TABLE USERS", "nvarchar(0)", "datetime",
                                  "nvarchar(36) NOT NULL"])
def test_a_column_type_that_is_not_proven_is_refused_when_the_values_are_bound(tmp_path: Path, kind: str) -> None:
    entry = entry_with_columns(tmp_path)
    with pytest.raises(loader.CatalogError, match="column type"):
        entry.ddl_steps(column_values(("Height", kind)), "apply")


def test_the_same_column_twice_in_one_call_is_refused(tmp_path: Path) -> None:
    entry = entry_with_columns(tmp_path)
    with pytest.raises(loader.CatalogError, match="more than once"):
        entry.ddl_steps(column_values(("Height", "int"), ("height", "int")), "apply")


def test_an_entry_with_no_ddl_has_no_steps(tmp_path: Path) -> None:
    entry = load(tmp_path).get("fee-template-create")
    values = {"TemplateId": GUID_A, "ChangedBy": GUID_B, "Name": "T",
              "Fees": [{"id": GUID_C, "fee_id": GUID_D, "group_id": GUID_A}]}
    assert entry.ddl_steps(values, "apply") == [] and entry.ddl_steps(values, "rollback") == []


# --- an optional list may be empty -----------------------------------------------------------

def make_fees_optional(entry: dict[str, Any]) -> None:
    next(p for p in entry["parameters"] if p["name"] == "Fees")["optional"] = True


def test_an_optional_json_parameter_may_be_an_empty_list(tmp_path: Path) -> None:
    entry = load(tmp_path, mutate=make_fees_optional).get("fee-template-create")
    sql, bound = entry.bind({**VALUES, "Fees": []}, "apply")
    assert json.loads(bound[3]) == []
    assert entry.expected_changes({**VALUES, "Fees": []}, "apply") == {
        "CAFEETEMPLATE": 1, "CACONDITIONGROUP": 0, "CAFEETEMPLATEFEE": 0}
    assert entry.key_values({**VALUES, "Fees": []})["CAFEETEMPLATEFEE"] == ("CAFEETEMPLATEFEEID", [])


def test_an_optional_list_still_has_to_be_a_list_of_the_declared_objects(tmp_path: Path) -> None:
    entry = load(tmp_path, mutate=make_fees_optional).get("fee-template-create")
    with pytest.raises(loader.CatalogError, match="Fees"):
        entry.bind({**VALUES, "Fees": "none"}, "apply")
    with pytest.raises(loader.CatalogError, match="fee_id"):
        entry.bind({**VALUES, "Fees": [{"id": GUID_A}]}, "apply")


def test_a_list_that_is_not_marked_optional_stays_non_empty(tmp_path: Path) -> None:
    with pytest.raises(loader.CatalogError, match="Fees"):
        load(tmp_path).get("fee-template-create").bind({**VALUES, "Fees": []}, "apply")


def test_optional_must_be_true_or_false(tmp_path: Path) -> None:
    refuses(tmp_path, "optional", mutate=lambda e: next(
        p for p in e["parameters"] if p["name"] == "Fees").update(optional="yes"))
