"""Connections to a registered environment (R1, O14 decided as D28: the mssql-python driver).

The registry decides the server and database; the environment's `.env` supplies only the SQL user, its
password and the TLS settings. A `.env` that names a different server or database is refused, so a
`.env` cannot point a connection anywhere the registry does not. Every connection checks the
environment's fingerprint before it runs anything, with fixed code, and the values it observes never
leave the server: a mismatch names the fields, not the values.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import dotenv
from .registry import Environment, RegistryError, split_server


class ConnectionRefused(Exception):
    pass


class FingerprintMismatch(ConnectionRefused):
    pass


@dataclass(frozen=True)
class Credentials:
    user: str
    password: str = field(repr=False)
    encrypt: bool = True
    trust_cert: bool = False
    query_timeout: int = 30
    login_timeout: int = 15


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "y")


def credentials(env: Environment, env_file: Path) -> Credentials:
    if not Path(env_file).is_file():
        raise ConnectionRefused(f"no .env for environment {env.id!r} at the path its registry entry names")
    values = dotenv.load_env_file(Path(env_file))
    server = values.get("SQLCMD_SERVER")
    if server:
        try:
            named = split_server(server, values.get("SQLCMD_PORT"))
        except RegistryError as exc:
            raise ConnectionRefused(f"the .env for {env.id!r} has an unreadable server setting") from exc
        if named != (env.host, env.port):
            raise ConnectionRefused(
                f"the .env for {env.id!r} names a different server than its registry entry; only the registry "
                "decides where a connection goes"
            )
    database = values.get("SQLCMD_DATABASE")
    if database and database.strip().lower() != env.database.lower():
        raise ConnectionRefused(
            f"the .env for {env.id!r} names a different database than its registry entry; only the registry "
            "decides where a connection goes"
        )
    user = values.get("SQLCMD_USER", "").strip()
    pw = values.get("SQLCMD_PASSWORD") or values.get("SQLCMDPASSWORD") or ""
    if not user:
        raise ConnectionRefused(f"the .env for {env.id!r} does not set SQLCMD_USER")
    if not pw:
        raise ConnectionRefused(f"the .env for {env.id!r} does not set SQLCMD_PASSWORD")
    timeout = values.get("SQLCMD_QUERY_TIMEOUT", "").strip()
    return Credentials(
        user=user, password=pw,
        encrypt=_truthy(values.get("SQLCMD_ENCRYPT", "true")),
        trust_cert=_truthy(values.get("SQLCMD_TRUST_SERVER_CERTIFICATE")),
        query_timeout=int(timeout) if timeout.isdigit() else 30,
    )


def _braced(value: str) -> str:
    return "{" + value.replace("}", "}}") + "}"


def connection_string(env: Environment, creds: Credentials) -> str:
    return (
        f"Server=tcp:{env.host},{env.port};Database={_braced(env.database)};UID={_braced(creds.user)};"
        f"PWD={_braced(creds.password)};Encrypt={'yes' if creds.encrypt else 'no'};"
        f"TrustServerCertificate={'yes' if creds.trust_cert else 'no'};APP=epl-delivery;"
    )


Connect = Callable[..., Any]


def _default_connect(conn_str: str, *, autocommit: bool, timeout: int) -> Any:
    import mssql_python

    return mssql_python.connect(conn_str, autocommit=autocommit, timeout=timeout)


def open_connection(env: Environment, creds: Credentials, connect: Connect | None = None) -> Any:
    """Autocommit on, so the only transaction is the explicit BEGIN TRAN that the read path opens and
    always rolls back."""
    conn = (connect or _default_connect)(connection_string(env, creds), autocommit=True,
                                         timeout=creds.login_timeout)
    try:
        conn.timeout = creds.query_timeout
    except AttributeError:
        pass
    return conn


FINGERPRINT_SQL = (
    "SELECT DB_NAME() AS database_name, "
    "(SELECT TOP (1) STRINGVALUE FROM dbo.SETTINGS WHERE NAME = N'ApplicationURL') AS application_url, "
    "(SELECT TOP (1) STRINGVALUE FROM dbo.SETTINGS WHERE NAME = N'EnerGovEnterpriseServerBuild') AS server_build, "
    "SUSER_SNAME() AS login"
)


def _norm(name: str, value: Any) -> str:
    text = "" if value is None else str(value).strip()
    if name == "application_url":
        text = text.rstrip("/")
    return text.lower() if name in ("database", "application_url") else text


def read_fingerprint(cursor: Any) -> tuple[dict[str, Any], str]:
    """What this connection observes, by fixed code: (fingerprint values, SQL login). Only `epl env register`
    shows the values, to the person registering the environment; everything else compares them."""
    cursor.execute(FINGERPRINT_SQL)
    database, application_url, server_build, login = cursor.fetchone()
    return {"database": database, "application_url": application_url, "server_build": server_build}, str(login)


def check_fingerprint(env: Environment, cursor: Any) -> str:
    """Compare what this connection observes with the registry. Returns the SQL login for the audit log."""
    if env.system != "epl":
        raise FingerprintMismatch(f"environment {env.id!r} is not an EPL environment")
    observed, login = read_fingerprint(cursor)
    wrong = [k for k, v in observed.items() if _norm(k, v) != _norm(k, env.fingerprint.get(k))]
    if wrong:
        raise FingerprintMismatch(
            f"environment {env.id!r} does not match its registered fingerprint ({', '.join(wrong)}); nothing was "
            "run. If the environment was upgraded or refreshed, a person re-registers it"
        )
    return login
