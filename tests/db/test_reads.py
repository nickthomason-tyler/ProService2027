"""R1: the read path. Lexer first, allowlist and masks for ad hoc SELECTs, a per-session row budget, and
every read inside a transaction that is always rolled back."""

from __future__ import annotations

import datetime as dt
import decimal
import uuid

import pytest
from epl_delivery.db import reads
from epl_delivery.db.allowlist import Allowlist, Mask
from epl_delivery.db.reads import ReadRefused, ReadSession
from fake_db import FakeConnection

ALLOW = Allowlist(tables={"PMPERMITTYPE", "PMPERMITWORKCLASS", "CAFEE"},
                  never={"SETTINGS": "holds credentials in plain values", "USERS": "staff identities"},
                  masks=[Mask(table="*", column="LASTCHANGEDBY", reason="staff user id")])


def _session(conn: FakeConnection | None = None, budget: int = 50, allow: Allowlist = ALLOW) -> ReadSession:
    return ReadSession(conn or FakeConnection(), environment_id="echo-sandbox", allowlist=allow, row_budget=budget)


@pytest.mark.parametrize("sql", [
    "INSERT INTO PMPERMITTYPE (NAME) VALUES ('x')",
    "UPDATE PMPERMITTYPE SET NAME = 'x'",
    "DELETE FROM PMPERMITTYPE",
    "CREATE TABLE t (a int)",
    "ALTER TABLE CAFEE ADD x int",
    "DROP TABLE CAFEE",
    "SELECT 1; SELECT 2",
])
def test_writes_ddl_and_multi_statement_ad_hoc_input_never_reach_the_database(sql: str) -> None:
    conn = FakeConnection()
    with pytest.raises(ReadRefused):
        _session(conn).query(sql)
    assert conn.user_sql() == []


def test_a_select_runs_inside_a_transaction_that_is_rolled_back() -> None:
    conn = FakeConnection()
    conn.results["SELECT TOP 5 NAME FROM PMPERMITTYPE"] = [(["NAME"], [("Fence",), ("Pool",)])]
    out = _session(conn).query("SELECT TOP 5 NAME FROM PMPERMITTYPE")
    assert out["columns"] == ["NAME"] and out["rows"] == [["Fence"], ["Pool"]]
    sent = [s.upper() for s, _ in conn.executed]
    begin = next(i for i, s in enumerate(sent) if "BEGIN TRAN" in s)
    user = next(i for i, s in enumerate(sent) if s.startswith("SELECT TOP 5"))
    rollback = max(i for i, s in enumerate(sent) if "ROLLBACK" in s)
    assert begin < user < rollback
    assert conn.trancount == 0 and conn.rollbacks == 1


def test_the_transaction_is_rolled_back_when_the_query_fails() -> None:
    conn = FakeConnection()
    conn.fail_on = "FROM CAFEE"
    with pytest.raises(RuntimeError):
        _session(conn).query("SELECT NAME FROM CAFEE")
    assert conn.trancount == 0 and conn.rollbacks == 1


def test_a_transaction_that_did_not_open_stops_the_read() -> None:
    class NoTran(FakeConnection):
        def cursor(self):  # BEGIN TRAN is ignored by this connection
            cur = super().cursor()
            original = cur.execute

            def execute(sql, params=None):
                if "BEGIN TRAN" in sql.upper():
                    self.executed.append((sql, tuple(params or ())))
                    cur._load([])
                    return cur
                return original(sql, params)

            cur.execute = execute
            return cur

    conn = NoTran()
    with pytest.raises(ReadRefused, match="transaction"):
        _session(conn).query("SELECT NAME FROM PMPERMITTYPE")
    assert conn.user_sql() == []


@pytest.mark.parametrize("sql, name", [
    ("SELECT NAME, STRINGVALUE FROM SETTINGS", "SETTINGS"),
    ("SELECT p.NAME FROM PMPERMITTYPE p JOIN USERS u ON 1 = 1", "USERS"),
    ("SELECT * FROM PMPERMIT", "PMPERMIT"),
    ("SELECT x FROM (SELECT NAME AS x FROM SETTINGS) s", "SETTINGS"),
    ("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS", "COLUMNS"),
    ("SELECT name FROM sys.tables", "TABLES"),
])
def test_ad_hoc_selects_read_only_allowlisted_tables(sql: str, name: str) -> None:
    conn = FakeConnection()
    with pytest.raises(ReadRefused, match=name):
        _session(conn).query(sql)
    assert conn.user_sql() == []


def test_a_never_table_gives_its_reason() -> None:
    with pytest.raises(ReadRefused, match="credentials"):
        _session().query("SELECT NAME FROM SETTINGS")


def test_names_that_are_not_database_objects_pass() -> None:
    conn = FakeConnection()
    sql = "WITH t AS (SELECT NAME AS label FROM PMPERMITTYPE) SELECT label, COUNT(*) AS n FROM t GROUP BY label"
    _session(conn).query(sql)
    assert conn.user_sql() == [sql]


def test_masked_columns_are_replaced_by_source_table_and_column() -> None:
    conn = FakeConnection()
    sql = "SELECT NAME, LASTCHANGEDBY AS who FROM CAFEE"
    conn.results[sql] = [(["NAME", "who"], [("Base fee", "A1"), ("Plan review", "B2")])]
    conn.describe_rows = [(False, "NAME", "CAFEE", "NAME"), (False, "who", "CAFEE", "LASTCHANGEDBY")]
    out = _session(conn).query(sql)
    assert out["rows"] == [["Base fee", "<masked>"], ["Plan review", "<masked>"]]
    assert out["masked_columns"] == ["who"]


def test_a_masked_column_inside_an_expression_is_refused() -> None:
    conn = FakeConnection()
    sql = "SELECT UPPER(LASTCHANGEDBY) AS x FROM CAFEE"
    conn.describe_rows = [(False, "x", None, None)]
    with pytest.raises(ReadRefused, match="LASTCHANGEDBY"):
        _session(conn).query(sql)
    assert conn.user_sql() == []


def test_queries_without_a_masked_column_skip_the_describe_call() -> None:
    conn = FakeConnection()
    _session(conn).query("SELECT NAME FROM CAFEE")
    assert not any("describe_first_result_set" in s for s, _ in conn.executed)


def test_the_row_budget_is_per_session_not_per_call() -> None:
    conn = FakeConnection()
    conn.default_result = [(["n"], [(i,) for i in range(30)])]
    session = _session(conn, budget=50)
    first = session.query("SELECT NAME FROM PMPERMITTYPE", max_rows=100)
    assert (first["row_count"], first["truncated"], first["budget_remaining"]) == (30, False, 20)
    second = session.query("SELECT NAME FROM CAFEE", max_rows=100)
    assert (second["row_count"], second["truncated"], second["budget_remaining"]) == (20, True, 0)
    with pytest.raises(ReadRefused, match="budget"):
        session.query("SELECT NAME FROM PMPERMITWORKCLASS")


def test_max_rows_truncates_and_says_so() -> None:
    conn = FakeConnection()
    conn.default_result = [(["n"], [(i,) for i in range(10)])]
    out = _session(conn).query("SELECT NAME FROM CAFEE", max_rows=3)
    assert (out["row_count"], out["truncated"]) == (3, True)


def test_values_become_json_without_losing_meaning() -> None:
    conn = FakeConnection()
    when = dt.datetime(2026, 12, 2, 9, 30)
    conn.default_result = [(["a", "b", "c", "d", "e", "f"],
                            [(decimal.Decimal("75.00"), when, uuid.UUID(int=1), b"\x00\x01", None, True)])]
    row = _session(conn).query("SELECT NAME FROM CAFEE")["rows"][0]
    assert row == ["75.00", "2026-12-02T09:30:00", str(uuid.UUID(int=1)), "<binary, 2 bytes>", None, True]


def test_values_with_separators_and_newlines_survive() -> None:
    conn = FakeConnection()
    conn.default_result = [(["v"], [("a|b\nc\x1fd",)])]
    assert _session(conn).query("SELECT NAME FROM CAFEE")["rows"] == [["a|b\nc\x1fd"]]


def test_every_result_set_of_a_named_query_is_returned() -> None:
    conn = FakeConnection()
    conn.default_result = [(["a"], [(1,)]), (["b", "c"], [(2, 3), (4, 5)])]
    sets = _session(conn).run_named("SELECT 1 AS a; SELECT 2 AS b, 3 AS c", ())
    assert [s["columns"] for s in sets["result_sets"]] == [["a"], ["b", "c"]]
    assert sets["row_count"] == 3


def test_the_write_seam_runs_inside_the_same_rolled_back_transaction() -> None:
    # The live test (tests/live) uses this seam to push a write past the lexer and prove the sandbox is
    # unchanged afterwards. Here: the write is sent inside BEGIN TRAN and the transaction is rolled back.
    conn = FakeConnection()
    conn.writes_in_tran = []
    _session(conn)._run_rolled_back("UPDATE PMPERMITTYPE SET NAME = NAME", (), max_rows=1)
    assert conn.writes_in_tran == ["UPDATE PMPERMITTYPE SET NAME = NAME"]
    assert conn.trancount == 0 and conn.rollbacks == 1


def test_describe_returns_columns_and_whether_ad_hoc_reads_may_use_the_table() -> None:
    conn = FakeConnection()
    conn.columns["SETTINGS"] = [("NAME", "nvarchar", 200, "NO"), ("STRINGVALUE", "nvarchar", -1, "YES")]
    out = _session(conn).describe("SETTINGS")
    assert out["columns"][0] == {"name": "NAME", "type": "nvarchar", "max_length": 200, "nullable": False}
    assert out["ad_hoc_allowed"] is False and "credentials" in out["never_reason"]


@pytest.mark.parametrize("name", ["PMPERMITTYPE; DROP TABLE x", "dbo.PMPERMITTYPE", "", "a b"])
def test_describe_accepts_only_a_bare_table_name(name: str) -> None:
    with pytest.raises(ReadRefused):
        _session().describe(name)


def test_the_object_catalog_is_read_once_per_session() -> None:
    conn = FakeConnection()
    session = _session(conn)
    session.query("SELECT NAME FROM CAFEE")
    session.query("SELECT NAME FROM PMPERMITTYPE")
    assert sum("sys.all_objects" in s for s, _ in conn.executed) == 1


def test_bare_keywords_never_count_as_object_names() -> None:
    conn = FakeConnection()
    conn.object_names.append("ORDER")
    _session(conn).query("SELECT NAME FROM CAFEE ORDER BY NAME")
    assert len(conn.user_sql()) == 1


def test_a_bracketed_keyword_still_counts_as_a_table() -> None:
    conn = FakeConnection()
    conn.object_names.append("ORDER")
    with pytest.raises(ReadRefused, match="ORDER"):
        _session(conn).query("SELECT * FROM [ORDER]")


def test_read_refused_is_the_reason_type_for_lexer_refusals() -> None:
    assert issubclass(reads.ReadRefused, Exception)


def test_a_fixed_read_keeps_typed_values_passes_the_lexer_and_is_rolled_back() -> None:
    conn = FakeConnection()
    when = dt.datetime(2026, 12, 2, 9, 30)
    conn.default_result = [(["a", "b"], [(decimal.Decimal("75.00"), when)])]
    session = _session(conn, budget=1)
    columns, rows = session.fixed_read("SELECT a, b FROM LookupGNFee", max_rows=10)
    assert columns == ["a", "b"] and rows == [(decimal.Decimal("75.00"), when)]
    assert conn.trancount == 0 and conn.rollbacks == 1
    assert session.budget_remaining == 1  # fixed server reads write files, not model output


def test_a_fixed_read_still_refuses_a_write() -> None:
    conn = FakeConnection()
    with pytest.raises(ReadRefused):
        _session(conn).fixed_read("DELETE FROM LookupGNFee", max_rows=10)
    assert conn.user_sql() == []


def test_a_fixed_read_that_exceeds_its_row_cap_is_refused() -> None:
    conn = FakeConnection()
    conn.default_result = [(["n"], [(i,) for i in range(6)])]
    with pytest.raises(ReadRefused, match="5 rows"):
        _session(conn).fixed_read("SELECT n FROM LookupGNFee", max_rows=5)
