"""Phase 4: the write-side SQL checker for catalog scripts (`guard/sqlwrite.py`, docs/design/epl-config.md section 4).

A catalog script is a small language: guards (`IF ... THROW`), `INSERT`, `UPDATE` and `DELETE` on tables its manifest
entry declares, and reads. The tool owns the transaction, DDL, procedures and the cache queue, so a script that
carries any of those is refused. These cases were written before the checker, as the read lexer's were.
"""

from __future__ import annotations

import pytest
from epl_delivery.guard import sqllex, sqlwrite

DECLARED = {"CAFEETEMPLATE": ["insert", "delete"], "CACONDITIONGROUP": ["insert", "delete"],
            "CAFEETEMPLATEFEE": ["insert", "delete"], "WFTEMPLATE": ["update"]}
PARAMS = ["TemplateId", "ChangedBy", "Name", "Fees"]


def check(sql: str, declared=DECLARED, params=PARAMS) -> sqlwrite.WriteAnalysis:
    return sqlwrite.check_write_script(sql, declared, params)


def refused(sql: str, text: str, **kwargs) -> None:
    with pytest.raises(sqllex.SqlRefused) as caught:
        check(sql, **kwargs)
    assert text.lower() in str(caught.value).lower(), str(caught.value)


# --- what a good script looks like -----------------------------------------------------------

FEE_TEMPLATE_APPLY = """
-- Fee template: one template, one empty condition group per fee, the template fees.
IF NOT EXISTS (SELECT 1 FROM USERS WHERE SUSERGUID = @ChangedBy) THROW 52801, 'LASTCHANGEDBY user not found', 1;
IF EXISTS (SELECT 1 FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId OR CAFEETEMPLATENAME = @Name)
    THROW 52802, 'Fee template already exists - nothing applied', 1;
INSERT INTO CAFEETEMPLATE (CAFEETEMPLATEID, CAENTITYID, CAFEETEMPLATENAME, ROWVERSION, LASTCHANGEDON, LASTCHANGEDBY)
VALUES (@TemplateId, 1, @Name, 1, GETDATE(), @ChangedBy);
INSERT INTO [dbo].[CACONDITIONGROUP] (CACONDITIONGROUPID, PARENTCONDITIONGROUPID, ISORGROUP)
SELECT j.GroupId, NULL, 0 FROM OPENJSON(@Fees) WITH (GroupId char(36) '$.group_id') j;
INSERT INTO dbo.CAFEETEMPLATEFEE (CAFEETEMPLATEFEEID, CAFEETEMPLATEID, CAFEEID)
SELECT j.Id, @TemplateId, j.FeeId FROM OPENJSON(@Fees) WITH (Id char(36) '$.id', FeeId char(36) '$.fee_id') j;
"""

FEE_TEMPLATE_ROLLBACK = """
IF EXISTS (SELECT 1 FROM PMPERMITTYPEWORKCLASS WHERE CAFEETEMPLATEID = @TemplateId)
    THROW 52851, 'A work class still uses the fee template', 1;
DELETE FROM CAFEETEMPLATEFEE WHERE CAFEETEMPLATEID = @TemplateId;
DELETE FROM CACONDITIONGROUP WHERE CACONDITIONGROUPID IN
    (SELECT GroupId FROM OPENJSON(@Fees) WITH (GroupId char(36) '$.group_id'));
DELETE FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId;
"""


def test_a_fee_template_apply_script_passes_and_lists_what_it_writes() -> None:
    analysis = check(FEE_TEMPLATE_APPLY)
    assert analysis.writes == (("insert", "CACONDITIONGROUP"), ("insert", "CAFEETEMPLATE"),
                               ("insert", "CAFEETEMPLATEFEE"))
    assert analysis.variables == {"TemplateId", "ChangedBy", "Name", "Fees"}


def test_a_rollback_script_passes() -> None:
    assert check(FEE_TEMPLATE_ROLLBACK).writes == (("delete", "CACONDITIONGROUP"), ("delete", "CAFEETEMPLATE"),
                                                    ("delete", "CAFEETEMPLATEFEE"))


@pytest.mark.parametrize("sql", [
    "INSERT CAFEETEMPLATE (CAFEETEMPLATEID) VALUES (@TemplateId);",  # INTO is optional in T-SQL
    "insert into cafeetemplate (cafeetemplateid) values (@TemplateId);",  # case does not matter
    "INSERT INTO [CAFEETEMPLATE] (CAFEETEMPLATEID) VALUES (@TemplateId);",
    'INSERT INTO "dbo"."CAFEETEMPLATE" (CAFEETEMPLATEID) VALUES (@TemplateId);',
    "INSERT INTO CAFEETEMPLATE DEFAULT VALUES;",
    "UPDATE WFTEMPLATE SET NAME = @Name WHERE WFTEMPLATEID = @TemplateId;",
    "UPDATE WFTEMPLATE SET NAME = @Name FROM WFTEMPLATE w JOIN CAFEETEMPLATE c ON c.CAFEETEMPLATEID = @TemplateId;",
    "DELETE FROM CAFEETEMPLATE WITH (ROWLOCK) WHERE CAFEETEMPLATEID = @TemplateId;",
    "DELETE\n\tFROM\nCAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId",
    "IF EXISTS (SELECT 1 FROM CAFEETEMPLATE) DELETE FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId;",
    "SELECT COUNT(*) FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId;",
    "WITH t AS (SELECT 1 AS x) SELECT x FROM t;",
])
def test_accepted_shapes(sql: str) -> None:
    check(sql)


@pytest.mark.parametrize("sql", [
    "-- EXEC dbo.USP_X\nINSERT INTO CAFEETEMPLATE (CAFEETEMPLATEID) VALUES (@TemplateId);",
    "/* DROP TABLE CAFEE; */ INSERT INTO CAFEETEMPLATE (CAFEETEMPLATEID) VALUES (@TemplateId);",
    "INSERT INTO CAFEETEMPLATE (CAFEETEMPLATENAME) VALUES (N'DELETE FROM CAFEE; EXEC xp_cmdshell');",
    "INSERT INTO CAFEETEMPLATE (CAFEETEMPLATENAME) VALUES ('it''s a COMMIT; BEGIN TRAN');",
    "SELECT [EXEC], [DROP] FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId;",  # bracketed names are names
    "SELECT UPDATED_ON, EXECUTED, INSERTED FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId;",
])
def test_keywords_in_comments_strings_and_names_are_not_statements(sql: str) -> None:
    check(sql)


# --- the tool owns these ---------------------------------------------------------------------

@pytest.mark.parametrize(("sql", "word"), [
    ("BEGIN TRAN; INSERT INTO CAFEETEMPLATE DEFAULT VALUES; COMMIT;", "BEGIN"),
    ("INSERT INTO CAFEETEMPLATE DEFAULT VALUES; COMMIT;", "COMMIT"),
    ("INSERT INTO CAFEETEMPLATE DEFAULT VALUES; ROLLBACK;", "ROLLBACK"),
    ("SAVE TRANSACTION sp1;", "SAVE"),
    ("BEGIN TRY INSERT INTO CAFEETEMPLATE DEFAULT VALUES END TRY BEGIN CATCH END CATCH", "BEGIN"),
    ("SET XACT_ABORT ON;", "SET"),
    ("SET NOCOUNT ON; INSERT INTO CAFEETEMPLATE DEFAULT VALUES;", "SET"),
    ("IF 1 = 1 SET XACT_ABORT OFF;", "SET"),  # not at the start of a statement, so only the SET rule sees it
    ("INSERT INTO CAFEETEMPLATE DEFAULT VALUES SET IMPLICIT_TRANSACTIONS OFF;", "SET"),
    ("EXEC dbo.USP_OBJECTCACHESTAGING_INSERT_BULK @NAMES = @n;", "EXEC"),
    ("EXECUTE dbo.SP_ADDROLERECORDTYPEXREFSONNEWRECORDTYPE 1;", "EXECUTE"),
    ("EXEC('DELETE FROM CAFEE');", "EXEC"),
    ("exec sp_executesql N'DELETE FROM CAFEE';", "EXEC"),
    ("INSERT INTO CAFEETEMPLATE EXEC dbo.SomeProc;", "EXEC"),
    ("ALTER TABLE CUSTOMSAVERPERMITMANAGEMENT ADD x int NULL;", "ALTER"),
    ("DROP TABLE CAFEE;", "DROP"),
    ("TRUNCATE TABLE CAFEETEMPLATE;", "TRUNCATE"),
    ("CREATE TABLE zz (x int);", "CREATE"),
    ("MERGE CAFEETEMPLATE AS t USING (SELECT 1 AS x) s ON 1 = 0 WHEN NOT MATCHED THEN INSERT DEFAULT VALUES;", "MERGE"),
    ("USE master;", "USE"),
    ("GRANT SELECT ON CAFEE TO public;", "GRANT"),
    ("REVOKE SELECT ON CAFEE FROM public;", "REVOKE"),
    ("DENY SELECT ON CAFEE TO public;", "DENY"),
    ("BACKUP DATABASE x TO DISK = 'c:\\x';", "BACKUP"),
    ("RESTORE DATABASE x FROM DISK = 'c:\\x';", "RESTORE"),
    ("DBCC CHECKDB;", "DBCC"),
    ("SHUTDOWN;", "SHUTDOWN"),
    ("KILL 51;", "KILL"),
    ("BULK INSERT CAFEETEMPLATE FROM 'c:\\x';", "BULK"),
    ("SELECT * FROM OPENROWSET('SQLNCLI', 'x', 'SELECT 1');", "OPENROWSET"),
    ("SELECT * FROM OPENQUERY(srv, 'SELECT 1');", "OPENQUERY"),
    ("SELECT * FROM OPENDATASOURCE('SQLNCLI', 'x').db.dbo.t;", "OPENDATASOURCE"),
    ("RECONFIGURE;", "RECONFIGURE"),
    ("WAITFOR DELAY '00:00:10';", "WAITFOR"),
    ("WHILE 1 = 1 INSERT INTO CAFEETEMPLATE DEFAULT VALUES;", "WHILE"),
    ("GOTO label1;", "GOTO"),
    ("DECLARE @x int = 1;", "DECLARE"),
    ("DISABLE TRIGGER ALL ON CAFEE;", "DISABLE"),
    ("ENABLE TRIGGER ALL ON CAFEE;", "ENABLE"),
    ("SELECT NEXT VALUE FOR dbo.SomeSequence;", "NEXT VALUE FOR"),
    ("SELECT sp_who();", "sp_"),
    ("SELECT xp_cmdshell('dir');", "xp_"),
    ("SETUSER 'dbo';", "SETUSER"),
    ("REVERT;", "REVERT"),
    ("PRINT 'x';", "PRINT"),
    ("RAISERROR('x', 16, 1);", "RAISERROR"),
])
def test_refused_statements(sql: str, word: str) -> None:
    refused(sql, word)


# --- targets and operations must be declared -------------------------------------------------

@pytest.mark.parametrize("sql", [
    "INSERT INTO CAFEE (CAFEEID) VALUES (@TemplateId);",
    "DELETE FROM CAFEE WHERE CAFEEID = @TemplateId;",
    "UPDATE CAFEE SET NAME = @Name;",
    "DELETE FROM CAFEETEMPLATE WHERE 1 = 1; DELETE FROM CAFEE;",  # a second statement is checked too
    "IF 1 = 1 DELETE FROM CAFEE;",
    "INSERT INTO CAFEETEMPLATE DEFAULT VALUES; INSERT INTO CAFEE DEFAULT VALUES;",
    "INSERT INTO #temp (x) VALUES (1);",
    "INSERT INTO @tablevar (x) VALUES (1);",
    "UPDATE STATISTICS CAFEE;",
    "INSERT INTO other.CAFEETEMPLATE DEFAULT VALUES;",  # another schema is another table
    "INSERT INTO sys.CAFEETEMPLATE DEFAULT VALUES;",
    "INSERT INTO CAFEETEMPLATEX DEFAULT VALUES;",  # a longer name is not the declared name
])
def test_a_write_to_an_undeclared_table_is_refused(sql: str) -> None:
    refused(sql, "not declared")


@pytest.mark.parametrize("sql", [
    "UPDATE CAFEETEMPLATE SET CAFEETEMPLATENAME = @Name;",  # only insert and delete are declared
    "INSERT INTO WFTEMPLATE DEFAULT VALUES;",  # only update is declared
    "DELETE FROM WFTEMPLATE WHERE 1 = 1;",
])
def test_an_undeclared_operation_on_a_declared_table_is_refused(sql: str) -> None:
    refused(sql, "not declared")


def test_a_write_through_an_alias_is_refused() -> None:
    refused("DELETE a FROM CAFEETEMPLATEFEE a JOIN CAFEETEMPLATE t ON t.CAFEETEMPLATEID = a.CAFEETEMPLATEID;", "from")
    refused("UPDATE w SET NAME = @Name FROM WFTEMPLATE w;", "not declared")


@pytest.mark.parametrize("sql", [
    "WITH c AS (SELECT * FROM CAFEETEMPLATE) DELETE FROM c;",  # a CTE can write to its base table
    "WITH c AS (SELECT * FROM CAFEETEMPLATE) UPDATE c SET CAFEETEMPLATENAME = @Name;",
    "WITH c AS (SELECT 1 AS x) INSERT INTO CAFEETEMPLATE DEFAULT VALUES;",
])
def test_a_common_table_expression_cannot_lead_a_write(sql: str) -> None:
    refused(sql, "with")


@pytest.mark.parametrize(("sql", "text"), [
    ("DELETE TOP (1) FROM CAFEETEMPLATE;", "from"),
    ("DELETE FROM CAFEETEMPLATE OUTPUT deleted.* INTO @x;", "output"),
    ("INSERT INTO CAFEETEMPLATE OUTPUT inserted.CAFEETEMPLATEID VALUES (@TemplateId);", "output"),
    ("INSERT INTO CAFEETEMPLATE DEFAULT VALUES OUTPUT inserted.CAFEETEMPLATEID;", "output"),
    ("SELECT * INTO CAFEETEMPLATE_COPY FROM CAFEETEMPLATE;", "into"),
    ("SELECT * INTO #t FROM CAFEETEMPLATE;", "into"),
])
def test_top_output_and_select_into_are_refused(sql: str, text: str) -> None:
    refused(sql, text)


# --- names, escapes and batches --------------------------------------------------------------

@pytest.mark.parametrize("sql", [
    "INSERT INTO db.dbo.CAFEETEMPLATE DEFAULT VALUES;",
    "INSERT INTO srv.db.dbo.CAFEETEMPLATE DEFAULT VALUES;",
    "SELECT * FROM otherdb.dbo.CAFEE;",
    "SELECT * FROM otherdb..CAFEE;",
    "INSERT INTO CAFEETEMPLATE SELECT * FROM x.dbo.CAFEE;",
])
def test_three_and_four_part_names_are_refused(sql: str) -> None:
    refused(sql, "part names")


@pytest.mark.parametrize("sql", ["GO", "INSERT INTO CAFEETEMPLATE DEFAULT VALUES;\nGO\n", ":r c:\\x.sql", "!!dir",
                                 ":setvar a b", "EXIT"])
def test_sqlcmd_lines_are_refused(sql: str) -> None:
    with pytest.raises(sqllex.SqlRefused):
        check(sql)


def test_odbc_escapes_are_refused() -> None:
    refused("{call dbo.USP_X(1)}", "braces")


@pytest.mark.parametrize("sql", ["INSERT INTO CAFEETEMPLATE VALUES ('x", "/* open INSERT INTO CAFEETEMPLATE",
                                 "INSERT INTO [CAFEETEMPLATE DEFAULT VALUES;"])
def test_unterminated_input_is_refused(sql: str) -> None:
    with pytest.raises(sqllex.SqlRefused):
        check(sql)


@pytest.mark.parametrize("sql", ["", "   ", "-- only a comment", ";;;"])
def test_an_empty_script_is_refused(sql: str) -> None:
    refused(sql, "empty")


def test_a_statement_must_start_with_an_allowed_word() -> None:
    refused("FETCH NEXT FROM c;", "start")
    refused("OPEN c;", "start")
    refused("CLOSE c;", "start")
    refused("ELSE DELETE FROM CAFEETEMPLATE;", "start")


# --- variables -------------------------------------------------------------------------------

def test_an_undeclared_variable_is_refused() -> None:
    refused("INSERT INTO CAFEETEMPLATE (CAFEETEMPLATEID) VALUES (@Other);", "@Other")


def test_system_variables_are_allowed() -> None:
    check("IF @@ROWCOUNT > 0 DELETE FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId;")


def test_variable_names_are_matched_without_regard_to_case() -> None:
    check("DELETE FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @templateid;")


def test_the_variables_a_script_uses_are_returned_for_the_loader() -> None:
    assert check("DELETE FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = @TemplateId;").variables == {"TemplateId"}


# --- a small property check ------------------------------------------------------------------

FORBIDDEN_FRAGMENTS = ["EXEC x;", "COMMIT;", "ALTER TABLE t ADD c int;", "DROP TABLE t;", "MERGE t USING s ON 1=1;",
                       "DELETE FROM CAFEE;", "UPDATE CAFEE SET X = 1;", "INSERT INTO CAFEE DEFAULT VALUES;"]
HARMLESS_PREFIXES = ["", "-- c\n", "/* c */ ", "IF 1 = 1 ", "SELECT 1; ", "INSERT INTO CAFEETEMPLATE DEFAULT VALUES; ",
                     "IF EXISTS (SELECT 1 FROM CAFEE) THROW 50000, 'x', 1; "]


@pytest.mark.parametrize("prefix", HARMLESS_PREFIXES)
@pytest.mark.parametrize("fragment", FORBIDDEN_FRAGMENTS)
def test_a_forbidden_fragment_is_refused_after_any_harmless_prefix(prefix: str, fragment: str) -> None:
    with pytest.raises(sqllex.SqlRefused):
        check(prefix + fragment)
