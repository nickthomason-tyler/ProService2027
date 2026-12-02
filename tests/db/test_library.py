"""R1: named library queries are hash-pinned, and their parameters are bound, never spliced into the text."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from epl_delivery.db import library
from epl_delivery.db.library import LibraryError

SQL = "SELECT NAME FROM PMPERMITTYPE WHERE NAME LIKE @NameLike ORDER BY NAME;\n"


def _library(tmp_path: Path, sql: str = SQL, **over: object) -> Path:
    (tmp_path / "permit-type-list.sql").write_text(sql)
    entry = {"id": "permit-type-list", "file": "permit-type-list.sql", "description": "Permit types by name.",
             "sha256": hashlib.sha256(sql.encode()).hexdigest(), "proven": ["PT-1"],
             "parameters": [{"name": "NameLike", "type": "string", "description": "LIKE pattern", "default": "%"}]}
    entry.update(over)
    (tmp_path / "manifest.json").write_text(json.dumps({"version": 1, "queries": [entry]}))
    return tmp_path


def test_a_pinned_query_binds_its_parameters(tmp_path: Path) -> None:
    query = library.load(_library(tmp_path)).get("permit-type-list")
    sql, values = query.bind({"NameLike": "F%"})
    assert sql.startswith("DECLARE @NameLike nvarchar(4000) = %s;\n")
    assert sql.endswith(SQL) and values == ("F%",)


def test_defaults_fill_missing_parameters(tmp_path: Path) -> None:
    assert library.load(_library(tmp_path)).get("permit-type-list").bind({})[1] == ("%",)


def test_a_file_that_no_longer_matches_its_hash_is_refused(tmp_path: Path) -> None:
    lib = library.load(_library(tmp_path))
    (tmp_path / "permit-type-list.sql").write_text(SQL + "UNION SELECT STRINGVALUE FROM SETTINGS;\n")
    with pytest.raises(LibraryError, match="hash"):
        lib.get("permit-type-list")


def test_an_unknown_query_id_is_refused(tmp_path: Path) -> None:
    with pytest.raises(LibraryError, match="no-such-query"):
        library.load(_library(tmp_path)).get("no-such-query")


@pytest.mark.parametrize("params, match", [
    ({"Other": "x"}, "Other"),
    ({"NameLike": 5}, "NameLike"),
])
def test_unknown_or_mistyped_parameters_are_refused(tmp_path: Path, params: dict, match: str) -> None:
    with pytest.raises(LibraryError, match=match):
        library.load(_library(tmp_path)).get("permit-type-list").bind(params)


def test_a_required_parameter_without_a_value_is_refused(tmp_path: Path) -> None:
    lib = _library(tmp_path, parameters=[{"name": "PermitType", "type": "string", "description": "Exact name"}])
    with pytest.raises(LibraryError, match="PermitType"):
        library.load(lib).get("permit-type-list").bind({})


def test_parameter_values_are_bound_so_quotes_cannot_escape(tmp_path: Path) -> None:
    query = library.load(_library(tmp_path)).get("permit-type-list")
    sql, values = query.bind({"NameLike": "x'; DELETE FROM CAFEE --"})
    assert "DELETE" not in sql and values == ("x'; DELETE FROM CAFEE --",)


@pytest.mark.parametrize("ptype, value, declared", [("int", 3, "int"), ("bool", True, "bit")])
def test_parameter_types_map_to_sql_types(tmp_path: Path, ptype: str, value: object, declared: str) -> None:
    lib = _library(tmp_path, parameters=[{"name": "P", "type": ptype, "description": "p"}])
    sql, values = library.load(lib).get("permit-type-list").bind({"P": value})
    assert sql.startswith(f"DECLARE @P {declared} = %s;") and values == (value,)


def test_a_percent_sign_in_the_query_text_is_escaped_when_parameters_are_bound(tmp_path: Path) -> None:
    # DB-API pyformat drivers read % as a placeholder when parameters are passed (D28).
    sql = "SELECT NAME FROM PMPERMITTYPE WHERE NAME LIKE N'%Fence%' AND NAME LIKE @NameLike;\n"
    bound, _ = library.load(_library(tmp_path, sql=sql)).get("permit-type-list").bind({})
    assert bound.endswith("LIKE N'%%Fence%%' AND NAME LIKE @NameLike;\n")


def test_a_query_without_parameters_is_sent_as_written(tmp_path: Path) -> None:
    sql = "SELECT NAME FROM PMPERMITTYPE WHERE NAME LIKE N'%Fence%';\n"
    bound, values = library.load(_library(tmp_path, sql=sql, parameters=[])).get("permit-type-list").bind({})
    assert (bound, values) == (sql, ())


def test_the_shipped_library_matches_its_manifest() -> None:
    lib = library.load()
    assert lib.queries, "the plugin ships at least one named query"
    for query_id in lib.queries:
        lib.get(query_id)  # raises if a file drifted from its pinned hash


def test_every_shipped_query_passes_the_read_only_lexer() -> None:
    from epl_delivery.guard import sqllex

    lib = library.load()
    for query_id in lib.queries:
        sqllex.check_read_only(lib.get(query_id).text)


def test_the_listing_describes_each_query_without_its_text() -> None:
    listing = library.load().listing()
    assert all({"id", "description", "parameters"} <= set(q) for q in listing)
    assert all("sha256" not in q and "text" not in q for q in listing)
