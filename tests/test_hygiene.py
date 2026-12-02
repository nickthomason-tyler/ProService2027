"""Phase 1: no host names, logins, IP addresses, GUID literals, secrets or denylisted names in
files git would commit.

Test strings that would themselves trip the scanner are assembled at run time, so this file
passes its own repo scan.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import hygiene

REPO = Path(__file__).resolve().parents[1]

INTERNAL_HOST = "db." + "tyler" + "deploy" + ".com"
IPV4 = ".".join(["10", "20", "30", "40"])
GUID = "0069af93-e834-4dca-a555-" + "a9f2b59ff2a0"
SECRET = "pass" + "word = Hunter2Hunter2"


@pytest.fixture
def config() -> hygiene.Config:
    return hygiene.Config(
        internal_domains=["tyler" + "deploy.com"],
        extra_patterns=[],
        denylist=["acme" + "town"],
        guid_allowed_under=["tests/fixtures/"],
        denylist_path_exception_files=["docs/source-inventory.md"],
    )


def _kinds(findings: list[hygiene.Finding]) -> set[str]:
    return {f.kind for f in findings}


def test_flags_an_internal_host_name(config: hygiene.Config) -> None:
    assert "hostname" in _kinds(hygiene.scan_text("docs/a.md", f"connect to {INTERNAL_HOST}", config))


def test_allows_public_documentation_hosts(config: hygiene.Config) -> None:
    text = "see https://code.claude.com/docs/en/hooks and noreply@anthropic.com"
    assert hygiene.scan_text("docs/a.md", text, config) == []


def test_flags_an_ipv4_address(config: hygiene.Config) -> None:
    assert "ipv4" in _kinds(hygiene.scan_text("docs/a.md", f"server at {IPV4}", config))


def test_allows_version_numbers_that_look_like_addresses(config: hygiene.Config) -> None:
    text = "EnerGov 2026.1.1.17 on SQL Server 15.0.4470.1"
    assert hygiene.scan_text("docs/a.md", text, config) == []


def test_allows_package_versions_shaped_like_addresses_only_in_the_listed_files(config: hygiene.Config) -> None:
    # The mssql-python driver bundles an ODBC package whose four-part version uv.lock records (R1).
    config.ipv4_allowed_in = ["uv.lock"]
    line = 'name = "mssql-python-odbc"\nversion = "' + ".".join(["18", "6", "2", "2"]) + '"'
    assert hygiene.scan_text("uv.lock", line, config) == []
    assert "ipv4" in _kinds(hygiene.scan_text("docs/a.md", line, config))


def test_allows_loopback_and_unspecified_addresses(config: hygiene.Config) -> None:
    text = "bind to " + ".".join(["127", "0", "0", "1"]) + " or " + ".".join(["0"] * 4)
    assert hygiene.scan_text("src/a.py", text, config) == []


def test_flags_a_guid_literal(config: hygiene.Config) -> None:
    assert "guid" in _kinds(hygiene.scan_text("config/a.yaml", f"id: {GUID}", config))


def test_allows_a_guid_in_a_test_fixture(config: hygiene.Config) -> None:
    assert hygiene.scan_text("tests/fixtures/fence/spec.json", f'"id": "{GUID}"', config) == []


def test_flags_a_secret_assignment(config: hygiene.Config) -> None:
    assert "secret" in _kinds(hygiene.scan_text("docs/a.md", SECRET, config))


def test_allows_a_variable_reference(config: hygiene.Config) -> None:
    text = 'export SQLCMD' + 'PASSWORD="$SQLCMD_PASSWORD"'
    assert hygiene.scan_text("docs/a.md", text, config) == []


def test_flags_a_denylisted_name(config: hygiene.Config) -> None:
    assert "denylist" in _kinds(hygiene.scan_text("PLAN.md", "the Acme" + "town build", config))


def test_allows_a_denylisted_name_inside_a_source_path_in_the_inventory(config: hygiene.Config) -> None:
    text = "| asset | `Repo/changes/2026-11-16-acme" + "town-insert/` |"
    assert hygiene.scan_text("docs/source-inventory.md", text, config) == []


def test_still_flags_a_denylisted_name_outside_a_path_in_the_inventory(config: hygiene.Config) -> None:
    text = "built for Acme" + "town last month"
    assert "denylist" in _kinds(hygiene.scan_text("docs/source-inventory.md", text, config))


def test_repository_is_clean() -> None:
    findings = hygiene.scan_repo(REPO, hygiene.load_config(REPO))
    assert findings == [], "\n" + "\n".join(f.render() for f in findings)
