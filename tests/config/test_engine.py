"""Phase 4: the `epl-config` run sequence, offline (docs/design/epl-config.md section 5).

validate, begin, snapshot, execute, queue the cache, snapshot, compare, then commit or roll back. The database is an
in-memory fake that understands the engine's statements; it checks the sequence and the decisions, and the sandbox
integration tests check the SQL.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from epl_delivery.catalog import loader
from epl_delivery.config import engine
from fake_write_db import FakeWriteDb, ScriptError

TEMPLATE = str(uuid.UUID(int=0xA1))
USER = str(uuid.UUID(int=0xB2))


def fees(n: int = 2) -> list[dict[str, Any]]:
    return [{"id": str(uuid.UUID(int=0x1000 + i)), "group_id": str(uuid.UUID(int=0x2000 + i)),
             "library_fee": f"Library Fee {i}", "name": f"Fee {i}", "fee_order": i, "hidden": 0, "online": 1}
            for i in range(1, n + 1)]


def values(n: int = 2) -> dict[str, Any]:
    return {"TemplateId": TEMPLATE, "ChangedBy": USER, "Name": "Fence Permit", "Fees": fees(n)}


@pytest.fixture
def entry() -> loader.Operation:
    return loader.load().get("fee-template-create")


def apply(db: FakeWriteDb, entry: loader.Operation, n: int = 2, **kw: Any) -> engine.Outcome:
    return engine.run(db, entry, values(n), "apply", allow_draft_scripts=True, author=USER, **kw)


# --- a good run ------------------------------------------------------------------------------

def test_a_good_apply_commits_and_reports_matching_counts(entry) -> None:
    db = FakeWriteDb()
    out = apply(db, entry)
    assert out.committed and out.refused is None and out.problems == []
    assert (out.rows_expected, out.rows_changed) == (5, 5)
    assert (db.count("CAFEETEMPLATE"), db.count("CACONDITIONGROUP"), db.count("CAFEETEMPLATEFEE")) == (1, 2, 2)
    assert not db.in_tran


def test_the_sequence_is_abort_setting_begin_script_cache_commit(entry) -> None:
    db = FakeWriteDb()
    apply(db, entry)
    assert db.log == ["xact_abort", "begin", "context", "script", "cache", "context_clear", "commit"]


def test_snapshots_hold_the_rows_before_and_after_with_counts(entry) -> None:
    out = apply(FakeWriteDb(), entry)
    assert out.before["CAFEETEMPLATE"] == {"count": 0, "rows": []}
    assert out.after["CAFEETEMPLATE"]["count"] == 1
    assert [r["CAFEETEMPLATEID"] for r in out.after["CAFEETEMPLATE"]["rows"]] == [TEMPLATE]
    assert out.after["CAFEETEMPLATEFEE"]["count"] == 2


def test_the_cache_is_queued_inside_the_transaction_with_the_template_id_in_its_name(entry) -> None:
    db = FakeWriteDb()
    apply(db, entry)
    (names,) = db.cache_calls
    assert f"EnerGovBusiness.Cashier.WorkflowCAFeeTemplate [{TEMPLATE}]" in names
    assert len(names) == 18


def test_cache_rows_are_not_part_of_the_comparison(entry) -> None:
    out = apply(FakeWriteDb(), entry)
    assert "OBJECTCACHESTAGING" not in out.observed and out.committed


def test_the_script_receives_bound_values_never_spliced_text(entry) -> None:
    db = FakeWriteDb()
    apply(db, entry)
    ((sql, params),) = db.scripts
    assert sql.startswith("DECLARE @TemplateId char(36) = %s;")
    assert params[0] == TEMPLATE and TEMPLATE not in sql


# --- a mismatch rolls back and logs nothing --------------------------------------------------

def _extra_row(db: FakeWriteDb, sql: str, params: tuple) -> None:
    from fake_write_db import fee_template_effect

    fee_template_effect(db, sql, params)
    db.tables["CAFEETEMPLATEFEE"].append({"CAFEETEMPLATEFEEID": "stray", "CAFEETEMPLATEID": "stray"})


def test_a_forced_row_mismatch_rolls_back_and_reports_the_difference(entry) -> None:
    db = FakeWriteDb()
    db.effect = _extra_row
    out = apply(db, entry)
    assert not out.committed and out.refused is None
    assert any("CAFEETEMPLATEFEE" in p and "+3" in p and "expected +2" in p for p in out.problems), out.problems
    assert (db.count("CAFEETEMPLATE"), db.count("CAFEETEMPLATEFEE"), db.count("OBJECTCACHESTAGING")) == (0, 0, 0)
    assert db.commits == 0 and db.rollbacks == 1 and not db.in_tran
    assert out.rows_changed != out.rows_expected


def _wrong_ids(db: FakeWriteDb, sql: str, params: tuple) -> None:
    from fake_write_db import fee_template_effect

    fee_template_effect(db, sql, params)
    for row in db.tables["CAFEETEMPLATEFEE"]:
        row["CAFEETEMPLATEFEEID"] = "not-the-id-we-asked-for"


def test_the_right_number_of_rows_with_the_wrong_keys_also_rolls_back(entry) -> None:
    db = FakeWriteDb()
    db.effect = _wrong_ids
    out = apply(db, entry)
    assert not out.committed and db.commits == 0 and db.count("CAFEETEMPLATEFEE") == 0
    assert any("CAFEETEMPLATEFEE" in p and "key" in p for p in out.problems), out.problems


def _nothing(db: FakeWriteDb, sql: str, params: tuple) -> None:
    return None


def test_a_script_that_changes_nothing_is_a_mismatch_not_a_success(entry) -> None:
    db = FakeWriteDb()
    db.effect = _nothing
    out = apply(db, entry)
    assert not out.committed and out.problems and db.commits == 0


# --- guards and database errors --------------------------------------------------------------

def _guard(db: FakeWriteDb, sql: str, params: tuple) -> None:
    raise ScriptError(52802, "A fee template with this id or name already exists - nothing applied")


def test_a_failing_guard_rolls_back_and_says_why(entry) -> None:
    db = FakeWriteDb()
    db.effect = _guard
    out = apply(db, entry)
    assert not out.committed and "already exists" in out.refused and out.problems == []
    assert db.commits == 0 and not db.in_tran and db.log[-2:] == ["rollback", "context_clear"]


def _boom(db: FakeWriteDb, sql: str, params: tuple) -> None:
    raise RuntimeError("Adaptive Server connection failed (db.example.com)")


def test_an_unexpected_database_error_does_not_leak_its_text(entry) -> None:
    db = FakeWriteDb()
    db.effect = _boom
    out = apply(db, entry)
    assert not out.committed and "db.example.com" not in out.refused and "RuntimeError" in out.refused
    assert not db.in_tran


# --- refusals before anything runs -----------------------------------------------------------

def test_a_draft_is_refused_where_drafts_are_not_allowed_and_nothing_is_sent(entry) -> None:
    db = FakeWriteDb()
    with pytest.raises(loader.CatalogError, match="draft"):
        engine.run(db, entry, values(), "apply", allow_draft_scripts=False, author=USER)
    assert db.log == []


def test_bad_values_are_refused_before_any_statement(entry) -> None:
    db = FakeWriteDb()
    with pytest.raises(loader.CatalogError):
        engine.run(db, entry, {**values(), "TemplateId": "nope"}, "apply", allow_draft_scripts=True, author=USER)
    assert db.log == []


def test_duplicate_keys_are_refused_before_any_statement(entry) -> None:
    db = FakeWriteDb()
    two = fees(2)
    two[1]["id"] = two[0]["id"]
    with pytest.raises(loader.CatalogError, match="more than once"):
        engine.run(db, entry, {**values(), "Fees": two}, "apply", allow_draft_scripts=True, author=USER)
    assert db.log == []


def test_more_keys_than_the_limit_are_refused(entry) -> None:
    db = FakeWriteDb()
    with pytest.raises(loader.CatalogError, match="at most"):
        engine.run(db, entry, values(engine.MAX_KEYS + 1), "apply", allow_draft_scripts=True, author=USER)
    assert db.log == []


# --- undo ------------------------------------------------------------------------------------

def test_void_runs_the_rollback_script_and_leaves_the_prior_state(entry) -> None:
    db = FakeWriteDb()
    assert apply(db, entry).committed
    out = engine.run(db, entry, values(), "rollback", allow_draft_scripts=True, author=USER)
    assert out.committed and out.rows_expected == 5 and out.rows_changed == 5
    assert (db.count("CAFEETEMPLATE"), db.count("CACONDITIONGROUP"), db.count("CAFEETEMPLATEFEE")) == (0, 0, 0)
    assert out.before["CAFEETEMPLATE"]["count"] == 1 and out.after["CAFEETEMPLATE"]["count"] == 0


def test_void_refuses_when_a_dependent_exists_and_changes_nothing(entry) -> None:
    db = FakeWriteDb()
    apply(db, entry)

    def blocked(db: FakeWriteDb, sql: str, params: tuple) -> None:
        raise ScriptError(52851, "A work class still uses this fee template")

    db.effect = blocked
    out = engine.run(db, entry, values(), "rollback", allow_draft_scripts=True, author=USER)
    assert not out.committed and "work class" in out.refused
    assert db.count("CAFEETEMPLATE") == 1 and db.count("CAFEETEMPLATEFEE") == 2


def test_void_that_removes_more_than_it_created_rolls_back(entry) -> None:
    db = FakeWriteDb()
    apply(db, entry)
    db.tables["CAFEETEMPLATEFEE"].append({"CAFEETEMPLATEFEEID": "other", "CAFEETEMPLATEID": TEMPLATE})

    out = engine.run(db, entry, values(), "rollback", allow_draft_scripts=True, author=USER)
    assert not out.committed and out.problems
    assert db.count("CAFEETEMPLATE") == 1


# --- the author ------------------------------------------------------------------------------

def test_the_author_is_the_one_active_user_with_that_login() -> None:
    db = FakeWriteDb()
    db.users = [(USER, "epl.delivery")]
    assert engine.resolve_changed_by(db, "epl.delivery") == USER


@pytest.mark.parametrize("users", [[], [("a" * 36, "epl.delivery"), ("b" * 36, "epl.delivery")]])
def test_no_author_or_two_authors_is_refused(users) -> None:
    db = FakeWriteDb()
    db.users = users
    with pytest.raises(engine.AuthorError, match="exactly one"):
        engine.resolve_changed_by(db, "epl.delivery")


def test_an_environment_without_a_login_is_refused_with_the_fix() -> None:
    with pytest.raises(engine.AuthorError, match="changed_by_login"):
        engine.resolve_changed_by(FakeWriteDb(), None)


def test_the_author_lookup_asks_only_for_active_users() -> None:
    db = FakeWriteDb()
    db.users = [(USER, "epl.delivery")]
    engine.resolve_changed_by(db, "epl.delivery")
    assert any("BACTIVE = 1" in sql for sql in db.sql)


# --- key rows that were already there --------------------------------------------------------

def test_key_rows_that_existed_before_an_apply_are_a_mismatch_even_when_the_count_fits(entry) -> None:
    db = FakeWriteDb()
    first = fees(2)[0]
    db.tables["CAFEETEMPLATEFEE"].append({"CAFEETEMPLATEFEEID": first["id"], "CAFEETEMPLATEID": "someone-else"})

    def effect(db: FakeWriteDb, sql: str, params: tuple) -> None:
        from fake_write_db import fee_template_effect

        fee_template_effect(db, sql, params)
        db.tables["CAFEETEMPLATEFEE"] = [r for r in db.tables["CAFEETEMPLATEFEE"]
                                         if r["CAFEETEMPLATEID"] != "someone-else"] + [
            {"CAFEETEMPLATEFEEID": "stray", "CAFEETEMPLATEID": "x"}]

    db.effect = effect
    out = apply(db, entry)
    assert not out.committed and any("CAFEETEMPLATEFEE" in p and "key" in p for p in out.problems), out.problems


def test_a_void_that_finds_only_some_of_its_rows_is_a_mismatch_even_when_the_count_fits(entry) -> None:
    db = FakeWriteDb()
    first = fees(2)[0]
    db.tables["CAFEETEMPLATE"].append({"CAFEETEMPLATEID": TEMPLATE})
    db.tables["CAFEETEMPLATEFEE"] += [{"CAFEETEMPLATEFEEID": first["id"], "CAFEETEMPLATEID": TEMPLATE},
                                      {"CAFEETEMPLATEFEEID": "stray", "CAFEETEMPLATEID": TEMPLATE}]
    for f in fees(2):
        db.tables["CACONDITIONGROUP"].append({"CACONDITIONGROUPID": f["group_id"]})
    out = engine.run(db, entry, values(), "rollback", allow_draft_scripts=True, author=USER)
    assert not out.committed and any("CAFEETEMPLATEFEE" in p and "key" in p for p in out.problems), out.problems


# --- the session's acting user ---------------------------------------------------------------

def test_the_script_runs_with_the_author_in_the_session_and_the_session_is_cleared_after(entry) -> None:
    db = FakeWriteDb()
    apply(db, entry)
    assert db.context_seen_by_script == [USER] and db.context is None


def test_the_session_is_cleared_when_a_guard_throws(entry) -> None:
    db = FakeWriteDb()
    db.effect = _guard
    apply(db, entry)
    assert db.context_seen_by_script == [USER] and db.context is None


def test_the_session_is_cleared_when_the_comparison_fails(entry) -> None:
    db = FakeWriteDb()
    db.effect = _nothing
    apply(db, entry)
    assert db.context is None


def test_an_author_that_is_not_a_guid_is_refused_before_any_statement(entry) -> None:
    db = FakeWriteDb()
    with pytest.raises(loader.CatalogError, match="SUSERGUID"):
        engine.run(db, entry, values(), "apply", allow_draft_scripts=True, author="tyler")
    assert db.log == []


def test_a_snapshot_of_no_key_values_asks_for_no_rows() -> None:
    from unittest.mock import MagicMock

    from epl_delivery.config import engine

    cursor = MagicMock()
    cursor.fetchall.return_value = [(7,)]
    cursor.description = None
    snap = engine._snapshot(cursor, {"CAFEETEMPLATEFEE": ("CAFEETEMPLATEFEEID", [])})
    assert snap == {"CAFEETEMPLATEFEE": {"count": 7, "rows": []}}
    assert all("IN ()" not in call.args[0] for call in cursor.execute.call_args_list)
