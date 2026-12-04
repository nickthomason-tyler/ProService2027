"""R1: people register environments and bind client records with the epl CLI; agents cannot register."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from epl_delivery.db import registry
from epl_orchestrator import cli, environments
from fake_db import FakeConnection

ENV = ('export SQLCMD_SERVER="db.example.com"\nexport SQLCMD_PORT=1433\nexport SQLCMD_DATABASE="energov_prod"\n'
       'export SQLCMD_USER="svc_reader"\nexport SQLCMD_PASSWORD="pw-1234"\n')


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    (tmp_path / "sandbox.env").write_text(ENV)
    reg = tmp_path / "config" / "environments.yaml"
    monkeypatch.setenv("EPL_REGISTRY", str(reg))
    conns: list[FakeConnection] = []

    def connect(env, creds) -> FakeConnection:
        conns.append(FakeConnection())
        return conns[-1]

    monkeypatch.setattr(environments, "CONNECT", connect)
    return {"tmp": tmp_path, "registry": reg, "conns": conns}


def _register(world: dict[str, Any], monkeypatch: pytest.MonkeyPatch, answers: list[str], *extra: str) -> int:
    monkeypatch.setattr(environments, "_interactive", lambda: True)
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    return cli.main(["env", "register", "--id", "echo-sandbox", "--kind", "sandbox",
                     "--env-file", str(world["tmp"] / "sandbox.env"), "--by", "Lead", *extra])


def test_register_records_the_changed_by_login(world, monkeypatch) -> None:
    assert _register(world, monkeypatch, ["yes", "register echo-sandbox"], "--changed-by-login", "epl.delivery") == 0
    assert registry.load(world["registry"]).get("echo-sandbox").changed_by_login == "epl.delivery"


def test_register_leaves_the_changed_by_login_empty_by_default(world, monkeypatch) -> None:
    assert _register(world, monkeypatch, ["yes", "register echo-sandbox"]) == 0
    assert registry.load(world["registry"]).get("echo-sandbox").changed_by_login is None


def test_register_refuses_outside_an_interactive_terminal(world: dict[str, Any], capsys) -> None:
    code = cli.main(["env", "register", "--id", "echo-sandbox", "--kind", "sandbox",
                     "--env-file", str(world["tmp"] / "sandbox.env"), "--by", "Lead"])
    assert code == 2 and "interactive terminal" in capsys.readouterr().err
    assert not world["registry"].exists() and world["conns"] == []


def test_register_shows_the_observed_fingerprint_and_writes_the_entry(world, monkeypatch, capsys) -> None:
    code = _register(world, monkeypatch, ["yes", "register echo-sandbox"])
    out = capsys.readouterr().out
    assert code == 0
    assert "https://epl.example.com/" in out and "2026.1.1.17" in out
    env = registry.load(world["registry"]).get("echo-sandbox")
    assert env.fingerprint == {"database": "energov_prod", "application_url": "https://epl.example.com/",
                               "server_build": "2026.1.1.17"}
    assert (env.kind, env.allow_draft_scripts, env.scope_confirmed) == ("sandbox", True, True)
    assert env.registered_by == "Lead"
    assert (env.host, env.port, env.database) == ("db.example.com", 1433, "energov_prod")


@pytest.mark.parametrize("answers", [["no", "register echo-sandbox"], ["yes", "register it"]])
def test_register_needs_the_scope_confirmation_and_the_typed_phrase(world, monkeypatch, answers) -> None:
    assert _register(world, monkeypatch, answers) == 2
    assert not world["registry"].exists()


def test_production_cannot_be_registered(world: dict[str, Any], monkeypatch, capsys) -> None:
    monkeypatch.setattr(environments, "_interactive", lambda: True)
    with pytest.raises(SystemExit):
        cli.main(["env", "register", "--id", "client-prod", "--kind", "production",
                  "--env-file", str(world["tmp"] / "sandbox.env"), "--by", "Lead"])
    assert world["conns"] == []


def test_list_shows_environments_without_server_names(world, monkeypatch, capsys) -> None:
    _register(world, monkeypatch, ["yes", "register echo-sandbox"])
    capsys.readouterr()
    assert cli.main(["env", "list"]) == 0
    out = capsys.readouterr().out
    assert "echo-sandbox" in out and "sandbox" in out and "db.example.com" not in out


def test_check_reports_a_match_or_names_the_mismatched_fields(world, monkeypatch, capsys) -> None:
    _register(world, monkeypatch, ["yes", "register echo-sandbox"])
    capsys.readouterr()
    assert cli.main(["env", "check", "echo-sandbox"]) == 0
    assert "matches" in capsys.readouterr().out

    def other(env, creds) -> FakeConnection:
        conn = FakeConnection()
        conn.fingerprint = ("energov_prod", "https://epl.example.com/", "2026.2.0.1", "svc_reader")
        return conn

    monkeypatch.setattr(environments, "CONNECT", other)
    assert cli.main(["env", "check", "echo-sandbox"]) == 1
    err = capsys.readouterr().err
    assert "server_build" in err and "2026.2.0.1" not in err


def test_client_init_binds_one_environment_and_records_the_library(world, monkeypatch, capsys) -> None:
    _register(world, monkeypatch, ["yes", "register echo-sandbox"])
    root = world["tmp"] / "work"
    assert cli.main(["client", "init", "example-county", "--environment", "echo-sandbox", "--root", str(root)]) == 0
    record = root / "clients" / "example-county" / "record"
    binding = json.loads((record / "client.json").read_text())
    assert (binding["client_id"], binding["environment_id"], binding["environment_kind"]) == (
        "example-county", "echo-sandbox", "sandbox")
    assert binding["output_root"] == "clients/example-county/out"
    assert binding["library"]["plugin_version"] and len(binding["library"]["queries_manifest_sha256"]) == 64
    assert (root / "clients" / "example-county" / "out").is_dir()


def test_client_init_is_idempotent_but_never_rebinds(world, monkeypatch, capsys) -> None:
    _register(world, monkeypatch, ["yes", "register echo-sandbox"])
    root = world["tmp"] / "work"
    args = ["client", "init", "example-county", "--environment", "echo-sandbox", "--root", str(root)]
    assert cli.main(args) == 0 and cli.main(args) == 0
    record = root / "clients" / "example-county" / "record"
    data = json.loads((record / "client.json").read_text())
    data["environment_id"] = "other-env"
    (record / "client.json").write_text(json.dumps(data))
    capsys.readouterr()
    assert cli.main(args) == 2 and "already bound" in capsys.readouterr().err


def test_client_init_refuses_an_unregistered_environment(world, monkeypatch, capsys) -> None:
    _register(world, monkeypatch, ["yes", "register echo-sandbox"])
    code = cli.main(["client", "init", "example-county", "--environment", "client-prod", "--root",
                     str(world["tmp"] / "work")])
    assert code == 2 and "client-prod" in capsys.readouterr().err


@pytest.mark.parametrize("client_id", ["Example County", "../x", "a"])
def test_client_ids_are_lowercase_slugs(world, monkeypatch, client_id: str) -> None:
    _register(world, monkeypatch, ["yes", "register echo-sandbox"])
    assert cli.main(["client", "init", client_id, "--environment", "echo-sandbox", "--root",
                     str(world["tmp"] / "work")]) == 2


def test_the_registry_file_written_by_register_is_owner_writable_only(world, monkeypatch) -> None:
    _register(world, monkeypatch, ["yes", "register echo-sandbox"])
    assert world["registry"].stat().st_mode & 0o022 == 0
    assert yaml.safe_load(world["registry"].read_text())["environments"][0]["id"] == "echo-sandbox"


LEGACY_ENV = ('export SQLCMD_SERVER="legacy.example.com"\nexport SQLCMD_DATABASE="cityview_example"\n'
              'export SQLCMD_USER="svc_reader"\nexport SQLCMD_PASSWORD="pw-1234"\n')


def _register_legacy(world, monkeypatch, answers: list[str], present: int = 1) -> int:
    (world["tmp"] / "cityview.env").write_text(LEGACY_ENV)

    def connect(env, creds) -> FakeConnection:
        conn = FakeConnection()
        conn.legacy_fingerprint = ("cityview_example", "LEGACYSQL01", present, "svc_reader")
        world["conns"].append(conn)
        return conn

    monkeypatch.setattr(environments, "CONNECT", connect)
    monkeypatch.setattr(environments, "_interactive", lambda: True)
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    return cli.main(["env", "register", "--id", "example-cityview", "--system", "legacy_cityview", "--kind",
                     "implementation", "--env-file", str(world["tmp"] / "cityview.env"), "--by", "Lead"])


def test_a_cityview_database_registers_with_its_server_name_and_marker(world, monkeypatch, capsys) -> None:
    assert _register_legacy(world, monkeypatch, ["yes", "register example-cityview"]) == 0
    env = registry.load(world["registry"]).get("example-cityview")
    assert env.system == "legacy_cityview" and env.allow_draft_scripts is False
    assert env.fingerprint == {"database": "cityview_example", "server_name": "LEGACYSQL01",
                               "marker": "LookupPRTypePermit"}


def test_a_database_without_the_cityview_marker_is_not_registered(world, monkeypatch, capsys) -> None:
    assert _register_legacy(world, monkeypatch, ["yes", "register example-cityview"], present=0) == 2
    assert "LookupPRTypePermit" in capsys.readouterr().err and not world["registry"].exists()


def test_client_init_binds_legacy_environments_and_adds_them_later(world, monkeypatch, capsys) -> None:
    _register(world, monkeypatch, ["yes", "register echo-sandbox"])
    _register_legacy(world, monkeypatch, ["yes", "register example-cityview"])
    root = world["tmp"] / "work"
    assert cli.main(["client", "init", "example-county", "--environment", "echo-sandbox", "--root", str(root)]) == 0
    assert cli.main(["client", "init", "example-county", "--environment", "echo-sandbox", "--legacy",
                     "example-cityview", "--root", str(root)]) == 0
    binding = json.loads((root / "clients" / "example-county" / "record" / "client.json").read_text())
    assert binding["environment_id"] == "echo-sandbox" and binding["legacy_environments"] == ["example-cityview"]


def test_a_legacy_binding_must_name_a_legacy_environment(world, monkeypatch, capsys) -> None:
    _register(world, monkeypatch, ["yes", "register echo-sandbox"])
    code = cli.main(["client", "init", "example-county", "--environment", "echo-sandbox", "--legacy", "echo-sandbox",
                     "--root", str(world["tmp"] / "work")])
    assert code == 2 and "legacy" in capsys.readouterr().err


def test_the_epl_binding_must_name_an_epl_environment(world, monkeypatch, capsys) -> None:
    _register_legacy(world, monkeypatch, ["yes", "register example-cityview"])
    code = cli.main(["client", "init", "example-county", "--environment", "example-cityview", "--root",
                     str(world["tmp"] / "work")])
    assert code == 2 and "EPL" in capsys.readouterr().err


def test_register_marks_a_clean_sandbox_as_the_baseline_without_draft_scripts(world, monkeypatch, capsys) -> None:
    code = _register(world, monkeypatch, ["yes", "register echo-sandbox"], "--purpose", "baseline")
    assert code == 0
    env = registry.load(world["registry"]).get("echo-sandbox")
    assert (env.purpose, env.allow_draft_scripts) == ("baseline", False)
    capsys.readouterr()
    assert cli.main(["env", "list"]) == 0 and "baseline" in capsys.readouterr().out
