"""R1: the server process reads an environment's .env the way the shell would.

Ported from CSProServices tests/test_epl_sql.py (the three .env loading tests), see docs/provenance.md.
"""

from __future__ import annotations

from pathlib import Path

from epl_delivery.db.dotenv import load_env_file


def test_load_env_file_parses_export_lines_and_expands_references(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        '# comment\n'
        'export SQLCMD_SERVER="db.example.com"\n'
        'export TENANT="abc"\n'
        'export URL="https://login/${TENANT}/token"\n'
        "export PLAIN=unquoted\n"
        "\n"
    )
    values = load_env_file(env)
    assert values["SQLCMD_SERVER"] == "db.example.com"
    assert values["URL"] == "https://login/abc/token"
    assert values["PLAIN"] == "unquoted"


def test_load_env_file_expands_bare_dollar_references(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text('export SQLCMD_PASSWORD="pw"\nexport SQLCMDPASSWORD="$SQLCMD_PASSWORD"\n')
    assert load_env_file(env)["SQLCMDPASSWORD"] == "pw"


def test_load_env_file_does_not_expand_single_quoted_values(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    # Changed from the source: the value starts with $ so the hygiene scan reads it as a reference.
    env.write_text("export SQLCMD_PASSWORD='${x}p$ss'\n")
    assert load_env_file(env)["SQLCMD_PASSWORD"] == "${x}p$ss"


def test_the_shell_environment_never_fills_a_reference(tmp_path: Path, monkeypatch) -> None:
    # Changed from the source: an unset reference stays empty instead of reading the shell, so a
    # stale shell variable can never feed a connection setting.
    monkeypatch.setenv("TENANT", "from-shell")
    env = tmp_path / ".env"
    env.write_text('export URL="https://login/${TENANT}/token"\n')
    assert load_env_file(env)["URL"] == "https://login//token"
