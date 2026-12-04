"""Check a setup API credential file step by step and report pass or fail for each, with no value in the output.

    python -m epl_delivery.config.api_check <file> <environment-id>

Steps: the file is complete and well formed; the Okta token request succeeds; the application login succeeds and sets a
session; an authenticated read is accepted; and the API host is the one the registry's `application_url` names. A step
that fails ends the check, so a bad secret is never retried against the next layer.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from epl_delivery.config import api_client, api_env


@dataclass(frozen=True)
class Result:
    name: str
    ok: bool
    note: str
    skipped: bool = False


def run(path: Path, transport: api_client.Transport | None = None, *, application_url: str) -> list[Result]:
    try:
        creds = api_env.load(path)
    except api_env.ApiEnvError as exc:
        return [Result("file", False, str(exc))]
    results = [Result("file", True, "the required settings are present and well formed")]
    client = api_client.SetupApiClient(creds, transport)
    try:
        client.token()
        results.append(Result("token", True, "the client id and secret were accepted"))
    except api_client.ApiError as exc:
        return [*results, Result("token", False, str(exc))]
    if creds.has_app_login:
        try:
            client.login()
            results.append(Result("login", True, "the application user was accepted and a session was set"))
        except api_client.ApiError as exc:
            return [*results, Result("login", False, str(exc))]
    else:
        results.append(Result("login", True, "no application user in the file, so no login was made", skipped=True))
    try:
        accepted = client.current_user() if client.has_session else client.reachable()
    except api_client.ApiError as exc:
        return [*results, Result("session", False, str(exc))]
    if client.has_session:
        note = "an authenticated read was accepted" if accepted else "an authenticated read was refused"
    else:
        note = "the API host accepts the token" if accepted else "the API host did not accept the token"
    results.append(Result("session", accepted, note))
    status = client.setup_read_status()
    via = "the session" if client.has_session else "the token alone"
    if status in (401, 403):
        note = f"a read of the setup API was refused with {via} (HTTP {status})"
        if not client.has_session:
            note += "; setup calls need an application login"
        results.append(Result("setup", False, note))
    elif status in (404, 405):
        results.append(Result("setup", False, f"inconclusive: the probe path was not found (HTTP {status}), so this "
                                              f"does not show whether {via} is enough for setup calls"))
    else:
        results.append(Result("setup", 200 <= status < 300, f"a read of the setup API with {via} gave HTTP {status}"))
    same = urlparse(creds.api_base).hostname == urlparse(application_url).hostname
    results.append(Result("target", same, "the API host is the registered environment's application host" if same
                          else "the API host differs from the registered environment's application host"))
    return results


def main(argv: list[str] | None = None) -> int:
    from epl_delivery.db import registry

    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("usage: python -m epl_delivery.config.api_check <file> <environment-id>")
        return 2
    env = registry.load().get(args[1])
    results = run(Path(args[0]), application_url=env.fingerprint["application_url"])
    for r in results:
        print(f"{'SKIP' if r.skipped else 'PASS' if r.ok else 'FAIL'}  {r.name}: {r.note}")
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
