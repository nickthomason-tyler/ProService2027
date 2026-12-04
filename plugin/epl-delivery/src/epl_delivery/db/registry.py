"""The environment registry (docs/ARCHITECTURE.md, Environment registry).

Only the registry decides which environments exist: a `.env` cannot register its own environment, and
Production is never registered (O13). The registry lives at user level, outside the repo and the
plugin cache (D28): `~/.config/epl-delivery/environments.yaml`, or the path in `EPL_REGISTRY`. A lead
owns it; the loader refuses a file that other users can write. A person adds an entry with
`epl env register` in an interactive terminal.
"""

from __future__ import annotations

import os
import re
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator


class RegistryError(Exception):
    pass


class Kind(StrEnum):
    sandbox = "sandbox"
    test = "test"
    implementation = "implementation"


class System(StrEnum):
    epl = "epl"
    legacy_cityview = "legacy_cityview"


FINGERPRINT_FIELDS = {
    System.epl: ("database", "application_url", "server_build"),
    System.legacy_cityview: ("database", "server_name", "marker"),
}
MARKER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
DEFAULT_OUTPUT_ROOT = "clients/{client_id}/out"
ID_PATTERN = r"^[a-z0-9][a-z0-9-]{1,62}$"


class Environment(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, use_enum_values=True)

    id: str = Field(pattern=ID_PATTERN)
    system: System
    kind: Kind
    server: str = Field(min_length=1)
    database: str = Field(min_length=1)
    env_file: str = Field(min_length=1)
    fingerprint: dict[str, str]
    scope_confirmed: bool
    registered_by: str = Field(min_length=1)
    registered_on: str = Field(min_length=1)
    allow_draft_scripts: bool = False
    output_root: str = DEFAULT_OUTPUT_ROOT
    row_budget: int = Field(default=5000, ge=1, le=100_000)
    # build: an environment work happens in. baseline: a clean EPL sandbox whose configuration is the
    # reference A&D compares clients against (D33); it never takes draft scripts or catalog writes.
    purpose: Literal["build", "baseline"] = "build"
    # The application user (a login name in USERS) recorded as the author of every change `epl-config` makes in this
    # environment. The tool resolves its SUSERGUID at run time with a fixed query; a person sets it (Phase 4).
    changed_by_login: str | None = None

    @field_validator("changed_by_login")
    @classmethod
    def _login(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if not value.strip() or len(value) > 128 or any(ord(c) < 32 for c in value):
            raise ValueError("changed_by_login must be a login name of 1 to 128 characters with no control characters")
        return value

    @field_validator("registered_on", mode="before")
    @classmethod
    def _date_text(cls, value: Any) -> Any:
        return value.isoformat() if hasattr(value, "isoformat") else value

    @field_validator("output_root")
    @classmethod
    def _under_clients(cls, value: str) -> str:
        parts = PurePosixPath(value).parts
        if value.startswith("/") or len(parts) < 3 or parts[0] != "clients" or ".." in parts:
            raise ValueError("output_root must be a relative path under clients/, such as clients/{client_id}/out")
        return value

    @model_validator(mode="after")
    def _rules(self) -> Environment:
        if not self.scope_confirmed:
            raise ValueError(
                "scope_confirmed must be true: a person confirms the SQL user is scoped to this database with no "
                "grants on any production database before the environment is registered"
            )
        if self.allow_draft_scripts and self.kind != Kind.sandbox.value:
            raise ValueError("allow_draft_scripts may be true only for a sandbox")
        if self.purpose == "baseline" and (self.kind != Kind.sandbox.value or self.system != System.epl.value):
            raise ValueError("a baseline must be an EPL sandbox")
        if self.purpose == "baseline" and self.allow_draft_scripts:
            raise ValueError("a baseline sandbox never takes draft scripts, so allow_draft_scripts must be false")
        missing = [f for f in FINGERPRINT_FIELDS[System(self.system)] if not self.fingerprint.get(f)]
        if missing:
            raise ValueError(f"fingerprint is missing {', '.join(missing)}")
        if "marker" in self.fingerprint and not MARKER.match(self.fingerprint["marker"]):
            raise ValueError("fingerprint marker must be a bare table name")
        return self

    @property
    def host(self) -> str:
        return split_server(self.server)[0]

    @property
    def port(self) -> int:
        return split_server(self.server)[1]


def split_server(server: str, port: str | int | None = None) -> tuple[str, int]:
    """`tcp:Host,1433` or `host` plus a separate port, as (lowercase host, port). 1433 by default."""
    text = re.sub(r"^tcp:", "", server.strip(), flags=re.I)
    host, _, inline = text.partition(",")
    chosen = inline.strip() or (str(port).strip() if port not in (None, "") else "1433")
    if not chosen.isdigit():
        raise RegistryError(f"port {chosen!r} is not a number")
    return host.strip().lower(), int(chosen)


class Registry:
    def __init__(self, path: Path, environments: list[Environment]) -> None:
        self.path = path
        self.environments = {e.id: e for e in environments}

    def get(self, env_id: str) -> Environment:
        if env_id not in self.environments:
            raise RegistryError(
                f"environment {env_id!r} is not registered in {self.path}; only a person registers one, with "
                "`epl env register`"
            )
        return self.environments[env_id]

    def env_file(self, env_id: str) -> Path:
        path = Path(os.path.expanduser(self.get(env_id).env_file))
        return path if path.is_absolute() else self.path.parent / path


def default_path() -> Path:
    override = os.environ.get("EPL_REGISTRY")
    return Path(override) if override else Path.home() / ".config" / "epl-delivery" / "environments.yaml"


def _check_mode(path: Path) -> None:
    if path.stat().st_mode & 0o022:
        raise RegistryError(f"the registry {path} is writable by other users; run `chmod go-w` on it")


def _entries(path: Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(path.read_text()) or {}
    if not isinstance(data, dict) or not isinstance(data.get("environments", []), list):
        raise RegistryError(f"{path} must hold a mapping with an `environments` list")
    return data.get("environments") or []


def load(path: Path | None = None) -> Registry:
    path = Path(path) if path else default_path()
    if not path.is_file():
        raise RegistryError(
            f"no environment registry at {path}; a person registers an environment with `epl env register`"
        )
    _check_mode(path)
    environments: list[Environment] = []
    for raw in _entries(path):
        try:
            env = Environment(**raw)
        except ValidationError as exc:
            label = raw.get("id", "?") if isinstance(raw, dict) else "?"
            problems = "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'entry'}: {e['msg']}" for e in exc.errors())
            raise RegistryError(f"registry entry {label!r} is invalid: {problems}") from exc
        if any(e.id == env.id for e in environments):
            raise RegistryError(f"environment id {env.id!r} appears more than once in {path}")
        environments.append(env)
    return Registry(path, environments)


def add(path: Path, env: Environment) -> None:
    """Append an entry. Called only by `epl env register`, after a person confirms it in a terminal."""
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = _entries(path) if path.is_file() else []
    if any(isinstance(e, dict) and e.get("id") == env.id for e in entries):
        raise RegistryError(f"environment {env.id!r} is already registered in {path}")
    entries.append(env.model_dump(mode="json"))
    tmp = path.with_suffix(".tmp")
    tmp.write_text(yaml.safe_dump({"environments": entries}, sort_keys=False))
    tmp.chmod(0o644)
    tmp.replace(path)
