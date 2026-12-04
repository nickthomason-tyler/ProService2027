"""R1: the environment registry decides which environments exist, and nothing else does."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml
from epl_delivery.db import registry
from epl_delivery.db.registry import RegistryError


def _entry(**over: object) -> dict:
    entry = {
        "id": "echo-sandbox", "system": "epl", "kind": "sandbox", "server": "db.example.com,1433",
        "database": "energov_prod", "env_file": "~/envs/sandbox.env", "allow_draft_scripts": True,
        "fingerprint": {"database": "energov_prod", "application_url": "https://epl.example.com/",
                        "server_build": "2026.1.1.17"},
        "scope_confirmed": True, "registered_by": "Lead", "registered_on": "2026-12-02",
    }
    entry.update(over)
    return entry


def _write(tmp_path: Path, *entries: dict, mode: int = 0o644) -> Path:
    path = tmp_path / "environments.yaml"
    path.write_text(yaml.safe_dump({"environments": list(entries)}))
    path.chmod(mode)
    return path


def test_a_valid_entry_loads_with_every_field(tmp_path: Path) -> None:
    env = registry.load(_write(tmp_path, _entry())).get("echo-sandbox")
    assert (env.system, env.kind, env.database) == ("epl", "sandbox", "energov_prod")
    assert (env.host, env.port) == ("db.example.com", 1433)
    assert env.fingerprint["server_build"] == "2026.1.1.17"
    assert env.allow_draft_scripts is True
    assert env.output_root == "clients/{client_id}/out"
    assert env.row_budget == 5000


@pytest.mark.parametrize("kind", ["production", "prod", "staging", "non_production", ""])
def test_only_sandbox_test_and_implementation_kinds_are_accepted(tmp_path: Path, kind: str) -> None:
    with pytest.raises(RegistryError, match="kind"):
        registry.load(_write(tmp_path, _entry(kind=kind)))


def test_an_unknown_system_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="system"):
        registry.load(_write(tmp_path, _entry(system="tyler_erp")))


def test_draft_scripts_are_allowed_only_in_the_sandbox(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="allow_draft_scripts"):
        registry.load(_write(tmp_path, _entry(id="client-test", kind="test")))
    env = registry.load(_write(tmp_path, _entry(id="client-test", kind="test", allow_draft_scripts=False)))
    assert env.get("client-test").allow_draft_scripts is False


def test_an_entry_without_the_scope_confirmation_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="scope_confirmed"):
        registry.load(_write(tmp_path, _entry(scope_confirmed=False)))


@pytest.mark.parametrize("missing", ["database", "application_url", "server_build"])
def test_an_epl_fingerprint_needs_all_three_values(tmp_path: Path, missing: str) -> None:
    entry = _entry()
    del entry["fingerprint"][missing]
    with pytest.raises(RegistryError, match="fingerprint"):
        registry.load(_write(tmp_path, entry))


def test_duplicate_ids_are_refused(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="echo-sandbox"):
        registry.load(_write(tmp_path, _entry(), _entry()))


def test_unknown_fields_are_refused(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="password"):
        registry.load(_write(tmp_path, _entry(password="x")))


@pytest.mark.parametrize("root", ["/tmp/out", "../out", "clients/../../out", "out"])
def test_the_output_root_stays_under_clients(tmp_path: Path, root: str) -> None:
    with pytest.raises(RegistryError, match="output_root"):
        registry.load(_write(tmp_path, _entry(output_root=root)))


@pytest.mark.parametrize("mode", [0o664, 0o646, 0o666])
def test_a_registry_other_users_can_write_is_refused(tmp_path: Path, mode: int) -> None:
    with pytest.raises(RegistryError, match="writable"):
        registry.load(_write(tmp_path, _entry(), mode=mode))


def test_an_unknown_environment_id_is_an_error_naming_it(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="client-impl"):
        registry.load(_write(tmp_path, _entry())).get("client-impl")


def test_env_file_paths_expand_home_and_resolve_beside_the_registry(tmp_path: Path) -> None:
    reg = registry.load(_write(tmp_path, _entry(), _entry(id="other", env_file="envs/other.env")))
    assert reg.env_file("echo-sandbox") == Path(os.path.expanduser("~/envs/sandbox.env"))
    assert reg.env_file("other") == tmp_path / "envs" / "other.env"


def test_the_registry_path_is_user_level_unless_overridden(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EPL_REGISTRY", raising=False)
    assert registry.default_path() == Path.home() / ".config" / "epl-delivery" / "environments.yaml"
    monkeypatch.setenv("EPL_REGISTRY", str(tmp_path / "r.yaml"))
    assert registry.default_path() == tmp_path / "r.yaml"


def test_a_missing_registry_says_how_an_environment_gets_registered(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="epl env register"):
        registry.load(tmp_path / "absent.yaml")


def test_adding_an_entry_writes_a_registry_only_its_owner_can_write(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "environments.yaml"
    registry.add(path, registry.Environment(**_entry()))
    assert path.stat().st_mode & 0o022 == 0
    assert registry.load(path).get("echo-sandbox").kind == "sandbox"
    with pytest.raises(RegistryError, match="already registered"):
        registry.add(path, registry.Environment(**_entry()))


def _legacy(**over: object) -> dict:
    entry = _entry(id="example-cityview", system="legacy_cityview", kind="implementation", allow_draft_scripts=False,
                   database="cityview_example", env_file="~/envs/cityview.env",
                   fingerprint={"database": "cityview_example", "server_name": "LEGACYSQL01",
                                "marker": "LookupPRTypePermit"})
    entry.update(over)
    return entry


def test_a_cityview_entry_needs_its_database_server_name_and_marker(tmp_path: Path) -> None:
    env = registry.load(_write(tmp_path, _legacy())).get("example-cityview")
    assert (env.system, env.kind) == ("legacy_cityview", "implementation")
    for missing in ("database", "server_name", "marker"):
        entry = _legacy()
        del entry["fingerprint"][missing]
        with pytest.raises(RegistryError, match="fingerprint"):
            registry.load(_write(tmp_path, entry))


@pytest.mark.parametrize("marker", ["Lookup;DROP", "dbo.LookupPRTypePermit", "[x]", ""])
def test_a_legacy_marker_is_a_bare_table_name(tmp_path: Path, marker: str) -> None:
    entry = _legacy()
    entry["fingerprint"]["marker"] = marker
    with pytest.raises(RegistryError, match="marker|fingerprint"):
        registry.load(_write(tmp_path, entry))


def test_a_baseline_sandbox_never_takes_draft_scripts(tmp_path: Path) -> None:
    # D33: a clean sandbox registered as the reference baseline stays clean.
    env = registry.load(_write(tmp_path, _entry(id="epl-baseline", purpose="baseline", allow_draft_scripts=False)))
    assert env.get("epl-baseline").purpose == "baseline"
    assert registry.load(_write(tmp_path, _entry())).get("echo-sandbox").purpose == "build"
    with pytest.raises(RegistryError, match="baseline"):
        registry.load(_write(tmp_path, _entry(id="epl-baseline", purpose="baseline", allow_draft_scripts=True)))


def test_a_baseline_must_be_an_epl_sandbox(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="baseline"):
        registry.load(_write(tmp_path, _entry(id="client-test", kind="test", purpose="baseline",
                                              allow_draft_scripts=False)))


# --- Phase 4: the application user recorded as the author of a tool-made change ---------------

def test_changed_by_login_is_optional_and_defaults_to_none(tmp_path: Path) -> None:
    assert registry.load(_write(tmp_path, _entry())).get("echo-sandbox").changed_by_login is None


def test_changed_by_login_loads_when_set(tmp_path: Path) -> None:
    env = registry.load(_write(tmp_path, _entry(changed_by_login="epl.delivery"))).get("echo-sandbox")
    assert env.changed_by_login == "epl.delivery"


@pytest.mark.parametrize("bad", ["", "   ", "a" * 129, "two\nlines", "nul\x00byte"])
def test_a_bad_changed_by_login_is_refused(tmp_path: Path, bad: str) -> None:
    with pytest.raises(RegistryError, match="changed_by_login"):
        registry.load(_write(tmp_path, _entry(changed_by_login=bad)))
