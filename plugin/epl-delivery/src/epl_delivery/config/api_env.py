"""The setup API credential file (`.env.epl-api`), read only inside server code (docs/design/epl-config.md 10.1).

Two layers of credentials, as ECHO-CX `connections/energov_api.py` documents: an Okta client id and secret for a bearer
token, and an EPL application user's name and password for the `.ASPXAUTH` session. Every message here names a key and
a reason, never a value, so a log line or a tool result cannot carry a secret.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from epl_delivery.db import dotenv

REQUIRED = ("API_CLIENT_ID", "API_CLIENT_SECRET", "API_Token_URL", "EnerGov_Web_API_URL")
# The EPL application user is optional (a setup may have none), but a user without a password, or the reverse, is a
# mistake, so the two come together or not at all.
APP_LOGIN = ("ENERGOV_API_USER", "ENERGOV_API_PASSWORD")
URL_KEYS = ("API_Token_URL", "EnerGov_Web_API_URL")
PLACEHOLDER = re.compile(r"(?i)^(?:[<${%]|your|example|changeme|placeholder|x{3,}|\*{3,})")
DEFAULT_SCOPE = "tyler"


class ApiEnvError(Exception):
    pass


@dataclass(frozen=True)
class ApiCredentials:
    api_base: str
    token_url: str
    client_id: str = field(repr=False)
    client_secret: str = field(repr=False)
    app_user: str | None = field(repr=False, default=None)
    app_password: str | None = field(repr=False, default=None)
    scope: str = DEFAULT_SCOPE

    @property
    def has_app_login(self) -> bool:
        return self.app_user is not None and self.app_password is not None

    def __str__(self) -> str:
        return "ApiCredentials(...)"


def load(path: Path) -> ApiCredentials:
    path = Path(path)
    if not path.is_file():
        raise ApiEnvError("no setup API credential file at the path given")
    values = dotenv.load_env_file(path)
    problems: list[str] = []
    for key in REQUIRED:
        value = values.get(key)
        if value is None:
            problems.append(f"{key}: missing")
        elif not value.strip():
            problems.append(f"{key}: empty")
        elif PLACEHOLDER.match(value.strip()):
            problems.append(f"{key}: still a placeholder")
        elif key in URL_KEYS and not value.strip().lower().startswith("https://"):
            problems.append(f"{key}: must be an https URL")
    given = [key for key in APP_LOGIN if (values.get(key) or "").strip()]
    if len(given) == 1:
        absent = next(key for key in APP_LOGIN if key not in given)
        problems.append(f"{absent}: missing (the other half of the application login is set)")
    for key in given:
        if PLACEHOLDER.match(values[key].strip()):
            problems.append(f"{key}: still a placeholder")
    if problems:
        raise ApiEnvError("the setup API credential file is not usable: " + "; ".join(problems))
    return ApiCredentials(
        api_base=values["EnerGov_Web_API_URL"].strip().rstrip("/"), token_url=values["API_Token_URL"].strip(),
        client_id=values["API_CLIENT_ID"], client_secret=values["API_CLIENT_SECRET"],
        app_user=values["ENERGOV_API_USER"] if len(given) == 2 else None,
        app_password=values["ENERGOV_API_PASSWORD"] if len(given) == 2 else None,
        scope=(values.get("API_SCOPE") or DEFAULT_SCOPE).strip())
