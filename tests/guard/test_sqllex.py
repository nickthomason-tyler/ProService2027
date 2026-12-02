"""R1: the read-only SQL lexer (epl_delivery.guard.sqllex).

The first section is ported from CSProServices tests/test_epl_sql.py (read-only validation), verbatim except
for the import and the exception type. The rest covers what R1 adds: three- and four-part names, the ad hoc
single-statement check, `names` and the Python 3.9 system interpreter the hooks use.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from epl_delivery.guard import sqllex
from epl_delivery.guard.sqllex import SqlRefused

SRC = Path(__file__).resolve().parents[2] / "plugin" / "epl-delivery" / "src"
SYSTEM_PYTHON = Path("/usr/bin/python3")


# --- read-only validation (ported) ------------------------------------------

@pytest.mark.parametrize("sql", [
    "SELECT 1",
    "WITH x AS (SELECT 1 AS a) SELECT a FROM x",
    "SET NOCOUNT ON; SELECT LASTUPDATED, ISDELETED FROM PMPERMITTYPE",
    "SELECT 'please DELETE me' AS note",
    "-- DROP TABLE x\nSELECT 1",
    "/* UPDATE x */ SELECT 1",
    "SELECT 1; SELECT 2",
])
def test_check_read_only_accepts_selects(sql):
    sqllex.check_read_only(sql)


@pytest.mark.parametrize("sql", [
    "DELETE FROM PMPERMITTYPE",
    "SELECT 1; UPDATE PMPERMITTYPE SET NAME = 'x'",
    "insert into CAFEE values (1)",
    "SELECT * INTO #t FROM PMPERMITTYPE",
    "MERGE CAFEE AS t USING x ON 1=1 WHEN MATCHED THEN DELETE;",
    "EXEC sp_who",
    "TRUNCATE TABLE CAFEE",
    "ALTER TABLE CAFEE ADD x int",
    "CREATE TABLE t (a int)",
    "DROP TABLE CAFEE",
    "SELECT * FROM OPENROWSET('SQLNCLI', 'x', 'SELECT 1')",
    ":r other.sql\nSELECT 1",
    "!! rm -rf /\nSELECT 1",
    "GRANT SELECT ON CAFEE TO public",
    "DBCC CHECKDB",
])
def test_check_read_only_rejects_writes_and_escapes(sql):
    with pytest.raises(SqlRefused):
        sqllex.check_read_only(sql)


BYPASSES = [
    # review C1: transaction control escapes the rolled-back wrapper
    "SELECT 1; DISABLE TRIGGER ALL ON PMPERMITTYPE; COMMIT;",
    "SELECT 1; COMMIT TRAN",
    "SELECT 1; ROLLBACK; SELECT 2",
    "SELECT 1; SAVE TRAN x",
    "SELECT 1; BEGIN TRAN",
    # batches and procedure calls without EXEC
    "SELECT 1\nGO\nCOMMIT\nGO\nsp_executesql N'DELETE FROM PMPERMITTYPE'\nGO",
    "SELECT 1\nGO\nsp_configure 'x', 1",
    "SELECT 1; xp_cmdshell 'dir'",
    # stripper desync tricks
    "SELECT 1 AS \"'\"; DELETE FROM PMPERMITTYPE; COMMIT; --'",
    "SELECT 1 /* /* */ ' */ DELETE FROM PMPERMITTYPE; COMMIT --'",
    "SELECT 1 AS [x]]']; DELETE FROM PMPERMITTYPE; COMMIT; --'",
    "SELECT 'unterminated",
    # go-sqlcmd commands without a colon
    "RESET\nSELECT 1",
    "  ed\nSELECT 1",
    "SELECT 1\nEXIT(SELECT 1)",
    "SELECT 1\nQUIT",
    # writes without the classic keywords
    "SELECT 1; WRITETEXT t.c @p 'x'",
    "SELECT 1; UPDATETEXT t.c @p 0 0 'x'",
    "SELECT NEXT VALUE FOR dbo.seq",
    "SELECT 1; SETUSER 'dbo'",
    # every statement must be a read
    "SELECT 1; ALTERx",
    "SELECT 1; TRUNCATEx; SELECT 2",
]


def test_bypass_list_has_22_cases():
    assert len(BYPASSES) == 22


@pytest.mark.parametrize("sql", BYPASSES)
def test_check_read_only_rejects_review_bypasses(sql):
    with pytest.raises(SqlRefused):
        sqllex.check_read_only(sql)


@pytest.mark.parametrize("sql", [
    "DECLARE @PermitType nvarchar(200) = N'Pool';\nSELECT * FROM PMPERMITTYPE WHERE NAME = @PermitType;",
    "WITH a AS (SELECT 1 AS x) SELECT x FROM a OPTION (MAXRECURSION 20);",
    "SELECT [weird ]] name] FROM t",
    "SELECT \"quoted id\" FROM t",
    "SELECT 'it''s' AS s; -- trailing comment with DELETE\n",
])
def test_check_read_only_still_accepts_real_queries(sql):
    sqllex.check_read_only(sql)


def test_check_read_only_rejects_empty():
    with pytest.raises(SqlRefused):
        sqllex.check_read_only("  -- nothing\n")


# --- read-only validation (new in R1) ---------------------------------------

REFUSED_BY_READ_ONLY = [
    pytest.param("USE energov_prod", id="use"),
    pytest.param("SELECT 1; USE master; SELECT 2", id="use-between-selects"),
    pytest.param("SELECT * FROM db.dbo.PMPERMITTYPE", id="three-part"),
    pytest.param("SELECT * FROM srv.db.dbo.PMPERMITTYPE", id="four-part"),
    pytest.param("SELECT * FROM db..PMPERMITTYPE", id="three-part-default-schema"),
    pytest.param("SELECT * FROM srv...PMPERMITTYPE", id="four-part-default-db-and-schema"),
    pytest.param("SELECT * FROM [db].[dbo].[PMPERMITTYPE]", id="three-part-bracketed"),
    pytest.param('SELECT * FROM "db"."dbo"."PMPERMITTYPE"', id="three-part-quoted"),
    pytest.param("SELECT * FROM [db]..[PMPERMITTYPE]", id="three-part-bracketed-default-schema"),
    pytest.param('SELECT * FROM [srv].db."dbo".PMPERMITTYPE', id="four-part-mixed"),
    pytest.param('SELECT * FROM "db".[dbo].PMPERMITTYPE', id="three-part-mixed"),
    pytest.param("SELECT * FROM db . dbo . PMPERMITTYPE", id="three-part-spaces"),
    pytest.param("SELECT * FROM db\n.\tdbo\n.PMPERMITTYPE", id="three-part-newlines"),
    pytest.param("SELECT * FROM db/* x */./* y */dbo.PMPERMITTYPE", id="three-part-comments"),
    pytest.param("SELECT * FROM db.\x00dbo.PMPERMITTYPE", id="three-part-control-character"),
    pytest.param("SELECT t.NAME FROM dbo.PMPERMITTYPE AS t JOIN db.dbo.CAFEE AS f ON 1 = 1", id="three-part-in-join"),
    pytest.param("SELECT dbo.PMPERMITTYPE.NAME FROM dbo.PMPERMITTYPE", id="three-part-column"),
    pytest.param("SELECT * FROM PMPERMITTYPE; COMMIT", id="commit"),
    pytest.param("SELECT 1; EXEC xp_cmdshell 'dir'", id="exec-xp-cmdshell"),
    pytest.param("xp_cmdshell 'dir'", id="xp-cmdshell-without-exec"),
    pytest.param("SELECT * FROM OPENROWSET(BULK 'x.txt', SINGLE_CLOB) AS x", id="openrowset"),
    pytest.param("SELECT * FROM OPENQUERY(srv, 'SELECT 1')", id="openquery"),
    pytest.param("SELECT * FROM OPENDATASOURCE('MSOLEDBSQL', 'x')", id="opendatasource"),
    pytest.param("EXEC USP_OBJECTCACHESTAGING_INSERT_BULK @x", id="exec-in-bounds-write-procedure"),
    pytest.param("EXEC dbo.SomeProc", id="exec-procedure"),
    pytest.param("EXECUTE('SELECT 1')", id="execute-string"),
    pytest.param(":connect x\nSELECT 1", id="sqlcmd-connect"),
    pytest.param(":r file\nSELECT 1", id="sqlcmd-read-file"),
    pytest.param("!! ls\nSELECT 1", id="sqlcmd-shell"),
    pytest.param("SELECT 1\nGO\nSELECT 2", id="sqlcmd-go"),
    pytest.param("SELECT NAME FROM PMPERMITTYPE {call USP_X}", id="odbc-call-escape"),
    pytest.param("SELECT {fn NOW()}", id="odbc-function-escape"),
]


@pytest.mark.parametrize("sql", REFUSED_BY_READ_ONLY)
def test_check_read_only_refuses(sql):
    with pytest.raises(SqlRefused):
        sqllex.check_read_only(sql)


@pytest.mark.parametrize("sql", [
    pytest.param("SELECT t.NAME FROM dbo.PMPERMITTYPE AS t", id="two-part"),
    pytest.param("SELECT t.* FROM dbo.PMPERMITTYPE AS t", id="alias-star"),
    pytest.param("SELECT * FROM [dbo].[PMPERMITTYPE]", id="two-part-bracketed"),
    pytest.param('SELECT * FROM "dbo"."PMPERMITTYPE"', id="two-part-quoted"),
    pytest.param("SELECT * FROM dbo . PMPERMITTYPE", id="two-part-spaces"),
    pytest.param("SELECT x.value('(/a)[1]', 'int') AS v FROM CAFEE", id="xml-method"),
    pytest.param("SELECT 1.5, .5, 2., 1.5e3, 0x1F", id="numbers"),
    pytest.param("SELECT 1.5 * t.NAME FROM CAFEE AS t", id="decimal-and-two-part"),
    pytest.param("SELECT 'db.dbo.t' AS s", id="dotted-literal"),
    pytest.param("SELECT N'srv.db.dbo.t' AS s", id="dotted-unicode-literal"),
    pytest.param("SELECT 1 AS [db.dbo.t]", id="dotted-bracketed-identifier"),
    pytest.param('SELECT 1 AS "db.dbo.t"', id="dotted-quoted-identifier"),
    pytest.param("SELECT 1 -- see db.dbo.t\n", id="dotted-line-comment"),
    pytest.param("/* srv.db.dbo.t */ SELECT 1", id="dotted-block-comment"),
    pytest.param("SELECT NAME FROM PMPERMITTYPE WITH (NOLOCK)", id="table-hint"),
])
def test_check_read_only_accepts(sql):
    sqllex.check_read_only(sql)


def test_refusal_is_a_value_error_naming_the_offending_name():
    with pytest.raises(SqlRefused, match=r"db\.dbo\.PMPERMITTYPE") as caught:
        sqllex.check_read_only("SELECT * FROM db . dbo . PMPERMITTYPE")
    assert isinstance(caught.value, ValueError)


def test_refusal_names_the_offending_keyword():
    with pytest.raises(SqlRefused, match="USE"):
        sqllex.check_read_only("USE energov_prod")


# --- ad hoc queries ----------------------------------------------------------

@pytest.mark.parametrize("sql", [
    pytest.param("SELECT TOP 5 NAME FROM PMPERMITTYPE", id="top"),
    pytest.param("SELECT t.NAME FROM dbo.PMPERMITTYPE AS t;", id="trailing-semicolon"),
    pytest.param("WITH a AS (SELECT 1 AS x) SELECT x FROM a", id="cte"),
    pytest.param("SELECT NAME FROM PMPERMITTYPE -- trailing comment", id="trailing-comment"),
    pytest.param("SELECT 'a.b.c' AS s", id="dotted-literal"),
    pytest.param("SELECT 1 UNION ALL SELECT 2 EXCEPT SELECT 3 INTERSECT SELECT 1 UNION SELECT 4", id="set-operators"),
    pytest.param("SELECT NAME FROM PMPERMITTYPE WITH (NOLOCK) WHERE NAME IN (SELECT NAME FROM PMPERMITTYPE)",
                 id="hint-and-subquery"),
    pytest.param("WITH a (x) AS (SELECT 1), b AS (SELECT x FROM a) SELECT x FROM b;\n-- done\n", id="two-ctes"),
    pytest.param("WITH r AS (SELECT 1 AS n UNION ALL SELECT n + 1 FROM r WHERE n < 5) SELECT n FROM r",
                 id="recursive-cte"),
    pytest.param(";WITH a AS (SELECT 1 AS x) SELECT x FROM a", id="leading-semicolon-cte"),
    pytest.param("SELECT NAME FROM PMPERMITTYPE ORDER BY NAME OFFSET 0 ROWS FETCH NEXT 5 ROWS ONLY", id="fetch"),
])
def test_check_ad_hoc_accepts_one_select(sql):
    sqllex.check_ad_hoc(sql)


@pytest.mark.parametrize("sql", [
    pytest.param("SELECT 1; SELECT 2", id="two-selects"),
    pytest.param("DECLARE @t nvarchar(50) = N'Pool'; SELECT @t", id="declare"),
    pytest.param("SET NOCOUNT ON; SELECT 1", id="set-nocount"),
    pytest.param("SELECT 1 SELECT 2", id="two-selects-without-semicolon"),
    pytest.param("SELECT (1) SELECT 2", id="second-select-after-parenthesis"),
    pytest.param("WITH a AS (SELECT 1 AS x) SELECT x FROM a SELECT 2", id="second-select-after-cte-query"),
    pytest.param("SELECT 1 UNION SELECT 2 SELECT 3", id="second-select-after-union"),
    pytest.param("SELECT NAME FROM PMPERMITTYPE SET NOCOUNT ON", id="set-without-semicolon"),
    pytest.param("SELECT 1 IF 1 = 1 PRINT 'x'", id="control-flow"),
])
def test_check_ad_hoc_refuses_what_named_queries_may_do(sql):
    sqllex.check_read_only(sql)
    with pytest.raises(SqlRefused):
        sqllex.check_ad_hoc(sql)


@pytest.mark.parametrize("sql", [
    pytest.param("INSERT INTO CAFEE VALUES (1)", id="insert"),
    pytest.param("UPDATE PMPERMITTYPE SET NAME = 'x'", id="update"),
    pytest.param("DELETE FROM PMPERMITTYPE", id="delete"),
    pytest.param("CREATE TABLE t (a int)", id="ddl-create"),
    pytest.param("ALTER TABLE CAFEE ADD x int", id="ddl-alter"),
    pytest.param("DROP TABLE CAFEE", id="ddl-drop"),
    pytest.param("TRUNCATE TABLE CAFEE", id="ddl-truncate"),
    pytest.param("SELECT NAME FROM PMPERMITTYPE; SELECT NAME FROM CAFEE", id="multi-statement"),
])
def test_check_ad_hoc_refuses_writes_ddl_and_multi_statement_input(sql):
    with pytest.raises(SqlRefused):
        sqllex.check_ad_hoc(sql)


@pytest.mark.parametrize("sql", [*REFUSED_BY_READ_ONLY, *BYPASSES])
def test_check_ad_hoc_refuses_everything_check_read_only_refuses(sql):
    with pytest.raises(SqlRefused):
        sqllex.check_ad_hoc(sql)


def test_check_ad_hoc_names_the_statement_keyword():
    with pytest.raises(SqlRefused, match="SET"):
        sqllex.check_ad_hoc("SELECT NAME FROM PMPERMITTYPE SET NOCOUNT ON")


def test_check_ad_hoc_says_why_a_second_select_is_refused():
    with pytest.raises(SqlRefused, match="one statement"):
        sqllex.check_ad_hoc("SELECT 1 SELECT 2")


# --- names -------------------------------------------------------------------

def test_names_lists_every_reference_in_order_with_its_parts():
    sql = "SELECT t.NAME FROM [dbo].[PMPERMITTYPE] t WHERE x = 'CAFEE'"
    assert sqllex.names(sql) == [
        ("SELECT",), ("t", "NAME"), ("FROM",), ("dbo", "PMPERMITTYPE"), ("t",), ("WHERE",), ("x",),
    ]


def test_names_resolves_bracket_and_quote_escapes():
    sql = 'SELECT [a]]b], "c""d" FROM [x].[y]]z]'
    assert sqllex.names(sql) == [("SELECT",), ("a]b",), ('c"d',), ("FROM",), ("x", "y]z")]


def test_names_skips_comments_and_literals():
    sql = "SELECT N'db.dbo.t' AS s, n'x', 'y.z' /* c.d */ -- e.f\nFROM t"
    assert sqllex.names(sql) == [("SELECT",), ("AS",), ("s",), ("FROM",), ("t",)]


def test_names_skips_variables():
    sql = "SELECT @x AS a, @@ROWCOUNT FROM t WHERE c = @x"
    assert sqllex.names(sql) == [("SELECT",), ("AS",), ("a",), ("FROM",), ("t",), ("WHERE",), ("c",)]


def test_names_keeps_temp_tables_and_skips_numbers():
    sql = "SELECT 1.5, .5, 0x1F, 1e5 FROM #t JOIN ##g ON #t.a = ##g.a"
    assert sqllex.names(sql) == [
        ("SELECT",), ("FROM",), ("#t",), ("JOIN",), ("##g",), ("ON",), ("#t", "a"), ("##g", "a"),
    ]


def test_names_keeps_empty_parts_and_joins_across_whitespace():
    sql = "SELECT t.* FROM db..t, dbo . t"
    assert sqllex.names(sql) == [("SELECT",), ("t",), ("FROM",), ("db", "", "t"), ("dbo", "t")]


@pytest.mark.parametrize("sql", ["SELECT 'x", "SELECT N'x", "SELECT [x", 'SELECT "x', "SELECT 1 /* x"])
def test_names_refuses_unterminated_input(sql):
    with pytest.raises(SqlRefused):
        sqllex.names(sql)


# --- quoted_names ------------------------------------------------------------

def test_quoted_names_lists_uppercased_parts_that_were_bracketed_or_quoted():
    sql = "SELECT [ORDER], \"Select\", ORDER, [a]]b] FROM [dbo].t -- [x]\nWHERE c = '[y]' /* \"z\" */"
    assert sqllex.quoted_names(sql) == {"ORDER", "SELECT", "A]B", "DBO"}


def test_quoted_names_is_empty_when_nothing_is_delimited():
    assert sqllex.quoted_names("SELECT ORDER FROM dbo.PMPERMITTYPE WHERE NAME = N'[x]'") == set()


@pytest.mark.parametrize("sql", ["SELECT [x", 'SELECT "x', "SELECT 'x"])
def test_quoted_names_refuses_unterminated_input(sql):
    with pytest.raises(SqlRefused):
        sqllex.quoted_names(sql)


# --- the hooks' interpreter --------------------------------------------------

@pytest.mark.skipif(not SYSTEM_PYTHON.exists(), reason="no /usr/bin/python3 on this machine")
def test_imports_and_runs_on_the_system_python():
    code = (f"import sys; sys.path.insert(0, {str(SRC)!r}); from epl_delivery.guard import sqllex; "
            "sqllex.check_ad_hoc('SELECT 1'); print('ok')")
    result = subprocess.run([str(SYSTEM_PYTHON), "-I", "-c", code], capture_output=True, text=True, timeout=60,
                            check=False)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"


_OUTCOMES_SCRIPT = """
import json, sys
sys.path.insert(0, sys.argv[1])
from epl_delivery.guard import sqllex
out = []
for sql in json.load(sys.stdin):
    row = {}
    for name in ("check_read_only", "check_ad_hoc", "names", "quoted_names"):
        try:
            value = getattr(sqllex, name)(sql)
            if name == "names":
                row[name] = [list(n) for n in value]
            elif name == "quoted_names":
                row[name] = sorted(value)
            else:
                row[name] = "ok"
        except sqllex.SqlRefused:
            row[name] = "refused"
    out.append(row)
print(json.dumps(out))
"""


def _outcomes(python: str, cases: list[str]) -> list[dict]:
    result = subprocess.run([python, "-I", "-c", _OUTCOMES_SCRIPT, str(SRC)], input=json.dumps(cases),
                            capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.skipif(not SYSTEM_PYTHON.exists(), reason="no /usr/bin/python3 on this machine")
def test_system_python_gives_the_same_answers():
    cases = [p.values[0] for p in REFUSED_BY_READ_ONLY] + BYPASSES + [
        "SELECT t.NAME FROM [dbo].[PMPERMITTYPE] t WHERE x = 'CAFEE'",
        'SELECT [a]]b], "c""d" FROM [x].[y]]z]',
        "WITH a (x) AS (SELECT 1), b AS (SELECT x FROM a) SELECT x FROM b;",
        "SELECT 1.5, .5, 0x1F, 1e5 FROM #t JOIN ##g ON #t.a = ##g.a",
        "SET NOCOUNT ON; SELECT 1",
    ]
    assert _outcomes(str(SYSTEM_PYTHON), cases) == _outcomes(sys.executable, cases)
