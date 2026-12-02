"""Connections to a registered environment (R1, O14 decided as D28).

The default transport is `pymssql`, whose wheel bundles FreeTDS and OpenSSL 3, so it needs nothing else on
the machine. Microsoft's `mssql-python` is the alternative (`EPL_SQL_DRIVER=mssql-python`) where its bundled
ODBC driver can load OpenSSL 1.0, 1.1 or 3.0, which on macOS means at Homebrew's unversioned `openssl` path;
on a Mac where that path holds OpenSSL 4 it cannot connect. Both are DB-API drivers with pyformat
parameters (`%s`), so the read path is the same on either.

The registry decides the server and database; the environment's `.env` supplies only the SQL user, its
password and the TLS settings. A `.env` that names a different server or database is refused, so a
`.env` cannot point a connection anywhere the registry does not. Every connection checks the
environment's fingerprint before it runs anything, with fixed code, and the values it observes never
leave the server: a mismatch names the fields, not the values.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import dotenv
from .registry import MARKER, Environment, RegistryError, split_server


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
    if _truthy(values.get("SQLCMD_USE_WINDOWS_AUTH")):
        raise ConnectionRefused(f"the .env for {env.id!r} asks for Windows authentication, which is not supported; "
                                "give a SQL user and password")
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
        trust_cert=_truthy(values.get("SQLCMD_TRUST_SERVER_CERTIFICATE", values.get("SQLCMD_TRUST_SERVER_CERT"))),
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


Connect = Callable[[Environment, Credentials], Any]
DRIVERS = ("pymssql", "mssql-python")


def _pymssql(env: Environment, creds: Credentials) -> Any:
    if not creds.trust_cert:
        raise ConnectionRefused(
            f"the .env for {env.id!r} asks for server certificate verification, which the pymssql transport does not "
            "do; use EPL_SQL_DRIVER=mssql-python on a machine where it can load OpenSSL 3"
        )
    import pymssql

    settings = {
        "server": env.host, "port": str(env.port), "database": env.database, "user": creds.user,
        "login_timeout": creds.login_timeout, "timeout": creds.query_timeout, "autocommit": True,
        "encryption": "require" if creds.encrypt else "off", "tds_version": "7.4", "appname": "epl-delivery",
    }
    settings["password"] = creds.password
    return pymssql.connect(**settings)


def _mssql_python(env: Environment, creds: Credentials) -> Any:
    import mssql_python

    conn = mssql_python.connect(connection_string(env, creds), autocommit=True, timeout=creds.login_timeout)
    conn.timeout = creds.query_timeout
    return conn


def open_connection(env: Environment, creds: Credentials, connect: Connect | None = None) -> Any:
    """Autocommit on, so the only transaction is the explicit BEGIN TRAN that the read path opens and
    always rolls back."""
    if connect is None:
        driver = os.environ.get("EPL_SQL_DRIVER", "pymssql")
        if driver not in DRIVERS:
            raise ConnectionRefused(f"EPL_SQL_DRIVER must be one of {', '.join(DRIVERS)}")
        connect = _pymssql if driver == "pymssql" else _mssql_python
    return connect(env, creds)


FINGERPRINT_SQL = (
    "SELECT DB_NAME() AS database_name, "
    "(SELECT TOP (1) STRINGVALUE FROM dbo.SETTINGS WHERE NAME = N'ApplicationURL') AS application_url, "
    "(SELECT TOP (1) STRINGVALUE FROM dbo.SETTINGS WHERE NAME = N'EnerGovEnterpriseServerBuild') AS server_build, "
    "SUSER_SNAME() AS login"
)


def _legacy_sql(marker: str) -> str:
    if not MARKER.match(marker):
        raise FingerprintMismatch("the fingerprint marker must be a bare table name")
    return (
        "SELECT DB_NAME() AS database_name, @@SERVERNAME AS server_name, "
        f"CASE WHEN OBJECT_ID(N'dbo.{marker}', N'U') IS NULL THEN 0 ELSE 1 END AS marker_present, "
        "SUSER_SNAME() AS login"
    )


def read_fingerprint(cursor: Any, system: str = "epl", marker: str | None = None) -> tuple[dict[str, Any], str]:
    """What this connection observes, by fixed code: (fingerprint values, SQL login). Only `epl env register`
    shows the values, to the person registering the environment; everything else compares them. For a
    legacy system the marker is a table that must exist; `marker` is its name when present, else empty."""
    if system == "epl":
        cursor.execute(FINGERPRINT_SQL)
        database, application_url, server_build, login = cursor.fetchone()
        return {"database": database, "application_url": application_url, "server_build": server_build}, str(login)
    if system == "legacy_cityview":
        cursor.execute(_legacy_sql(marker or ""))
        database, server_name, present, login = cursor.fetchone()
        return {"database": database, "server_name": server_name, "marker": marker if int(present) else ""}, str(login)
    raise FingerprintMismatch(f"no fingerprint check for system {system!r}")


def _norm(name: str, value: Any) -> str:
    text = "" if value is None else str(value).strip()
    if name == "application_url":
        text = text.rstrip("/")
    return text.lower() if name in ("database", "application_url", "server_name", "marker") else text


def check_fingerprint(env: Environment, cursor: Any) -> str:
    """Compare what this connection observes with the registry. Returns the SQL login for the audit log."""
    observed, login = read_fingerprint(cursor, env.system, env.fingerprint.get("marker"))
    wrong = [k for k, v in observed.items() if _norm(k, v) != _norm(k, env.fingerprint.get(k))]
    if wrong:
        raise FingerprintMismatch(
            f"environment {env.id!r} does not match its registered fingerprint ({', '.join(wrong)}); nothing was "
            "run. If the environment was upgraded or refreshed, a person re-registers it"
        )
    return login
