"""Phase 4 live checks: the fee template and workflow operations, applied and voided in a registered sandbox.

Opt-in: EPL_LIVE=1, the environment id in EPL_LIVE_ENV (default echo-sandbox) and the author login in
EPL_LIVE_CHANGED_BY_LOGIN (until the registry entry carries `changed_by_login`, which the server reads). Every run
uses throwaway ids and a throwaway template name, applies, checks the rows, voids, and checks the counts are back.
It also proves a guard that throws leaves nothing behind. The two library fees are any two existing fees with unique
names; the test reads their names and never changes them.
"""

from __future__ import annotations

import os
import time
import uuid

import pytest
from epl_delivery.catalog import loader
from epl_delivery.config import engine
from epl_delivery.db import connection, registry

pytestmark = pytest.mark.skipif(os.environ.get("EPL_LIVE") != "1", reason="live checks run only with EPL_LIVE=1")
ENV_ID = os.environ.get("EPL_LIVE_ENV", "echo-sandbox")
TABLES = ("CAFEETEMPLATE", "CACONDITIONGROUP", "CAFEETEMPLATEFEE")


@pytest.fixture
def conn():
    reg = registry.load()
    env = reg.get(ENV_ID)
    if not env.allow_draft_scripts:
        pytest.skip("the environment does not allow draft scripts")
    c = connection.open_connection(env, connection.credentials(env, reg.env_file(env.id)))
    cursor = c.cursor()
    connection.check_fingerprint(env, cursor)
    cursor.close()
    yield c
    c.close()


def _run(conn, entry, values, direction, **kwargs):
    """`engine.run`, tried again when the application held a lock past the engine's lock timeout. The application polls
    workflow templates in the sandbox, so a write to those rows can wait on it; the engine rolls back and says so."""
    for attempt in range(6):
        out = engine.run(conn, entry, values, direction, **kwargs)
        if out.committed or "try again" not in (out.refused or "") or attempt == 5:
            return out
        time.sleep(2)


def _one(conn, sql: str, params: tuple = ()):
    cursor = conn.cursor()
    try:
        cursor.execute(sql, params)
        return cursor.fetchall()
    finally:
        cursor.close()


def _counts(conn) -> dict[str, int]:
    return {t: _one(conn, f"SELECT COUNT(*) FROM {t}")[0][0] for t in TABLES}


def _library_fees(conn) -> list[str]:
    rows = _one(conn, "SELECT TOP (2) NAME FROM CAFEE WHERE NAME NOT LIKE '%[^A-Za-z0-9 ]%' "
                      "GROUP BY NAME HAVING COUNT(*) = 1 ORDER BY NAME")
    assert len(rows) == 2, "the sandbox needs two library fees with unique plain names"
    return [r[0] for r in rows]


def _values(conn, author: str, fee_names: list[str]) -> dict:
    return {
        "TemplateId": str(uuid.uuid4()), "ChangedBy": author, "Name": f"ZZ P4 {uuid.uuid4().hex[:8]}",
        "Fees": [{"id": str(uuid.uuid4()), "group_id": str(uuid.uuid4()), "library_fee": name,
                  "name": f"ZZ fee {i}", "fee_order": i, "hidden": 0, "online": 1}
                 for i, name in enumerate(fee_names, start=1)]}


@pytest.fixture
def author(conn) -> str:
    login = os.environ.get("EPL_LIVE_CHANGED_BY_LOGIN")
    if not login:
        pytest.skip("set EPL_LIVE_CHANGED_BY_LOGIN to the sandbox author login")
    return engine.resolve_changed_by(conn, login)


def test_apply_then_void_leaves_the_tables_as_they_were(conn, author) -> None:
    entry = loader.load().get("fee-template-create")
    values = _values(conn, author, _library_fees(conn))
    before = _counts(conn)
    try:
        applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert applied.committed, (applied.refused, applied.problems)
        assert applied.rows_changed == applied.rows_expected == 5
        assert _counts(conn) == {"CAFEETEMPLATE": before["CAFEETEMPLATE"] + 1,
                                 "CACONDITIONGROUP": before["CACONDITIONGROUP"] + 2,
                                 "CAFEETEMPLATEFEE": before["CAFEETEMPLATEFEE"] + 2}
        rows = _one(conn, "SELECT f.FEENAME, f.FEEORDER, c.NAME FROM CAFEETEMPLATEFEE f JOIN CAFEE c "
                          "ON c.CAFEEID = f.CAFEEID WHERE f.CAFEETEMPLATEID = %s ORDER BY f.FEEORDER",
                    (values["TemplateId"],))
        assert [(r[0], r[1], r[2]) for r in rows] == [
            (f["name"], f["fee_order"], f["library_fee"]) for f in values["Fees"]]
        assert _one(conn, "SELECT LASTCHANGEDBY FROM CAFEETEMPLATE WHERE CAFEETEMPLATEID = %s",
                    (values["TemplateId"],))[0][0] == author
        assert _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0
    finally:
        voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
    assert voided.committed, (voided.refused, voided.problems)
    assert _counts(conn) == before


def test_a_guard_that_throws_leaves_nothing_behind(conn, author) -> None:
    entry = loader.load().get("fee-template-create")
    values = _values(conn, author, _library_fees(conn))
    values["Fees"][1]["library_fee"] = "No such library fee " + uuid.uuid4().hex
    before = _counts(conn)
    out = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
    assert not out.committed and out.refused and "library fee" in out.refused.lower(), out
    assert _counts(conn) == before and _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0


def test_a_second_apply_with_the_same_name_is_refused_by_its_guard(conn, author) -> None:
    entry = loader.load().get("fee-template-create")
    values = _values(conn, author, _library_fees(conn))
    first = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
    assert first.committed, (first.refused, first.problems)
    try:
        again = {**values, "TemplateId": str(uuid.uuid4()),
                 "Fees": [{**f, "id": str(uuid.uuid4()), "group_id": str(uuid.uuid4())} for f in values["Fees"]]}
        out = _run(conn, entry, again, "apply", allow_draft_scripts=True, author=author)
        assert not out.committed and "already exists" in (out.refused or "")
    finally:
        assert _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author).committed


def test_get_object_state_reports_the_applied_template_and_then_nothing_after_the_void(conn, author) -> None:
    """Apply, confirm through the same pinned query `tyl_epl_db_object_get` runs, void, confirm it is gone."""
    from epl_delivery.db import library, object_state

    entry = loader.load().get("fee-template-create")
    values = _values(conn, author, _library_fees(conn))
    lib = library.load()

    def state() -> dict:
        sql, bound = lib.get(object_state.query_for("fee_template")).bind({"Key": values["Name"]})
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN TRAN")
            cursor.execute(sql, bound)
            columns = [d[0] for d in cursor.description]
            rows = [list(r) for r in cursor.fetchall()]
            cursor.execute("IF @@TRANCOUNT > 0 ROLLBACK")
        finally:
            cursor.close()
        return object_state.shape("fee_template", [{"columns": columns, "rows": rows}])

    assert state()["found"] is False
    assert _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author).committed
    try:
        found = state()
        assert found["found"] and found["objects"][0]["id"] == values["TemplateId"]
        assert found["objects"][0]["attributes"] == {"name": values["Name"]}
        assert found["objects"][0]["fees"] == [
            {"order": f["fee_order"], "display_name": f["name"], "library_fee_existing": f["library_fee"],
             "hidden": False, "online": True} for f in values["Fees"]]
    finally:
        assert _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author).committed
    assert state()["found"] is False


# --- the whole server, end to end -------------------------------------------------------------

def test_the_server_creates_and_voids_a_fee_template_from_an_approved_spec_item(conn, author, tmp_path) -> None:
    """A real client record, the real registry entry plus the author login, the real server and the sandbox."""
    import json
    from pathlib import Path

    import anyio
    import yaml
    from epl_delivery.config import server as config_server
    from epl_delivery.spec.store import FileSpecStore, Role
    from mcp import Client

    names = [r[0] for r in _one(conn, "SELECT TOP (3) NAME FROM CAFEE WHERE NAME NOT LIKE '%[^A-Za-z0-9 ]%' "
                                      "GROUP BY NAME HAVING COUNT(*) = 1 ORDER BY NAME")]
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "fence" / "items.json"
    library = dict(zip(["fee-fence-sample-permit", "fee-fence-sample-plan-review", "fee-fence-sample-technology"],
                       names, strict=True))
    template_name = f"ZZ P4 {uuid.uuid4().hex[:8]}"
    items = json.loads(fixture.read_text())
    for item in items:
        if item["id"] in library:
            item["attributes"].pop("library_fee_name", None)
            item["attributes"]["library_fee_existing"] = library[item["id"]]
        if item["id"] == "ft-fence-sample-fees":
            item["attributes"]["name"] = template_name
    record = tmp_path / "record"
    person = FileSpecStore(record, Role.person)
    for item in items:
        person.propose_item(item)
    for owner in ("tyler", "client"):
        ids = [i.id for i in person.list_items() if i.owner.value == owner and i.status.value == "proposed"]
        if ids:
            person.confirm(ids, as_owner=owner, by="Live Test")
    person.approve(by="Live Test")
    real = registry.load().get(ENV_ID)
    (record / "client.json").write_text(json.dumps({
        "client_id": "live-test", "environment_id": ENV_ID, "environment_kind": real.kind,
        "output_root": "clients/live-test/out"}))
    reg_path = tmp_path / "environments.yaml"
    reg_path.write_text(yaml.safe_dump({"environments": [
        {**real.model_dump(mode="json"), "changed_by_login": os.environ["EPL_LIVE_CHANGED_BY_LOGIN"]}]}))
    reg_path.chmod(0o644)
    srv = config_server.build_server(record, "configuration", reg_path)
    before = _counts(conn)
    args = {"environment_id": ENV_ID, "spec_item_id": "ft-fence-sample-fees", "spec_version": 1}

    def call(tool: str, arguments: dict) -> dict:
        async def go() -> dict:
            async with Client(srv) as client:
                result = await client.call_tool(tool, arguments)
                assert not result.is_error, result.content[0].text
                return json.loads(result.content[0].text)

        return anyio.run(go)

    created = call(config_server.TOOL_NAMES[0], args)
    try:
        assert created["committed"] and created["logged"], created
        assert created["rows_expected"] == created["rows_changed"] == 7
        assert _counts(conn) == {"CAFEETEMPLATE": before["CAFEETEMPLATE"] + 1,
                                 "CACONDITIONGROUP": before["CACONDITIONGROUP"] + 3,
                                 "CAFEETEMPLATEFEE": before["CAFEETEMPLATEFEE"] + 3}
        found = _one(conn, "SELECT COUNT(*) FROM CAFEETEMPLATE WHERE CAFEETEMPLATENAME = %s", (template_name,))
        assert found[0][0] == 1
        log = [json.loads(x) for x in (record / "change-log.jsonl").read_text().splitlines()]
        assert [e["change_set_id"] for e in log] == [created["change_set_id"]]
    finally:
        voided = call(config_server.TOOL_NAMES[1], {**args, "change_set_id": created["change_set_id"]})
    assert voided["committed"] and voided["voids"] == created["change_set_id"]
    assert _counts(conn) == before
    assert _one(conn, "SELECT COUNT(*) FROM CAFEETEMPLATE WHERE CAFEETEMPLATENAME = %s", (template_name,))[0][0] == 0
    audit = [json.loads(x) for x in (record / "audit" / "epl-config.jsonl").read_text().splitlines()]
    assert [a["outcome"] for a in audit] == ["ok", "ok"]


# --- workflow-create (Phase 4b) ----------------------------------------------------------------------

WF_TABLES = ("WFTEMPLATE", "WFTEMPLATESTEP", "WFTEMPLATESTEPACTION")


def _wf_counts(conn) -> dict[str, int]:
    return {t: _one(conn, f"SELECT COUNT(*) FROM {t}")[0][0] for t in WF_TABLES}


def _library_steps(conn) -> list[str]:
    rows = _one(conn, "SELECT TOP (2) NAME FROM WFSTEP WHERE NAME NOT LIKE '%[^A-Za-z0-9 ]%' "
                      "GROUP BY NAME HAVING COUNT(*) = 1 ORDER BY NAME")
    assert len(rows) == 2, "the sandbox needs two library workflow steps with unique plain names"
    return [r[0] for r in rows]


def _library_actions(conn) -> list[tuple[str, str]]:
    rows = _one(conn, "SELECT TOP (3) a.NAME, t.NAME FROM WFACTION a JOIN WFACTIONTYPE t "
                      "ON t.WFACTIONTYPEID = a.WFACTIONTYPEID WHERE a.NAME NOT LIKE '%[^A-Za-z0-9 ]%' "
                      "GROUP BY a.NAME, t.NAME HAVING COUNT(*) = 1 ORDER BY a.NAME")
    assert len(rows) == 3, "the sandbox needs three library workflow actions with unique plain names"
    return [(r[0], r[1]) for r in rows]


def _wf_values(conn, author: str) -> dict:
    steps, actions = _library_steps(conn), _library_actions(conn)
    step_ids = [str(uuid.uuid4()), str(uuid.uuid4())]
    return {
        "WorkflowId": str(uuid.uuid4()), "ChangedBy": author, "Name": f"ZZ P4 {uuid.uuid4().hex[:8]}",
        "Steps": [{"id": step_ids[i], "step": steps[i], "sort": i + 1} for i in range(2)],
        "Actions": [{"id": str(uuid.uuid4()), "step_id": step_ids[0 if i < 2 else 1], "action": name,
                     "action_type": kind, "sort": i + 1 if i < 2 else 1, "auto_receive": i % 2, "auto_fill": 1}
                    for i, (name, kind) in enumerate(actions)]}


def test_workflow_apply_then_void_leaves_the_tables_as_they_were(conn, author) -> None:
    entry = loader.load().get("workflow-create")
    values = _wf_values(conn, author)
    before = _wf_counts(conn)
    try:
        applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert applied.committed, (applied.refused, applied.problems)
        assert applied.rows_changed == applied.rows_expected == 6
        assert _wf_counts(conn) == {"WFTEMPLATE": before["WFTEMPLATE"] + 1,
                                    "WFTEMPLATESTEP": before["WFTEMPLATESTEP"] + 2,
                                    "WFTEMPLATESTEPACTION": before["WFTEMPLATESTEPACTION"] + 3}
        rows = _one(conn, "SELECT s.NAME, ts.SORTORDER FROM WFTEMPLATESTEP ts JOIN WFSTEP s ON s.WFSTEPID = "
                          "ts.WFSTEPID WHERE ts.WFTEMPLATEID = %s ORDER BY ts.SORTORDER", (values["WorkflowId"],))
        assert [(r[0], r[1]) for r in rows] == [(s["step"], s["sort"]) for s in values["Steps"]]
        assert _one(conn, "SELECT LASTCHANGEDBY, WFENTITYID FROM WFTEMPLATE WHERE WFTEMPLATEID = %s",
                    (values["WorkflowId"],))[0] == (author, 1)
        assert _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0
    finally:
        voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
    assert voided.committed, (voided.refused, voided.problems)
    assert _wf_counts(conn) == before


@pytest.mark.parametrize("break_it, expected", [
    (lambda v: v["Steps"][1].update(step="No such library step " + uuid.uuid4().hex), "library step"),
    (lambda v: v["Actions"][0].update(action="No such library action " + uuid.uuid4().hex), "library action"),
    (lambda v: v["Actions"][0].update(action_type="Stop Workflow"), "library action"),
    (lambda v: v["Actions"][2].update(step_id=str(uuid.uuid4())), "not in the step list"),
])
def test_a_workflow_guard_that_throws_leaves_nothing_behind(conn, author, break_it, expected) -> None:
    entry = loader.load().get("workflow-create")
    values = _wf_values(conn, author)
    break_it(values)
    before = _wf_counts(conn)
    out = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
    assert not out.committed and out.refused and expected in out.refused.lower(), out
    assert _wf_counts(conn) == before and _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0


def test_an_ambiguous_library_name_is_refused(conn, author) -> None:
    rows = _one(conn, "SELECT TOP (1) NAME FROM WFSTEP GROUP BY NAME HAVING COUNT(*) > 1")
    if not rows:
        pytest.skip("the sandbox has no library step name used twice")
    entry = loader.load().get("workflow-create")
    values = _wf_values(conn, author)
    values["Steps"][0]["step"] = rows[0][0]
    before = _wf_counts(conn)
    out = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
    assert not out.committed and "ambiguous" in (out.refused or ""), out
    assert _wf_counts(conn) == before


def test_get_object_state_reports_the_applied_workflow_and_then_nothing_after_the_void(conn, author) -> None:
    from epl_delivery.db import library, object_state

    entry = loader.load().get("workflow-create")
    values = _wf_values(conn, author)
    lib = library.load()

    def state() -> dict:
        sql, bound = lib.get(object_state.query_for("workflow")).bind({"Key": values["Name"]})
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN TRAN")
            cursor.execute(sql, bound)
            columns = [d[0] for d in cursor.description]
            rows = [list(r) for r in cursor.fetchall()]
            cursor.execute("IF @@TRANCOUNT > 0 ROLLBACK")
        finally:
            cursor.close()
        return object_state.shape("workflow", [{"columns": columns, "rows": rows}])

    assert state()["found"] is False
    assert _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author).committed
    try:
        found = state()
        assert found["found"] and found["objects"][0]["id"] == values["WorkflowId"]
        got = [(s["order"], s["name"], [(a["name"], a["action_type"], a["auto_receive"]) for a in s["actions"]])
               for s in found["objects"][0]["steps"]]
        want = [(s["sort"], s["step"], [(a["action"], a["action_type"], bool(a["auto_receive"]))
                                        for a in sorted(values["Actions"], key=lambda a: a["sort"])
                                        if a["step_id"] == s["id"]]) for s in values["Steps"]]
        assert got == want
    finally:
        assert _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author).committed
    assert state()["found"] is False


# --- permit-type-create (Phase 4b) -------------------------------------------------------------------

PT_TABLES = ("PMPERMITTYPE", "PMPERMITWORKCLASS", "PMPERMITTYPEWORKCLASS", "PMCONTACTTYPEREF", "ROLERECORDTYPEXREF")


def _pt_counts(conn) -> dict[str, int]:
    return {t: _one(conn, f"SELECT COUNT(*) FROM {t}")[0][0] for t in PT_TABLES}


def _clone_source(conn) -> str:
    rows = _one(conn, "SELECT TOP (1) NAME FROM PMPERMITTYPE WHERE NAME NOT LIKE '%[^A-Za-z0-9 ]%' "
                      "GROUP BY NAME HAVING COUNT(*) = 1 ORDER BY NAME")
    assert rows, "the sandbox needs a permit type with a unique plain name"
    return rows[0][0]


def _existing_work_class(conn) -> str:
    rows = _one(conn, "SELECT TOP (1) NAME FROM PMPERMITWORKCLASS WHERE NAME NOT LIKE '%[^A-Za-z0-9 ]%' "
                      "GROUP BY NAME HAVING COUNT(*) = 1 ORDER BY NAME")
    assert rows, "the sandbox needs a work class with a unique plain name"
    return rows[0][0]


def _contact_types(conn) -> list[str]:
    rows = _one(conn, "SELECT TOP (2) NAME FROM LANDMANAGEMENTCONTACTTYPE ORDER BY NAME")
    assert len(rows) == 2
    return [r[0] for r in rows]


class _Prereqs:
    """A throwaway workflow and fee template the permit type can link, removed again at the end."""

    def __init__(self, conn, author: str) -> None:
        self.conn, self.author = conn, author
        self.workflow = _wf_values(conn, author)
        self.fees = _values(conn, author, _library_fees(conn))
        self.cat = loader.load()

    def __enter__(self) -> _Prereqs:
        wf = _run(self.conn, self.cat.get("workflow-create"), self.workflow, "apply",
                        allow_draft_scripts=True, author=self.author)
        assert wf.committed, (wf.refused, wf.problems)
        ft = _run(self.conn, self.cat.get("fee-template-create"), self.fees, "apply",
                        allow_draft_scripts=True, author=self.author)
        assert ft.committed, (ft.refused, ft.problems)
        return self

    def __exit__(self, *exc) -> None:
        voids = [_run(self.conn, self.cat.get("fee-template-create"), self.fees, "rollback",
                      allow_draft_scripts=True, author=self.author),
                 _run(self.conn, self.cat.get("workflow-create"), self.workflow, "rollback",
                      allow_draft_scripts=True, author=self.author)]
        for out in voids:  # a throwaway row left in the sandbox is a failure, not something to skip
            assert out.committed, (out.refused, out.problems)


NARRATIVE = "ZZ P4 narrative that must reach only a work class this operation creates."


def _pt_values(conn, author: str, pre: _Prereqs) -> dict:
    existing, fresh = _existing_work_class(conn), f"ZZ P4 {uuid.uuid4().hex[:8]}"
    contacts = _contact_types(conn)
    classes = []
    for name in (existing, fresh):
        classes.append({"id": str(uuid.uuid4()), "link_id": str(uuid.uuid4()), "name": name,
                        "workflow_id": pre.workflow["WorkflowId"], "fee_template_id": pre.fees["TemplateId"],
                        "layout_id": "", "online_layout_id": "", "internet": 1, "address_required": 0,
                        "cap_application_type": 2, "description": NARRATIVE})
    return {"PermitTypeId": str(uuid.uuid4()), "ChangedBy": author, "Name": f"ZZ P4 {uuid.uuid4().hex[:8]}",
            "Prefix": "ZZ" + uuid.uuid4().hex[:6].upper(), "CloneFrom": _clone_source(conn), "Days": 90,
            "DaysFromInspection": 30, "Online": 1, "FriendlyName": "ZZ P4 friendly",
            "DefaultStatus": "Submitted", "DefaultOnlineStatus": "Submitted - Online", "WorkClasses": classes,
            "Contacts": [{"id": str(uuid.uuid4()), "link_id": w["link_id"], "contact_type": t}
                         for w in classes for t in contacts]}


def test_permit_type_apply_then_void_leaves_the_tables_as_they_were(conn, author) -> None:
    entry = loader.load().get("permit-type-create")
    before = _pt_counts(conn)
    queue_mark = _one(conn, "SELECT ISNULL(MAX(CACHECLEARQUEUEID), 0) FROM CACHECLEARQUEUE")[0][0]
    roles = _one(conn, "SELECT COUNT(*) FROM ROLES")[0][0]
    with _Prereqs(conn, author) as pre:
        values = _pt_values(conn, author, pre)
        reused = values["WorkClasses"][0]["name"]
        reused_description = _one(conn, "SELECT DESCRIPTION FROM PMPERMITWORKCLASS WHERE NAME = %s", (reused,))[0][0]
        try:
            applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
            assert applied.committed, (applied.refused, applied.problems)
            descriptions = dict(_one(conn, "SELECT NAME, DESCRIPTION FROM PMPERMITWORKCLASS WHERE NAME IN (%s, %s)",
                                     (reused, values["WorkClasses"][1]["name"])))
            assert descriptions[values["WorkClasses"][1]["name"]] == NARRATIVE  # created: the narrative is written
            assert descriptions[reused] == reused_description  # reused: its own description is left alone
            statuses = _one(conn, "SELECT s.NAME, w.NAME FROM PMPERMITTYPE t "
                                  "JOIN PMPERMITSTATUS s ON s.PMPERMITSTATUSID = t.DEFAULTPMPERMITSTATUSID "
                                  "JOIN PMPERMITSTATUS w ON w.PMPERMITSTATUSID = t.DEFAULTWEBPMPERMITSTATUSID "
                                  "WHERE t.PMPERMITTYPEID = %s", (values["PermitTypeId"],))[0]
            assert tuple(statuses) == ("Submitted", "Submitted - Online")
            cap = _one(conn, "SELECT DISTINCT PMPERMITCAPAPPLICATIONTYPEID FROM PMPERMITTYPEWORKCLASS "
                             "WHERE PMPERMITTYPEID = %s", (values["PermitTypeId"],))
            assert [r[0] for r in cap] == [2]
            now = _pt_counts(conn)
            assert now == {"PMPERMITTYPE": before["PMPERMITTYPE"] + 1,
                           "PMPERMITWORKCLASS": before["PMPERMITWORKCLASS"] + 1,  # one reused, one created
                           "PMPERMITTYPEWORKCLASS": before["PMPERMITTYPEWORKCLASS"] + 2,
                           "PMCONTACTTYPEREF": before["PMCONTACTTYPEREF"] + 4,
                           "ROLERECORDTYPEXREF": before["ROLERECORDTYPEXREF"] + roles}
            assert applied.rows_changed == applied.rows_expected == 1 + 1 + 2 + 4 + roles
            t = _one(conn, "SELECT NAME, PERMITPREFIX, DAYSUNTILEXPIRE, UNLIMITED, DAYSUNTILEXPIREFROMLASTINSPECT, "
                           "ALLOWINTERNETSUBMISSION, FRIENDLYNAME, LASTCHANGEDBY, LASTNUMBER FROM PMPERMITTYPE "
                           "WHERE PMPERMITTYPEID = %s", (values["PermitTypeId"],))[0]
            assert tuple(t) == (values["Name"], values["Prefix"], 90, False, 30, True, "ZZ P4 friendly", author, 0)
            copied = _one(conn, "SELECT COUNT(*) FROM PMPERMITTYPE n JOIN PMPERMITTYPE s ON s.NAME = %s "
                                "WHERE n.PMPERMITTYPEID = %s AND ISNULL(n.TABLENAME, '') = ISNULL(s.TABLENAME, '') "
                                "AND ISNULL(n.PMPERMITGROUPID, '') = ISNULL(s.PMPERMITGROUPID, '')",
                          (values["CloneFrom"], values["PermitTypeId"]))
            assert copied[0][0] == 1
            links = _one(conn, "SELECT w.NAME, l.WFTEMPLATEID, l.CAFEETEMPLATEID, l.CUSTOMFIELDLAYOUTID, "
                               "l.INTERNETFLAG FROM PMPERMITTYPEWORKCLASS l JOIN PMPERMITWORKCLASS w "
                               "ON w.PMPERMITWORKCLASSID = l.PMPERMITWORKCLASSID "
                               "WHERE l.PMPERMITTYPEID = %s ORDER BY w.NAME",
                         (values["PermitTypeId"],))
            assert sorted((r[0], r[1], r[2], r[3], r[4]) for r in links) == sorted(
                (w["name"], pre.workflow["WorkflowId"], pre.fees["TemplateId"], None, True)
                for w in values["WorkClasses"])
            assert _one(conn, "SELECT COUNT(*) FROM ROLERECORDTYPEXREF WHERE RECORDTYPEID = %s AND "
                              "MODULERECORDTYPEID = 1", (values["PermitTypeId"],))[0][0] == roles
            # One role cache clear row per role, as the Admin UI queues them when a permit type is saved.
            queued = _one(conn, "SELECT COUNT(*), COUNT(DISTINCT ADDITIONALID) FROM CACHECLEARQUEUE WHERE "
                                "CACHECLEARQUEUEID > %s AND CREATEDBYBUSINESSOBJECT = 'Role' AND "
                                "CACHECLEARAREAID = 3", (queue_mark,))[0]
            assert tuple(queued) == (roles, roles)
            assert _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0
        finally:
            voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
        assert voided.committed, (voided.refused, voided.problems)
        assert voided.rows_changed == voided.rows_expected == 1 + 1 + 2 + 4 + roles
        total = _one(conn, "SELECT COUNT(*) FROM CACHECLEARQUEUE WHERE CACHECLEARQUEUEID > %s", (queue_mark,))[0][0]
        assert total == 2 * roles  # the void queues the roles again
        assert _pt_counts(conn) == before


def _object_state(conn, kind: str, key: str) -> dict:
    """The same pinned query and shaper `tyl_epl_db_object_get` runs."""
    from epl_delivery.db import library, object_state

    sql, bound = library.load().get(object_state.query_for(kind)).bind({"Key": key})
    cursor = conn.cursor()
    try:
        cursor.execute("BEGIN TRAN")
        cursor.execute(sql, bound)
        columns = [d[0] for d in cursor.description]
        rows = [list(r) for r in cursor.fetchall()]
        cursor.execute("IF @@TRANCOUNT > 0 ROLLBACK")
    finally:
        cursor.close()
    return object_state.shape(kind, [{"columns": columns, "rows": rows}])


def test_get_object_state_reports_the_applied_permit_type_and_then_nothing_after_the_void(conn, author) -> None:
    entry = loader.load().get("permit-type-create")
    with _Prereqs(conn, author) as pre:
        values = _pt_values(conn, author, pre)
        assert _object_state(conn, "permit_type", values["Name"])["found"] is False
        assert _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author).committed
        try:
            found = _object_state(conn, "permit_type", values["Name"])
            assert found["found"] and found["objects"][0]["id"] == values["PermitTypeId"]
            obj = found["objects"][0]
            assert obj["attributes"] | {"contact_types": None} == {
                "name": values["Name"], "prefix": values["Prefix"], "days_until_expire": 90, "no_expiry": False,
                "days_until_expire_from_last_inspection": 30, "available_online": True,
                "description": "ZZ P4 friendly", "default_status_existing": obj["attributes"][
                    "default_status_existing"], "default_online_status_existing": obj["attributes"][
                    "default_online_status_existing"], "contact_types": None}
            assert obj["attributes"]["contact_types"] == sorted({c["contact_type"] for c in values["Contacts"]})
            assert [(w["name"], w["workflow"], w["fee_template"], w["custom_field_layout"], w["allow_online"])
                    for w in obj["work_classes"]] == sorted(
                (w["name"], pre.workflow["Name"], pre.fees["Name"], None, True) for w in values["WorkClasses"])
            by_id = _object_state(conn, "permit_type", values["PermitTypeId"])
            assert by_id["objects"][0]["id"] == values["PermitTypeId"]
        finally:
            voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
        assert voided.committed
        assert _object_state(conn, "permit_type", values["Name"])["found"] is False


@pytest.mark.parametrize("break_it, expected", [
    (lambda v: v.update(CloneFrom="No such type " + uuid.uuid4().hex[:8]), "copy settings from"),
    (lambda v: v.update(DefaultStatus="No such status " + uuid.uuid4().hex[:8]), "default permit status"),
    (lambda v: v["WorkClasses"][0].update(workflow_id=str(uuid.uuid4())), "workflow template does not exist"),
    (lambda v: v["WorkClasses"][0].update(fee_template_id=str(uuid.uuid4())), "fee template does not exist"),
    (lambda v: v["WorkClasses"][0].update(layout_id=str(uuid.uuid4())), "layout does not exist"),
    (lambda v: v["Contacts"][0].update(contact_type="No such contact " + uuid.uuid4().hex[:8]), "contact type"),
])
def test_a_permit_type_guard_that_throws_leaves_nothing_behind(conn, author, break_it, expected) -> None:
    entry = loader.load().get("permit-type-create")
    with _Prereqs(conn, author) as pre:
        values = _pt_values(conn, author, pre)
        break_it(values)
        before = _pt_counts(conn)
        out = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert not out.committed and out.refused and expected in out.refused.lower(), out
        assert _pt_counts(conn) == before and _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0


def test_a_permit_type_that_already_has_the_name_or_prefix_is_refused(conn, author) -> None:
    entry = loader.load().get("permit-type-create")
    with _Prereqs(conn, author) as pre:
        values = _pt_values(conn, author, pre)
        values["Name"] = _clone_source(conn)
        before = _pt_counts(conn)
        out = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert not out.committed and "already exists" in (out.refused or ""), out
        assert _pt_counts(conn) == before


# --- custom-field-layout-create (Phase 4b) ----------------------------------------------------------------

CF_TABLES = ("CUSTOMFIELDLAYOUT", "CUSTOMFIELD", "CUSTOMFIELDOBJECT", "CUSTOMFIELDPICKLIST", "CUSTOMFIELDPICKLISTITEM")
SAVER = "CUSTOMSAVERPERMITMANAGEMENT"


def _cf_counts(conn) -> dict[str, int]:
    counts = {t: _one(conn, f"SELECT COUNT(*) FROM {t}")[0][0] for t in CF_TABLES}
    counts[SAVER + " columns"] = _one(conn, "SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = %s",
                                      (SAVER,))[0][0]
    return counts


def _combo_template(conn) -> tuple[str, int]:
    """An active combo box template with a unique name and at least one active value: (name, active values)."""
    rows = _one(conn, "SELECT TOP (1) t.TEMPLATENAME, (SELECT COUNT(*) FROM CUSTOMFIELDTEMPLATEITEM i "
                      "WHERE i.FKGCUSTOMFIELDTEMPLATE = t.GCUSTOMFIELDTEMPLATE AND i.ISRETIRE = 0) "
                      "FROM CUSTOMFIELDTEMPLATE t WHERE t.FKCUSTOMFIELDLAYOUTCONTROLTYPE = 2 AND t.ISACTIVE = 1 "
                      "AND (SELECT COUNT(*) FROM CUSTOMFIELDTEMPLATE x WHERE x.TEMPLATENAME = t.TEMPLATENAME) = 1 "
                      "AND EXISTS (SELECT 1 FROM CUSTOMFIELDTEMPLATEITEM i WHERE "
                      "i.FKGCUSTOMFIELDTEMPLATE = t.GCUSTOMFIELDTEMPLATE AND i.ISRETIRE = 0) ORDER BY t.TEMPLATENAME")
    assert rows, "the sandbox needs an active combo box template with a unique name and values"
    return rows[0][0], rows[0][1]


def _layout_values(conn, author: str, template: str) -> dict:
    tag = uuid.uuid4().hex[:8]
    fields = [
        {"id": str(uuid.uuid4()), "picklist_id": str(uuid.uuid4()), "name": f"ZZP4Height{tag}", "label": "ZZ P4 Height",
         "control_type": 1, "field_type": 4, "template": "", "top": 10, "height": 60, "order": 1},
        {"id": str(uuid.uuid4()), "picklist_id": str(uuid.uuid4()), "name": f"ZZP4Material{tag}",
         "label": "ZZ P4 Material", "control_type": 2, "field_type": 5, "template": template, "top": 80,
         "height": 57, "order": 2}]
    return {"LayoutId": str(uuid.uuid4()), "ChangedBy": author, "Name": f"ZZ P4 {tag}", "Height": 500,
            "Fields": fields,
            "Columns": [{"name": fields[0]["name"], "type": "int"},
                        {"name": fields[1]["name"], "type": "nvarchar(36)"}]}


def _column(conn, name: str):
    rows = _one(conn, "SELECT DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, IS_NULLABLE FROM INFORMATION_SCHEMA.COLUMNS "
                      "WHERE TABLE_NAME = %s AND COLUMN_NAME = %s", (SAVER, name))
    return tuple(rows[0]) if rows else None


def test_layout_apply_then_void_leaves_the_tables_and_columns_as_they_were(conn, author) -> None:
    entry = loader.load().get("custom-field-layout-create")
    template, items = _combo_template(conn)
    values = _layout_values(conn, author, template)
    before = _cf_counts(conn)
    try:
        applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert applied.committed, (applied.refused, applied.problems)
        now = _cf_counts(conn)
        assert now == {"CUSTOMFIELDLAYOUT": before["CUSTOMFIELDLAYOUT"] + 1, "CUSTOMFIELD": before["CUSTOMFIELD"] + 2,
                       "CUSTOMFIELDOBJECT": before["CUSTOMFIELDOBJECT"] + 2,
                       "CUSTOMFIELDPICKLIST": before["CUSTOMFIELDPICKLIST"] + 1,
                       "CUSTOMFIELDPICKLISTITEM": before["CUSTOMFIELDPICKLISTITEM"] + items,
                       SAVER + " columns": before[SAVER + " columns"] + 2}
        assert applied.rows_changed == applied.rows_expected == 1 + 2 + 2 + 1 + items
        assert applied.ddl == [f"add_column {SAVER}.{values['Columns'][0]['name']} int",
                               f"add_column {SAVER}.{values['Columns'][1]['name']} nvarchar(36)"]
        assert _column(conn, values["Columns"][0]["name"]) == ("int", None, "YES")
        assert _column(conn, values["Columns"][1]["name"]) == ("nvarchar", 36, "YES")
        layout = _one(conn, "SELECT SNAME, CUSTOMFIELDMODULEID, ISVERSION2, HEIGHT, LASTCHANGEDBY "
                            "FROM CUSTOMFIELDLAYOUT WHERE GCUSTOMFIELDLAYOUTS = %s", (values["LayoutId"],))[0]
        assert tuple(layout) == (values["Name"], 2, False, 500, author)
        controls = _one(conn, "SELECT o.FKCUSTOMFIELDLAYOUTCONTROLTYPE, f.FKICUSTOMFIELDTYPE, f.SFIELDNAME, o.FTOPPOS, "
                              "f.BISPICKLIST FROM CUSTOMFIELDOBJECT o JOIN CUSTOMFIELD f ON f.GCUSTOMFIELD = "
                              "o.FKGCUSTOMFIELD WHERE o.FKGCUSTOMFIELDLAYOUT = %s ORDER BY o.IPOSITION",
                        (values["LayoutId"],))
        assert [tuple(r) for r in controls] == [
            (1, 4, values["Fields"][0]["name"], 10, False), (2, 5, values["Fields"][1]["name"], 80, True)]
        assert _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0
    finally:
        voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
    assert voided.committed, (voided.refused, voided.problems)
    assert voided.rows_changed == voided.rows_expected == 1 + 2 + 2 + 1 + items
    assert _cf_counts(conn) == before
    assert _column(conn, values["Columns"][0]["name"]) is None


@pytest.mark.parametrize("break_it, expected", [
    (lambda v: v.update(Name="__existing__"), "already exists"),
    (lambda v: v["Fields"][1].update(template="No such template " + uuid.uuid4().hex[:8]), "combo box template"),
    (lambda v: v["Fields"][0].update(name="__existing_field__"), "already used by an existing custom field"),
    (lambda v: v["Columns"][0].update(name="__existing_column__"), "already a storage column"),
])
def test_a_layout_guard_that_throws_leaves_nothing_behind(conn, author, break_it, expected) -> None:
    entry = loader.load().get("custom-field-layout-create")
    template, _ = _combo_template(conn)
    values = _layout_values(conn, author, template)
    break_it(values)
    if values["Name"] == "__existing__":
        values["Name"] = _one(conn, "SELECT TOP (1) SNAME FROM CUSTOMFIELDLAYOUT")[0][0][:50]
    if values["Fields"][0]["name"] == "__existing_field__":
        values["Fields"][0]["name"] = _one(conn, "SELECT TOP (1) SFIELDNAME FROM CUSTOMFIELD "
                                                 "WHERE LEN(SFIELDNAME) < 50")[0][0]
        values["Columns"][0]["name"] = f"ZZP4Free{uuid.uuid4().hex[:8]}"
    if values["Columns"][0]["name"] == "__existing_column__":
        values["Columns"][0]["name"] = _one(conn, "SELECT TOP (1) COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE "
                                                  "TABLE_NAME = %s AND COLUMN_NAME LIKE '[A-Za-z]%%' "
                                                  "AND COLUMN_NAME NOT LIKE '%%[^A-Za-z0-9]%%'", (SAVER,))[0][0]
    before = _cf_counts(conn)
    out = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
    assert not out.committed and expected in (out.refused or ""), (out.refused, out.problems)
    assert _cf_counts(conn) == before and _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0


def test_get_object_state_reports_the_applied_layout_and_then_nothing_after_the_void(conn, author) -> None:
    entry = loader.load().get("custom-field-layout-create")
    template, _ = _combo_template(conn)
    values = _layout_values(conn, author, template)
    assert _object_state(conn, "custom_field_layout", values["Name"])["found"] is False
    assert _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author).committed
    try:
        found = _object_state(conn, "custom_field_layout", values["Name"])
        assert found["found"] and found["objects"][0]["id"] == values["LayoutId"]
        assert found["objects"][0]["fields"] == [
            {"order": 1, "label": "ZZ P4 Height", "database_name": values["Fields"][0]["name"],
             "control_type": "Text Box", "field_type": "Whole Number", "pick_list_existing": None},
            {"order": 2, "label": "ZZ P4 Material", "database_name": values["Fields"][1]["name"],
             "control_type": "Combo Box", "field_type": "Text", "pick_list_existing": template}]
        assert _object_state(conn, "custom_field_layout", values["LayoutId"])["found"] is True
    finally:
        voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
    assert voided.committed
    assert _object_state(conn, "custom_field_layout", values["Name"])["found"] is False


def test_the_server_creates_and_voids_a_layout_with_its_columns_from_an_approved_spec_item(conn, author,
                                                                                         tmp_path) -> None:
    """The DDL path through the real server: the approved item becomes fields and columns, and the void drops them."""
    import json
    from pathlib import Path

    import anyio
    import yaml
    from epl_delivery.config import server as config_server
    from epl_delivery.spec.store import FileSpecStore, Role
    from mcp import Client

    template, _ = _combo_template(conn)
    tag = uuid.uuid4().hex[:8]
    items = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "fence" / "items.json").read_text())
    source = {"type": "document", "reference": "live test", "captured": "2026-12-04"}
    for item in items:
        if item["id"] == "lay-fence-sample":
            item["attributes"]["name"] = f"ZZ P4 {tag}"
        if item["id"] == "cf-fence-material":
            item["attributes"].pop("pick_list")
            item["attributes"].update(pick_list_existing=template, required=False, database_name=f"ZZP4Mat{tag}")
    items.append({"id": "cf-fence-height", "kind": "custom_field", "source": source, "confidence": "high",
                  "owner": "client", "process": "Fence permitting",
                  "attributes": {"layout": "lay-fence-sample", "label": "ZZ P4 Height", "control_type": "Text Box",
                                 "field_type": "Whole Number", "database_name": f"ZZP4Hgt{tag}"}})
    record = tmp_path / "record"
    person = FileSpecStore(record, Role.person)
    for item in items:
        person.propose_item(item)
    for owner in ("tyler", "client"):
        ids = [i.id for i in person.list_items() if i.owner.value == owner and i.status.value == "proposed"]
        if ids:
            person.confirm(ids, as_owner=owner, by="Live Test")
    person.approve(by="Live Test")
    real = registry.load().get(ENV_ID)
    (record / "client.json").write_text(json.dumps({
        "client_id": "live-test", "environment_id": ENV_ID, "environment_kind": real.kind,
        "output_root": "clients/live-test/out"}))
    reg_path = tmp_path / "environments.yaml"
    reg_path.write_text(yaml.safe_dump({"environments": [
        {**real.model_dump(mode="json"), "changed_by_login": os.environ["EPL_LIVE_CHANGED_BY_LOGIN"]}]}))
    reg_path.chmod(0o644)
    srv = config_server.build_server(record, "configuration", reg_path)
    args = {"environment_id": ENV_ID, "spec_item_id": "lay-fence-sample", "spec_version": 1}
    before = _cf_counts(conn)

    def call(tool: str, arguments: dict) -> dict:
        async def go() -> dict:
            async with Client(srv) as client:
                result = await client.call_tool(tool, arguments)
                assert not result.is_error, result.content[0].text
                return json.loads(result.content[0].text)

        return anyio.run(go)

    def call_retrying(tool: str, arguments: dict) -> dict:
        for attempt in range(6):
            out = call(tool, arguments)
            if out["committed"] or "try again" not in out.get("message", "") or attempt == 5:
                return out
            time.sleep(2)

    created = call_retrying(config_server.TOOL_NAMES[0], args)
    try:
        assert created["committed"] and created["logged"], created
        assert _column(conn, f"ZZP4Hgt{tag}") == ("int", None, "YES")
        assert _column(conn, f"ZZP4Mat{tag}") == ("nvarchar", 36, "YES")
        assert _cf_counts(conn)[SAVER + " columns"] == before[SAVER + " columns"] + 2
    finally:
        voided = call_retrying(config_server.TOOL_NAMES[1], {**args, "change_set_id": created["change_set_id"]})
    assert voided["committed"] and voided["voids"] == created["change_set_id"]
    assert _cf_counts(conn) == before and _column(conn, f"ZZP4Hgt{tag}") is None


# --- library-fee-create (Phase 4d) -------------------------------------------------------------------

FEE_TABLES = ("CAFEE", "CAFEESETUP", "CAMODULEFEEXREF", "CAFEEGLACCOUNTXREF")
FEE_IGNORED = {"CAFEEID", "NAME", "DESCRIPTION", "LASTCHANGEDON", "LASTCHANGEDBY", "ROWVERSION", "NOTES"}
SETUP_IGNORED = {"CAFEESETUPID", "CAFEEID", "CASCHEDULEID", "AMOUNT", "MINIMUMAMOUNT", "MAXIMUMAMOUNT",
                 "LASTCHANGEDON", "LASTCHANGEDBY", "ROWVERSION"}


def _fee_counts(conn) -> dict[str, int]:
    return {t: _one(conn, f"SELECT COUNT(*) FROM {t}")[0][0] for t in FEE_TABLES}


def _fee_values(author: str, **changes) -> dict:
    values = {"FeeId": str(uuid.uuid4()), "SetupId": str(uuid.uuid4()), "ChangedBy": author,
              "Name": f"ZZ P4 {uuid.uuid4().hex[:8]}", "ComputationType": 3, "Amount": "75.00", "Minimum": "0.00",
              "Maximum": "0.00", "EffectiveDate": "", "GlDebit": "", "GlCredit": "",
              "Modules": [{"id": str(uuid.uuid4()), "module": 2}]}
    values.update(changes)
    return values


def _row(conn, table: str, key: str, value: str) -> dict:
    cursor = conn.cursor()
    try:
        cursor.execute(f"SELECT * FROM {table} WHERE {key} = %s", (value,))
        columns = [d[0] for d in cursor.description]
        rows = cursor.fetchall()
    finally:
        cursor.close()
    assert len(rows) == 1, (table, len(rows))
    return dict(zip(columns, rows[0], strict=True))


def _reference_fee(conn) -> str | None:
    """An existing Fixed fee the setup API made (the fence-1 fee), when this sandbox has one."""
    rows = _one(conn, "SELECT CAFEEID FROM CAFEE WHERE NAME = 'Fence Permit Fee' AND CACOMPUTATIONTYPEID = 3")
    return rows[0][0] if len(rows) == 1 else None


def test_a_library_fee_is_applied_and_voided_with_every_row_the_application_writes(conn, author) -> None:
    entry = loader.load().get("library-fee-create")
    values = _fee_values(author)
    before = _fee_counts(conn)
    methods = _one(conn, "SELECT COUNT(*) FROM CAPAYMENTMETHOD")[0][0]
    try:
        applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert applied.committed, (applied.refused, applied.problems)
        assert applied.rows_changed == 1 + 1 + 1 + methods
        assert _fee_counts(conn) == {"CAFEE": before["CAFEE"] + 1, "CAFEESETUP": before["CAFEESETUP"] + 1,
                                     "CAMODULEFEEXREF": before["CAMODULEFEEXREF"] + 1,
                                     "CAFEEGLACCOUNTXREF": before["CAFEEGLACCOUNTXREF"] + methods}
        fee = _row(conn, "CAFEE", "CAFEEID", values["FeeId"])
        assert (fee["NAME"], fee["ACTIVE"], fee["CACOMPUTATIONTYPEID"], fee["LASTCHANGEDBY"]) == (
            values["Name"], True, 3, author)
        setup = _row(conn, "CAFEESETUP", "CAFEEID", values["FeeId"])
        assert (float(setup["AMOUNT"]), float(setup["MINIMUMAMOUNT"]), setup["CASCHEDULEID"]) == (75.0, 0.0, None)
        placeholder = _one(conn, "SELECT GLACCOUNTID FROM GLACCOUNT WHERE ACCOUNTNUMBER = 'PENDING ASSIGNMENT'")[0][0]
        gl = _one(conn, "SELECT DEBITGLACCOUNTID, CREDITGLACCOUNTID, PERCENTAGE FROM CAFEEGLACCOUNTXREF "
                        "WHERE CAFEEID = %s", (values["FeeId"],))
        assert len(gl) == methods
        assert all(r[0] == placeholder and r[1] == placeholder and float(r[2]) == 100.0 for r in gl)
        assert _one(conn, "SELECT CAMODULEID FROM CAMODULEFEEXREF WHERE CAFEEID = %s", (values["FeeId"],))[0][0] == 2
        # Every column the operation does not set equals the one the setup API wrote for a Fixed fee.
        reference = _reference_fee(conn)
        if reference:
            ref_fee = _row(conn, "CAFEE", "CAFEEID", reference)
            assert {k: v for k, v in fee.items() if k not in FEE_IGNORED} == \
                   {k: v for k, v in ref_fee.items() if k not in FEE_IGNORED}
            ref_setup = _row(conn, "CAFEESETUP", "CAFEEID", reference)
            assert {k: v for k, v in setup.items() if k not in SETUP_IGNORED} == \
                   {k: v for k, v in ref_setup.items() if k not in SETUP_IGNORED}
        assert _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0
    finally:
        voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
    assert voided.committed, (voided.refused, voided.problems)
    assert _fee_counts(conn) == before


def test_a_stated_gl_account_and_a_schedule_are_used(conn, author) -> None:
    """The sandbox holds one GL account (the placeholder) and one fee schedule, so the stated account here is the
    placeholder's own number: it proves the lookup by account number, not a second account."""
    entry = loader.load().get("library-fee-create")
    schedule = _one(conn, "SELECT CASCHEDULEID, CONVERT(varchar(10), STARTDATE, 23) FROM CASCHEDULE")
    if len(schedule) != 1:
        pytest.skip("the sandbox needs exactly one fee schedule")
    values = _fee_values(author, GlDebit="PENDING ASSIGNMENT", GlCredit="PENDING ASSIGNMENT",
                         EffectiveDate=schedule[0][1], Minimum="10.00", Maximum="500.00")
    try:
        applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert applied.committed, (applied.refused, applied.problems)
        setup = _row(conn, "CAFEESETUP", "CAFEEID", values["FeeId"])
        assert (setup["CASCHEDULEID"], float(setup["MINIMUMAMOUNT"]), float(setup["MAXIMUMAMOUNT"])) == (
            schedule[0][0], 10.0, 500.0)
    finally:
        assert _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author).committed


@pytest.mark.parametrize("changes, text", [
    ({"GlDebit": "NO-SUCH-ACCOUNT"}, "debit gl account"),
    ({"GlCredit": "NO-SUCH-ACCOUNT"}, "credit gl account"),
    ({"EffectiveDate": "1900-01-01"}, "fee schedule"),
    ({"EffectiveDate": "not a date"}, "not a date"),
    ({"Amount": "abc"}, "amounts"),
    ({"Minimum": "9.00", "Maximum": "5.00"}, "minimum"),
    ({"ComputationType": 1}, "fixed"),
    ({"Modules": [{"id": str(uuid.uuid4()), "module": 9999}]}, "module"),
])
def test_a_library_fee_guard_refuses_and_changes_nothing(conn, author, changes, text) -> None:
    entry = loader.load().get("library-fee-create")
    before = _fee_counts(conn)
    out = _run(conn, entry, _fee_values(author, **changes), "apply", allow_draft_scripts=True, author=author)
    assert not out.committed and text in (out.refused or "").lower(), (out.refused, out.problems)
    assert _fee_counts(conn) == before and _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0


def test_a_library_fee_with_the_same_name_is_refused(conn, author) -> None:
    entry = loader.load().get("library-fee-create")
    values = _fee_values(author)
    first = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
    assert first.committed, (first.refused, first.problems)
    try:
        again = _fee_values(author, Name=values["Name"])
        out = _run(conn, entry, again, "apply", allow_draft_scripts=True, author=author)
        assert not out.committed and "already exists" in (out.refused or "")
    finally:
        assert _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author).committed


def test_a_library_fee_a_template_uses_cannot_be_voided_until_the_template_is(conn, author) -> None:
    fee_entry = loader.load().get("library-fee-create")
    template_entry = loader.load().get("fee-template-create")
    fee = _fee_values(author)
    before = _fee_counts(conn)
    assert _run(conn, fee_entry, fee, "apply", allow_draft_scripts=True, author=author).committed
    template = _values(conn, author, [fee["Name"]])
    template["Fees"] = template["Fees"][:1]
    try:
        made = _run(conn, template_entry, template, "apply", allow_draft_scripts=True, author=author)
        assert made.committed, (made.refused, made.problems)
        try:
            blocked = _run(conn, fee_entry, fee, "rollback", allow_draft_scripts=True, author=author)
            assert not blocked.committed and "fee template" in (blocked.refused or "").lower()
        finally:
            assert _run(conn, template_entry, template, "rollback", allow_draft_scripts=True, author=author).committed
    finally:
        assert _run(conn, fee_entry, fee, "rollback", allow_draft_scripts=True, author=author).committed
    assert _fee_counts(conn) == before


# --- combo-box-template-create (Phase 4d) ------------------------------------------------------------

TEMPLATE_TABLES = ("CUSTOMFIELDTEMPLATE", "CUSTOMFIELDTEMPLATEITEM")
TEMPLATE_IGNORED = {"GCUSTOMFIELDTEMPLATE", "TEMPLATENAME", "SFIELDTIP", "LASTCHANGEDBY", "LASTCHANGEDON", "ROWVERSION"}


def _template_counts(conn) -> dict[str, int]:
    return {t: _one(conn, f"SELECT COUNT(*) FROM {t}")[0][0] for t in TEMPLATE_TABLES}


def _template_values(author: str, **changes) -> dict:
    values = {"TemplateId": str(uuid.uuid4()), "ChangedBy": author, "Name": f"ZZ P4 {uuid.uuid4().hex[:8]}",
              "Items": [{"id": str(uuid.uuid4()), "value": v, "order": i}
                        for i, v in enumerate(["Applicant", "Owner", "Agent"], start=1)]}
    values.update(changes)
    return values


def test_a_combo_box_template_is_applied_and_voided_with_every_row_the_application_writes(conn, author) -> None:
    entry = loader.load().get("combo-box-template-create")
    values = _template_values(author)
    before = _template_counts(conn)
    try:
        applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert applied.committed, (applied.refused, applied.problems)
        assert applied.rows_changed == applied.rows_expected == 4
        assert _template_counts(conn) == {"CUSTOMFIELDTEMPLATE": before["CUSTOMFIELDTEMPLATE"] + 1,
                                          "CUSTOMFIELDTEMPLATEITEM": before["CUSTOMFIELDTEMPLATEITEM"] + 3}
        template = _row(conn, "CUSTOMFIELDTEMPLATE", "GCUSTOMFIELDTEMPLATE", values["TemplateId"])
        assert (template["TEMPLATENAME"], template["FKCUSTOMFIELDLAYOUTCONTROLTYPE"], template["ISACTIVE"],
                template["LASTCHANGEDBY"]) == (values["Name"], 2, True, author)
        items = _one(conn, "SELECT SVALUE, IORDER, ISRETIRE FROM CUSTOMFIELDTEMPLATEITEM "
                           "WHERE FKGCUSTOMFIELDTEMPLATE = %s ORDER BY IORDER", (values["TemplateId"],))
        assert [(r[0], r[1], r[2]) for r in items] == [("Applicant", 1, False), ("Owner", 2, False),
                                                       ("Agent", 3, False)]
        reference = _one(conn, "SELECT GCUSTOMFIELDTEMPLATE FROM CUSTOMFIELDTEMPLATE "
                               "WHERE TEMPLATENAME = 'Fence Material'")
        if len(reference) == 1:  # the template the setup API made, when this sandbox has it
            ref = _row(conn, "CUSTOMFIELDTEMPLATE", "GCUSTOMFIELDTEMPLATE", reference[0][0])
            assert {k: v for k, v in template.items() if k not in TEMPLATE_IGNORED} == \
                   {k: v for k, v in ref.items() if k not in TEMPLATE_IGNORED}
        assert _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0
    finally:
        voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
    assert voided.committed, (voided.refused, voided.problems)
    assert _template_counts(conn) == before


@pytest.mark.parametrize("change, text", [
    ("duplicate value", "two values are the same"),
    ("duplicate order", "same order"),
    ("long value", "1 to 50"),
    ("empty value", "1 to 50"),
])
def test_a_template_guard_refuses_and_changes_nothing(conn, author, change, text) -> None:
    entry = loader.load().get("combo-box-template-create")
    values = _template_values(author)
    items = values["Items"]
    if change == "duplicate value":
        items[1]["value"] = items[0]["value"]
    elif change == "duplicate order":
        items[1]["order"] = items[0]["order"]
    elif change == "long value":
        items[0]["value"] = "x" * 51
    else:
        items[0]["value"] = ""
    before = _template_counts(conn)
    out = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
    assert not out.committed and text in (out.refused or "").lower(), (out.refused, out.problems)
    assert _template_counts(conn) == before and _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0


def test_a_template_with_the_same_name_is_refused(conn, author) -> None:
    entry = loader.load().get("combo-box-template-create")
    values = _template_values(author)
    assert _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author).committed
    try:
        out = _run(conn, entry, _template_values(author, Name=values["Name"]), "apply",
                   allow_draft_scripts=True, author=author)
        assert not out.committed and "already exists" in (out.refused or "")
    finally:
        assert _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author).committed


def test_a_layout_built_over_a_created_template_blocks_its_void_until_the_layout_is_voided(conn, author) -> None:
    template_entry = loader.load().get("combo-box-template-create")
    layout_entry = loader.load().get("custom-field-layout-create")
    template = _template_values(author)
    before = _template_counts(conn)
    assert _run(conn, template_entry, template, "apply", allow_draft_scripts=True, author=author).committed
    layout = _layout_values(conn, author, template["Name"])
    try:
        made = _run(conn, layout_entry, layout, "apply", allow_draft_scripts=True, author=author)
        assert made.committed, (made.refused, made.problems)
        try:
            blocked = _run(conn, template_entry, template, "rollback", allow_draft_scripts=True, author=author)
            assert not blocked.committed and "custom field" in (blocked.refused or "").lower()
        finally:
            assert _run(conn, layout_entry, layout, "rollback", allow_draft_scripts=True, author=author).committed
    finally:
        assert _run(conn, template_entry, template, "rollback", allow_draft_scripts=True, author=author).committed
    assert _template_counts(conn) == before


# --- review-type-create (Phase 4d) -------------------------------------------------------------------

REVIEW_TABLES = ("PLSUBMITTALTYPE", "WFACTION", "SYSTEMTASKTYPESUBMITTALTYPE", "PLITEMREVIEWTYPE",
                 "PLSUBMITTALTYPEITEMREVIEWTYPEX")
ACTION_IGNORED = {"WFACTIONID", "NAME", "DESCRIPTION", "DAYSTOCOMPLETE", "PLSUBMITTALTYPEID", "LASTCHANGEDBY",
                  "LASTCHANGEDON", "ROWVERSION"}


def _review_counts(conn) -> dict[str, int]:
    return {t: _one(conn, f"SELECT COUNT(*) FROM {t}")[0][0] for t in REVIEW_TABLES}


def _review_values(author: str, item_names: list[str], **changes) -> dict:
    values = {"ReviewTypeId": str(uuid.uuid4()), "ActionId": str(uuid.uuid4()), "ChangedBy": author,
              "Name": f"ZZ P4 {uuid.uuid4().hex[:8]}", "Description": "A test review type", "DaysUntilDue": "12",
              "SystemTasks": [{"id": str(uuid.uuid4()), "task_type": t} for t in (2, 3)],
              "ItemReviews": [{"bridge_id": str(uuid.uuid4()), "name": n, "auto_add": int(i == 1), "priority": i}
                              for i, n in enumerate(item_names, start=1)],
              "NewItemReviews": []}
    values.update(changes)
    return values


def _existing_item_reviews(conn, count: int = 2) -> list[str]:
    rows = _one(conn, f"SELECT TOP ({count}) NAME FROM PLITEMREVIEWTYPE WHERE NAME NOT LIKE '%[^A-Za-z0-9 ]%' "
                      "GROUP BY NAME HAVING COUNT(*) = 1 ORDER BY NAME")
    assert len(rows) == count, "the sandbox needs item review types with unique plain names"
    return [r[0] for r in rows]


def test_a_review_type_is_applied_and_voided_with_every_row_the_application_writes(conn, author) -> None:
    entry = loader.load().get("review-type-create")
    names = _existing_item_reviews(conn)
    values = _review_values(author, names)
    before = _review_counts(conn)
    try:
        applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert applied.committed, (applied.refused, applied.problems)
        assert applied.rows_changed == applied.rows_expected == 1 + 1 + 2 + 2  # type, action, system tasks, links
        assert _review_counts(conn) == {
            "PLSUBMITTALTYPE": before["PLSUBMITTALTYPE"] + 1, "WFACTION": before["WFACTION"] + 1,
            "SYSTEMTASKTYPESUBMITTALTYPE": before["SYSTEMTASKTYPESUBMITTALTYPE"] + 2,
            "PLITEMREVIEWTYPE": before["PLITEMREVIEWTYPE"],
            "PLSUBMITTALTYPEITEMREVIEWTYPEX": before["PLSUBMITTALTYPEITEMREVIEWTYPEX"] + 2}
        row = _row(conn, "PLSUBMITTALTYPE", "PLSUBMITTALTYPEID", values["ReviewTypeId"])
        assert (row["TYPENAME"], row["DESCRIPTION"], row["DAYSUNTILDUE"], row["LASTCHANGEDBY"]) == (
            values["Name"], "A test review type", 12, author)
        action = _row(conn, "WFACTION", "PLSUBMITTALTYPEID", values["ReviewTypeId"])
        assert (action["NAME"], action["WFACTIONTYPEID"], action["DAYSTOCOMPLETE"]) == (values["Name"], 1, 12)
        links = _one(conn, "SELECT r.NAME, x.PRIORITY, x.AUTOADD FROM PLSUBMITTALTYPEITEMREVIEWTYPEX x "
                           "JOIN PLITEMREVIEWTYPE r ON r.PLITEMREVIEWTYPEID = x.PLITEMREVIEWTYPEID "
                           "WHERE x.PLSUBMITTALTYPEID = %s ORDER BY x.PRIORITY", (values["ReviewTypeId"],))
        assert [(r[0], r[1], r[2]) for r in links] == [(names[0], 1, True), (names[1], 2, False)]
        tasks = _one(conn, "SELECT SYSTEMTASKTYPEID, ACTIVE, PROCESSTYPE, DAYSUNTILDUE, AUTOCLOSESESSION "
                           "FROM SYSTEMTASKTYPESUBMITTALTYPE WHERE PLSUBMITTALTYPEID = %s ORDER BY SYSTEMTASKTYPEID",
                     (values["ReviewTypeId"],))
        assert [tuple(t) for t in tasks] == [(2, False, 0, 0, False), (3, False, 0, 0, False)]
        # Every action column the operation does not set equals the one the setup API wrote for a review type.
        reference = _one(conn, "SELECT PLSUBMITTALTYPEID FROM PLSUBMITTALTYPE "
                               "WHERE TYPENAME = 'CLAUDE TEST Spa Plan Review'")
        if len(reference) == 1:
            ref = _row(conn, "WFACTION", "PLSUBMITTALTYPEID", reference[0][0])
            assert {k: v for k, v in action.items() if k not in ACTION_IGNORED} == \
                   {k: v for k, v in ref.items() if k not in ACTION_IGNORED}
        assert _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0
    finally:
        voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
    assert voided.committed, (voided.refused, voided.problems)
    assert _review_counts(conn) == before


@pytest.mark.parametrize("change, text", [
    ("days", "days until due"),
    ("missing item review", "missing or matches more than one"),
])
def test_a_review_type_guard_refuses_and_changes_nothing(conn, author, change, text) -> None:
    entry = loader.load().get("review-type-create")
    values = _review_values(author, _existing_item_reviews(conn, 1))
    if change == "days":
        values["DaysUntilDue"] = "-3"
    else:
        values["ItemReviews"][0]["name"] = f"No such item review {uuid.uuid4().hex}"
    before = _review_counts(conn)
    out = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
    assert not out.committed and text in (out.refused or "").lower(), (out.refused, out.problems)
    assert _review_counts(conn) == before and _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0


def test_a_review_type_with_the_same_name_is_refused(conn, author) -> None:
    entry = loader.load().get("review-type-create")
    names = _existing_item_reviews(conn, 1)
    values = _review_values(author, names)
    assert _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author).committed
    try:
        out = _run(conn, entry, _review_values(author, names, Name=values["Name"]), "apply",
                   allow_draft_scripts=True, author=author)
        assert not out.committed and "already exists" in (out.refused or "")
    finally:
        assert _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author).committed


# --- inspection-type-create (Phase 4d) ---------------------------------------------------------------

INSPECTION_TABLES = ("IMINSPECTIONTYPE", "WFACTION", "ROLERECORDTYPEXREF")
INSPECTION_TYPE_IGNORED = {"IMINSPECTIONTYPEID", "NAME", "DESCRIPTION", "PREFIX", "LASTCHANGEDBY", "LASTCHANGEDON",
                           "ROWVERSION"}
INSPECTION_ACTION_IGNORED = {"WFACTIONID", "NAME", "DESCRIPTION", "IMINSPECTIONTYPEID", "LASTCHANGEDBY",
                             "LASTCHANGEDON", "ROWVERSION"}


def _inspection_counts(conn) -> dict[str, int]:
    return {t: _one(conn, f"SELECT COUNT(*) FROM {t}")[0][0] for t in INSPECTION_TABLES}


def _inspection_values(author: str, **changes) -> dict:
    values = {"InspectionTypeId": str(uuid.uuid4()), "ActionId": str(uuid.uuid4()), "ChangedBy": author,
              "Name": f"ZZ P4 {uuid.uuid4().hex[:8]}", "Description": "A test inspection type",
              "GroupName": "Building", "DepartmentName": "Building"}
    values.update(changes)
    return values


def test_an_inspection_type_is_applied_and_voided_with_every_row_the_application_writes(conn, author) -> None:
    entry = loader.load().get("inspection-type-create")
    values = _inspection_values(author)
    before = _inspection_counts(conn)
    queue_mark = _one(conn, "SELECT ISNULL(MAX(CACHECLEARQUEUEID), 0) FROM CACHECLEARQUEUE")[0][0]
    try:
        applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert applied.committed, (applied.refused, applied.problems)
        after = _inspection_counts(conn)
        roles = after["ROLERECORDTYPEXREF"] - before["ROLERECORDTYPEXREF"]
        assert roles >= 1 and applied.rows_changed == 2 + roles
        assert (after["IMINSPECTIONTYPE"], after["WFACTION"]) == (
            before["IMINSPECTIONTYPE"] + 1, before["WFACTION"] + 1)
        row = _row(conn, "IMINSPECTIONTYPE", "IMINSPECTIONTYPEID", values["InspectionTypeId"])
        assert (row["NAME"], row["DESCRIPTION"], row["LASTCHANGEDBY"], row["PREFIX"]) == (
            values["Name"], "A test inspection type", author, "")
        action = _row(conn, "WFACTION", "IMINSPECTIONTYPEID", values["InspectionTypeId"])
        assert (action["NAME"], action["WFACTIONTYPEID"], action["DESCRIPTION"]) == (
            values["Name"], 6, "A test inspection type")
        rows = _one(conn, "SELECT MODULERECORDTYPEID, COUNT(*) FROM ROLERECORDTYPEXREF WHERE RECORDTYPEID = %s "
                          "GROUP BY MODULERECORDTYPEID", (values["InspectionTypeId"],))
        assert [tuple(r) for r in rows] == [(4, roles)]
        # One role cache clear row per role, as the Admin UI queues them (area 3, business object Role).
        queued = _one(conn, "SELECT COUNT(*), COUNT(DISTINCT ADDITIONALID) FROM CACHECLEARQUEUE WHERE "
                            "CACHECLEARQUEUEID > %s AND CREATEDBYBUSINESSOBJECT = 'Role' AND CACHECLEARAREAID = 3",
                      (queue_mark,))[0]
        assert tuple(queued) == (roles, roles)
        stray = _one(conn, "SELECT COUNT(*) FROM CACHECLEARQUEUE q WHERE q.CACHECLEARQUEUEID > %s AND NOT EXISTS "
                           "(SELECT 1 FROM ROLERECORDTYPEXREF x WHERE x.RECORDTYPEID = %s AND "
                           "x.ROLEID = q.ADDITIONALID)",
                     (queue_mark, values["InspectionTypeId"]))[0][0]
        assert stray == 0
        # Every column the operation does not state equals the one the setup API wrote for an inspection type, and
        # the same number of roles is secured.
        reference = _one(conn, "SELECT IMINSPECTIONTYPEID FROM IMINSPECTIONTYPE WHERE NAME = 'Fence Final'")
        if len(reference) == 1:
            ref = _row(conn, "IMINSPECTIONTYPE", "IMINSPECTIONTYPEID", reference[0][0])
            assert {k: v for k, v in row.items() if k not in INSPECTION_TYPE_IGNORED} == \
                   {k: v for k, v in ref.items() if k not in INSPECTION_TYPE_IGNORED}
            ref_action = _row(conn, "WFACTION", "IMINSPECTIONTYPEID", reference[0][0])
            assert {k: v for k, v in action.items() if k not in INSPECTION_ACTION_IGNORED} == \
                   {k: v for k, v in ref_action.items() if k not in INSPECTION_ACTION_IGNORED}
            assert _one(conn, "SELECT COUNT(*) FROM ROLERECORDTYPEXREF WHERE RECORDTYPEID = %s",
                        (reference[0][0],))[0][0] == roles
        assert _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0
    finally:
        voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
    assert voided.committed, (voided.refused, voided.problems)
    assert _inspection_counts(conn) == before
    # The void queues the same number of role rows again, from the roles it read before it deleted them.
    total = _one(conn, "SELECT COUNT(*) FROM CACHECLEARQUEUE WHERE CACHECLEARQUEUEID > %s", (queue_mark,))[0][0]
    assert total == 2 * roles


@pytest.mark.parametrize("change, text", [
    ("GroupName", "inspection type group"),
    ("DepartmentName", "department"),
])
def test_an_inspection_type_guard_refuses_and_changes_nothing(conn, author, change, text) -> None:
    entry = loader.load().get("inspection-type-create")
    values = _inspection_values(author, **{change: f"No such name {uuid.uuid4().hex}"})
    before = _inspection_counts(conn)
    out = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
    assert not out.committed and text in (out.refused or "").lower(), (out.refused, out.problems)
    assert _inspection_counts(conn) == before and _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0


def test_an_inspection_type_with_the_same_name_is_refused(conn, author) -> None:
    entry = loader.load().get("inspection-type-create")
    values = _inspection_values(author)
    assert _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author).committed
    try:
        out = _run(conn, entry, _inspection_values(author, Name=values["Name"]), "apply",
                   allow_draft_scripts=True, author=author)
        assert not out.committed and "already exists" in (out.refused or "")
    finally:
        assert _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author).committed


def test_a_review_type_creates_its_new_item_review_types_and_a_void_removes_them(conn, author) -> None:
    entry = loader.load().get("review-type-create")
    existing = _existing_item_reviews(conn, 1)[0]
    new_name = f"ZZ P4 Item {uuid.uuid4().hex[:8]}"
    values = _review_values(author, [new_name, existing])
    values["NewItemReviews"] = [{"id": str(uuid.uuid4()), "name": new_name, "department": "Building", "days": 7}]
    before = _review_counts(conn)
    try:
        applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert applied.committed, (applied.refused, applied.problems)
        assert applied.rows_changed == applied.rows_expected == 1 + 1 + 2 + 2 + 1
        assert _review_counts(conn)["PLITEMREVIEWTYPE"] == before["PLITEMREVIEWTYPE"] + 1
        made = _row(conn, "PLITEMREVIEWTYPE", "PLITEMREVIEWTYPEID", values["NewItemReviews"][0]["id"])
        status = _one(conn, "SELECT NAME FROM PLITEMREVIEWSTATUS WHERE PLITEMREVIEWSTATUSID = %s",
                      (made["PLITEMREVIEWSTATUSID"],))[0][0]
        dept = _one(conn, "SELECT NAME FROM DEPARTMENT WHERE DEPARTMENTID = %s", (made["DEPARTMENTID"],))[0][0]
        assert (made["NAME"], dept, status, made["DAYSUNTILDUE"], made["ASSIGNTOOBJECT"], made["LASTCHANGEDBY"]) == (
            new_name, "Building", "In Review", 7, 1, author)
        assert made["RESUMITALDAYSUNTILDUE"] == 5  # Nick, 2026-12-07
        row = _row(conn, "PLSUBMITTALTYPE", "PLSUBMITTALTYPEID", values["ReviewTypeId"])
        assert row["COPYFAILEDITEMREVIEW"] in (True, 1)
        links = _one(conn, "SELECT r.NAME FROM PLSUBMITTALTYPEITEMREVIEWTYPEX x JOIN PLITEMREVIEWTYPE r ON "
                           "r.PLITEMREVIEWTYPEID = x.PLITEMREVIEWTYPEID WHERE x.PLSUBMITTALTYPEID = %s "
                           "ORDER BY x.PRIORITY", (values["ReviewTypeId"],))
        assert [r[0] for r in links] == [new_name, existing]
        # Every column it does not state equals an item review type with the same default shape in the sandbox.
        reference = _one(conn, "SELECT TOP 1 PLITEMREVIEWTYPEID FROM PLITEMREVIEWTYPE WHERE NAME = 'Building Review'")
        if reference:
            ref = _row(conn, "PLITEMREVIEWTYPE", "PLITEMREVIEWTYPEID", reference[0][0])
            skip = {"PLITEMREVIEWTYPEID", "NAME", "DESCRIPTION", "DEPARTMENTID", "DAYSUNTILDUE", "LASTCHANGEDBY",
                    "LASTCHANGEDON", "ROWVERSION", "CODENAME", "CODEURL",
                    "RESUMITALDAYSUNTILDUE"}  # the last is 5 by decision
            assert {k: v for k, v in made.items() if k not in skip} == {k: v for k, v in ref.items() if k not in skip}
    finally:
        voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
    assert voided.committed, (voided.refused, voided.problems)
    assert _review_counts(conn) == before


def test_a_new_item_review_type_that_already_exists_or_has_no_department_is_refused(conn, author) -> None:
    entry = loader.load().get("review-type-create")
    existing = _existing_item_reviews(conn, 1)[0]
    before = _review_counts(conn)
    for new_name, dept, text in [(existing, "Building", "already exists"),
                                 (f"ZZ P4 Item {uuid.uuid4().hex[:8]}", "No such dept", "department")]:
        values = _review_values(author, [new_name])
        values["NewItemReviews"] = [{"id": str(uuid.uuid4()), "name": new_name, "department": dept, "days": 0}]
        out = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert not out.committed and text in (out.refused or "").lower(), (out.refused, out.problems)
        assert _review_counts(conn) == before and _one(conn, "SELECT @@TRANCOUNT")[0][0] == 0


def test_a_library_fee_for_the_permit_and_inspection_modules_writes_a_row_for_each(conn, author) -> None:
    entry = loader.load().get("library-fee-create")
    values = _fee_values(author, Modules=[{"id": str(uuid.uuid4()), "module": 2},
                                          {"id": str(uuid.uuid4()), "module": 10}])
    before = _one(conn, "SELECT COUNT(*) FROM CAMODULEFEEXREF")[0][0]
    try:
        applied = _run(conn, entry, values, "apply", allow_draft_scripts=True, author=author)
        assert applied.committed, (applied.refused, applied.problems)
        rows = _one(conn, "SELECT CAMODULEID FROM CAMODULEFEEXREF WHERE CAFEEID = %s ORDER BY CAMODULEID",
                    (values["FeeId"],))
        assert [r[0] for r in rows] == [2, 10]
    finally:
        voided = _run(conn, entry, values, "rollback", allow_draft_scripts=True, author=author)
    assert voided.committed, (voided.refused, voided.problems)
    assert _one(conn, "SELECT COUNT(*) FROM CAMODULEFEEXREF")[0][0] == before
