"""R1: a connection reaches only the registered server and database, and checks the fingerprint first."""

from __future__ import annotations

from pathlib import Path

import pytest
from epl_delivery.db import connection
from epl_delivery.db.connection import ConnectionRefused, FingerprintMismatch
from epl_delivery.db.registry import Environment

FINGERPRINT = {"database": "energov_prod", "application_url": "https://epl.example.com/", "server_build": "2026.1.1.17"}


def _env(**over: object) -> Environment:
    base = dict(id="echo-sandbox", system="epl", kind="sandbox", server="db.example.com,1433", database="energov_prod",
                env_file="x.env", fingerprint=FINGERPRINT, scope_confirmed=True, registered_by="Lead",
                registered_on="2026-12-02", allow_draft_scripts=True)
    base.update(over)
    return Environment(**base)


def _env_file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "sandbox.env"
    path.write_text(text)
    return path


GOOD = ('export SQLCMD_SERVER="db.example.com"\nexport SQLCMD_PORT=1433\nexport SQLCMD_DATABASE="energov_prod"\n'
        'export SQLCMD_USER="svc_reader"\nexport SQLCMD_PASSWORD="s3cr;et}"\nexport SQLCMD_ENCRYPT=true\n'
        "export SQLCMD_TRUST_SERVER_CERTIFICATE=true\n")


def test_credentials_come_from_the_env_file(tmp_path: Path) -> None:
    creds = connection.credentials(_env(), _env_file(tmp_path, GOOD))
    assert (creds.user, creds.encrypt, creds.trust_cert, creds.query_timeout) == ("svc_reader", True, True, 30)
    assert "s3cr" not in repr(creds)


@pytest.mark.parametrize("line", [
    'export SQLCMD_SERVER="other.example.com"',
    'export SQLCMD_SERVER="db.example.com,1500"',
    'export SQLCMD_DATABASE="energov_live"',
])
def test_an_env_file_that_points_elsewhere_is_refused(tmp_path: Path, line: str) -> None:
    key = line.split("=")[0]
    text = "\n".join(x for x in GOOD.splitlines() if not x.startswith(key)) + "\n" + line + "\n"
    if "1500" in line:
        text = text.replace("export SQLCMD_PORT=1433\n", "")
    with pytest.raises(ConnectionRefused, match="registry"):
        connection.credentials(_env(), _env_file(tmp_path, text))


def test_server_names_compare_without_case_or_the_tcp_prefix(tmp_path: Path) -> None:
    text = GOOD.replace('SQLCMD_SERVER="db.example.com"', 'SQLCMD_SERVER="tcp:DB.Example.com"')
    assert connection.credentials(_env(), _env_file(tmp_path, text)).user == "svc_reader"


@pytest.mark.parametrize("key", ["SQLCMD_USER", "SQLCMD_PASSWORD"])
def test_a_missing_user_or_password_is_refused_without_echoing_values(tmp_path: Path, key: str) -> None:
    text = "\n".join(x for x in GOOD.splitlines() if not x.startswith(f"export {key}="))
    with pytest.raises(ConnectionRefused, match=key) as info:
        connection.credentials(_env(), _env_file(tmp_path, text))
    assert "s3cr" not in str(info.value)


def test_a_missing_env_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConnectionRefused, match="no .env"):
        connection.credentials(_env(), tmp_path / "absent.env")


def test_the_connection_string_uses_the_registry_target_and_braces_secrets(tmp_path: Path) -> None:
    text = connection.connection_string(_env(), connection.credentials(_env(), _env_file(tmp_path, GOOD)))
    assert "Server=tcp:db.example.com,1433;" in text
    assert "Database={energov_prod};" in text
    assert "UID={svc_reader};" in text
    assert "PWD={s3cr;et}}};" in text
    assert "Encrypt=yes;" in text and "TrustServerCertificate=yes;" in text


def test_pymssql_is_the_default_driver_and_gets_the_registry_target(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("EPL_SQL_DRIVER", raising=False)
    seen: dict = {}

    class FakeModule:
        @staticmethod
        def connect(**kwargs):
            seen.update(kwargs)
            return object()

    monkeypatch.setitem(__import__("sys").modules, "pymssql", FakeModule)
    connection.open_connection(_env(), connection.credentials(_env(), _env_file(tmp_path, GOOD)))
    assert (seen["server"], seen["port"], seen["database"], seen["user"]) == (
        "db.example.com", "1433", "energov_prod", "svc_reader")
    assert (seen["encryption"], seen["autocommit"], seen["tds_version"]) == ("require", True, "7.4")


def test_pymssql_refuses_an_environment_that_asks_for_certificate_verification(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("EPL_SQL_DRIVER", raising=False)
    text = GOOD.replace("SQLCMD_TRUST_SERVER_CERTIFICATE=true", "SQLCMD_TRUST_SERVER_CERTIFICATE=false")
    with pytest.raises(ConnectionRefused, match="certificate"):
        connection.open_connection(_env(), connection.credentials(_env(), _env_file(tmp_path, text)))


def test_an_unknown_driver_is_refused(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("EPL_SQL_DRIVER", "sqlcmd")
    with pytest.raises(ConnectionRefused, match="EPL_SQL_DRIVER"):
        connection.open_connection(_env(), connection.credentials(_env(), _env_file(tmp_path, GOOD)))


class _Cursor:
    def __init__(self, row: tuple) -> None:
        self.row = row
        self.description = [(c,) for c in ("database_name", "application_url", "server_build", "login")]
        self.executed: list[str] = []

    def execute(self, sql: str, params: tuple | None = None) -> _Cursor:
        self.executed.append(sql)
        return self

    def fetchone(self) -> tuple:
        return self.row

    def close(self) -> None:
        pass


def test_a_matching_fingerprint_returns_the_login(tmp_path: Path) -> None:
    cursor = _Cursor(("energov_prod", "https://epl.example.com/", "2026.1.1.17", "svc_reader"))
    assert connection.check_fingerprint(_env(), cursor) == "svc_reader"
    assert any("ApplicationURL" in s and "EnerGovEnterpriseServerBuild" in s for s in cursor.executed)


def test_the_application_url_compares_without_case_or_a_trailing_slash() -> None:
    cursor = _Cursor(("ENERGOV_PROD", "HTTPS://epl.example.com", "2026.1.1.17", "svc_reader"))
    assert connection.check_fingerprint(_env(), cursor) == "svc_reader"


@pytest.mark.parametrize("row, field", [
    (("energov_test", "https://epl.example.com/", "2026.1.1.17", "u"), "database"),
    (("energov_prod", "https://prod.example.com/", "2026.1.1.17", "u"), "application_url"),
    (("energov_prod", "https://epl.example.com/", "2026.2.0.1", "u"), "server_build"),
    (("energov_prod", None, "2026.1.1.17", "u"), "application_url"),
])
def test_a_fingerprint_mismatch_names_the_field_and_never_the_values(row: tuple, field: str) -> None:
    with pytest.raises(FingerprintMismatch) as info:
        connection.check_fingerprint(_env(), _Cursor(row))
    assert field in str(info.value)
    for value in row[1:3]:
        if value:
            assert value not in str(info.value)


LEGACY_FP = {"database": "cityview_example", "server_name": "LEGACYSQL01", "marker": "LookupPRTypePermit"}


def _legacy_env() -> Environment:
    return _env(id="example-cityview", system="legacy_cityview", kind="implementation", allow_draft_scripts=False,
                database="cityview_example", fingerprint=LEGACY_FP)


def test_a_cityview_fingerprint_checks_database_server_and_marker_table() -> None:
    cursor = _Cursor(("cityview_example", "LEGACYSQL01", 1, "svc_reader"))
    assert connection.check_fingerprint(_legacy_env(), cursor) == "svc_reader"
    sent = cursor.executed[0]
    assert "@@SERVERNAME" in sent and "OBJECT_ID(N'dbo.LookupPRTypePermit', N'U')" in sent


@pytest.mark.parametrize("row, field", [
    (("cityview_other", "LEGACYSQL01", 1, "u"), "database"),
    (("cityview_example", "OTHERSQL", 1, "u"), "server_name"),
    (("cityview_example", "LEGACYSQL01", 0, "u"), "marker"),
])
def test_a_cityview_mismatch_names_the_field(row: tuple, field: str) -> None:
    with pytest.raises(FingerprintMismatch, match=field):
        connection.check_fingerprint(_legacy_env(), _Cursor(row))


def test_the_older_trust_setting_name_is_read_too(tmp_path: Path) -> None:
    text = GOOD.replace("SQLCMD_TRUST_SERVER_CERTIFICATE=true", "SQLCMD_TRUST_SERVER_CERT=true")
    assert connection.credentials(_env(), _env_file(tmp_path, text)).trust_cert is True


def test_windows_authentication_is_refused(tmp_path: Path) -> None:
    text = GOOD + "export SQLCMD_USE_WINDOWS_AUTH=true\n"
    with pytest.raises(ConnectionRefused, match="Windows"):
        connection.credentials(_env(), _env_file(tmp_path, text))
