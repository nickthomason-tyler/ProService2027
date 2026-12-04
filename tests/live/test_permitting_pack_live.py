"""R2 live checks: every shipped Permitting query runs against a registered environment, and every
`TABLE.COLUMN` the knowledge pack cites exists in it. Opt-in: EPL_LIVE=1 (environment id in EPL_LIVE_ENV)."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from epl_delivery.db import allowlist, connection, library, registry
from epl_delivery.db.reads import ReadSession

pytestmark = pytest.mark.skipif(os.environ.get("EPL_LIVE") != "1", reason="live checks run only with EPL_LIVE=1")
ENV_ID = os.environ.get("EPL_LIVE_ENV", "echo-sandbox")
KNOWLEDGE = Path(__file__).resolve().parents[2] / "plugin" / "epl-delivery" / "knowledge"
QUERIES = ["permit-inventory", "permit-casetype", "permit-workflow", "permit-fees", "permit-customfields",
           "audit-casetype", "audit-workflow", "audit-fees", "audit-customfields",
           "eh-operational-permits", "eh-workclass-completeness", "eh-violation-libraries", "eh-inspection-types",
           "eh-recurrences", "eh-fee-templates", "eh-risk-types"]
CITED = re.compile(r"`([A-Z][A-Z0-9_]{2,})\.([A-Z][A-Z0-9_]{1,})`")
NOT_TABLES = {"INFORMATION_SCHEMA", "TABLE"}  # a catalog schema and the "TABLE.COLUMN" placeholder in the README


@pytest.fixture(scope="module")
def session():
    reg = registry.load()
    env = reg.get(ENV_ID)
    conn = connection.open_connection(env, connection.credentials(env, reg.env_file(env.id)))
    cursor = conn.cursor()
    connection.check_fingerprint(env, cursor)
    cursor.close()
    yield ReadSession(conn, env.id, allowlist.load(), row_budget=100000)
    conn.close()


@pytest.mark.parametrize("query_id", QUERIES)
def test_query_runs(session: ReadSession, query_id: str) -> None:
    query = library.load().get(query_id)
    sample = {"PermitType": "Building (Residential)", "WorkClass": ""}
    sql, values = query.bind({p.name: sample[p.name] for p in query.parameters})
    result = session.run_named(sql, values, 1000)
    assert result["result_sets"], f"{query_id} returned no result set"


def test_every_cited_column_exists(session: ReadSession) -> None:
    cited: dict[str, set[str]] = {}
    for path in KNOWLEDGE.rglob("*.md"):
        for table, column in CITED.findall(path.read_text()):
            if table in NOT_TABLES:
                continue
            cited.setdefault(table, set()).add(column)
    missing = []
    for table, columns in sorted(cited.items()):
        try:
            have = {c["name"].upper() for c in session.describe(table)["columns"]}
        except Exception:
            missing.append(f"{table} (no such table)")
            continue
        missing += [f"{table}.{c}" for c in sorted(columns - have)]
    assert not missing, "cited but not in the environment: " + ", ".join(missing)
