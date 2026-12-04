"""R2 Permitting pack: the knowledge files exist, and every shipped Permitting query is a read the lexer accepts."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from epl_delivery.db import library
from epl_delivery.guard import sqllex

PLUGIN = Path(__file__).resolve().parents[2] / "plugin" / "epl-delivery"
PACK = PLUGIN / "knowledge" / "permitting"
PERMITTING_QUERIES = [
    "permit-inventory", "permit-casetype", "permit-workflow", "permit-fees", "permit-customfields",
    "audit-casetype", "audit-workflow", "audit-fees", "audit-customfields",
    "eh-operational-permits", "eh-workclass-completeness", "eh-violation-libraries", "eh-inspection-types",
    "eh-recurrences", "eh-fee-templates", "eh-risk-types",
]
DOCS = ["README.md", "data-model.md", "gotchas.md", "config/case-types.md", "config/workflow.md", "config/fees.md",
        "config/custom-fields.md"]
SAMPLE = {"PermitType": "Building (Residential)", "WorkClass": ""}


@pytest.mark.parametrize("name", DOCS)
def test_knowledge_file_exists(name: str) -> None:
    assert (PACK / name).is_file()


def test_the_pack_has_no_write_patterns_or_metrics() -> None:
    assert not (PACK / "write-patterns").exists()
    assert not list(PACK.rglob("metrics"))


@pytest.mark.parametrize("query_id", PERMITTING_QUERIES)
def test_query_is_pinned_and_passes_the_read_only_lexer(query_id: str) -> None:
    query = library.load().get(query_id)  # raises if the file no longer matches its pinned hash
    params = {p.name: SAMPLE[p.name] for p in query.parameters}
    sql, values = query.bind(params)
    sqllex.check_read_only(sql.replace("%s", "N'x'") if values else sql)


@pytest.mark.parametrize("query_id", PERMITTING_QUERIES)
def test_query_declares_every_parameter_it_uses(query_id: str) -> None:
    query = library.load().get(query_id)
    used = set(re.findall(r"@([A-Za-z_]\w*)", query.text)) & {"PermitType", "WorkClass"}
    assert used <= {p.name for p in query.parameters}, f"{query_id} uses a parameter its manifest does not declare"


EH_PACK = PLUGIN / "knowledge" / "environmental-health"
EH_FILES = ["README.md", "data-model.md", "build-sequence.md", "gotchas.md", "config/workflow.md", "config/fees.md",
            "config/custom-fields.md", "config/global-setup.md", "config/security.md", "reviews/review-setup.md",
            "runtime/operational-permit-intake.md", "gis/gis-and-georules.md", "integrations/integration-settings.md"]


@pytest.mark.parametrize("name", EH_FILES)
def test_eh_knowledge_file_exists(name: str) -> None:
    assert (EH_PACK / name).is_file()


def test_the_eh_pack_carries_no_raw_guides_templates_or_client_names() -> None:
    assert not (EH_PACK / "sources").exists()
    assert not (EH_PACK / "deliverable-templates").exists()
    text = "\n".join(p.read_text() for p in EH_PACK.rglob("*.md"))
    assert "Contra Costa" not in text
