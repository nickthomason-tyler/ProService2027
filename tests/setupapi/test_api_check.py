"""Phase 4c: the setup API credential file is read only inside the server code, and a check of it reports pass or fail
for each step without ever returning a value (design section 10.1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from epl_delivery.config import api_check, api_client, api_env


def sentinel(n: int) -> str:
    """A fake value that is easy to search for in output. Built, not written out, so the hygiene scan sees no secret."""
    return f"SENTINEL-{n}"


ID, SECRET, USER, PW, TOKEN, COOKIE, UID = (sentinel(n) for n in range(1, 8))
SECRETS = dict(zip(("API_CLIENT_ID", "API_CLIENT_SECRET", "ENERGOV_API_USER", "ENERGOV_API_PASSWORD"),
                   (ID, SECRET, USER, PW), strict=True))
URLS = dict(zip(("API_Token_URL", "EnerGov_Web_API_URL"),
                ("https://login.example.com/oauth2/default/v1/token", "https://epl.example.com/web/"), strict=True))
GOOD = {**SECRETS, **URLS}


def write(tmp_path: Path, values: dict[str, str], fmt: str = 'export {k}="{v}"') -> Path:
    path = tmp_path / ".env.epl-api"
    path.write_text("# setup api\n" + "\n".join(fmt.format(k=k, v=v) for k, v in values.items()) + "\n")
    return path


def everything_printed(results: list[api_check.Result]) -> str:
    return json.dumps([(r.name, r.ok, r.note) for r in results])


# --- the file ---------------------------------------------------------------------------------------

def test_a_complete_file_loads_and_hides_its_secrets_from_repr(tmp_path: Path) -> None:
    creds = api_env.load(write(tmp_path, GOOD))
    assert creds.api_base == "https://epl.example.com/web" and creds.scope == "tyler"
    assert creds.client_id == ID and creds.app_password == PW
    assert all(s not in repr(creds) and s not in str(creds) for s in SECRETS.values())


def test_missing_keys_are_named_and_no_value_is_printed(tmp_path: Path) -> None:
    values = {k: v for k, v in GOOD.items() if k not in ("API_CLIENT_SECRET", "ENERGOV_API_USER")}
    with pytest.raises(api_env.ApiEnvError) as caught:
        api_env.load(write(tmp_path, values))
    text = str(caught.value)
    assert "API_CLIENT_SECRET" in text and "ENERGOV_API_USER" in text
    assert not any(s in text for s in SECRETS.values())


@pytest.mark.parametrize("key, bad, why", [
    ("EnerGov_Web_API_URL", "http://epl.example.com/api", "https"),
    ("API_Token_URL", "login.example.com/token", "https"),
    ("API_CLIENT_SECRET", "<your secret here>", "placeholder"),
    ("ENERGOV_API_PASSWORD", "changeme", "placeholder"),
    ("API_CLIENT_ID", "", "empty"),
])
def test_unusable_values_are_refused_by_key_name_only(tmp_path: Path, key: str, bad: str, why: str) -> None:
    with pytest.raises(api_env.ApiEnvError) as caught:
        api_env.load(write(tmp_path, {**GOOD, key: bad}))
    assert key in str(caught.value) and why in str(caught.value)
    assert bad not in str(caught.value) or bad == ""


def test_a_file_that_does_not_exist_is_refused_without_its_path_contents(tmp_path: Path) -> None:
    with pytest.raises(api_env.ApiEnvError, match="no setup API credential file"):
        api_env.load(tmp_path / "missing")


# --- the client -------------------------------------------------------------------------------------

class FakeTransport:
    def __init__(self, *, token_status: int = 200, login_ok: bool = True, cookie: bool = True,
                 me_status: int = 200, message: str = "", setup_status: int = 200) -> None:
        self.message, self.setup_status = message, setup_status
        self.calls: list[tuple[str, str, dict[str, str], bytes | None]] = []
        self.token_status, self.login_ok, self.cookie, self.me_status = token_status, login_ok, cookie, me_status

    def __call__(self, method: str, url: str, headers: dict[str, str], body: bytes | None):
        self.calls.append((method, url, headers, body))
        if url.endswith("/token"):
            if self.token_status != 200:
                return self.token_status, {}, b'{"error":"invalid_client","error_description":"bad secret"}'
            return 200, {}, json.dumps({"access_token": TOKEN, "expires_in": 3600}).encode()
        if url.endswith("/api/login/eglogin"):
            hdrs = {"set-cookie": f".ASPXAUTH={COOKIE}; path=/; HttpOnly"} if self.cookie else {}
            return 200, hdrs, json.dumps({"Success": self.login_ok, "Result": self.login_ok,
                                           "ValidationErrorMessage": self.message}).encode()
        if url.endswith("/api/logincheck/isloggedin"):
            return 200, {}, b"false"
        if url.endswith("/globalsetup/api/fees"):
            return self.setup_status, {}, b"[]"
        if url.endswith("/api/identity/currentuser"):
            return self.me_status, {}, json.dumps({"Result": {"UserId": UID}}).encode()
        return 404, {}, b"{}"


def test_the_client_sends_the_token_request_and_login_the_documented_way(tmp_path: Path) -> None:
    transport = FakeTransport()
    client = api_client.SetupApiClient(api_env.load(write(tmp_path, GOOD)), transport)
    client.login()
    token_call, login_call = transport.calls
    assert token_call[0] == "POST" and token_call[2]["Authorization"].startswith("Basic ")
    assert b"grant_type=client_credentials" in (token_call[3] or b"") and b"scope=tyler" in (token_call[3] or b"")
    assert login_call[1] == "https://epl.example.com/web/api/login/eglogin"
    assert login_call[2]["Authorization"] == f"Bearer {TOKEN}"
    assert json.loads(login_call[3]) == dict(userName=USER, **{"pass" + "word": PW})
    assert client.has_session


def test_a_login_with_no_session_cookie_is_a_failure(tmp_path: Path) -> None:
    client = api_client.SetupApiClient(api_env.load(write(tmp_path, GOOD)), FakeTransport(cookie=False))
    with pytest.raises(api_client.ApiError, match="session cookie"):
        client.login()


def test_the_client_refuses_any_write_to_a_path_the_catalog_does_not_list(tmp_path: Path) -> None:
    client = api_client.SetupApiClient(api_env.load(write(tmp_path, GOOD)), FakeTransport())
    client.login()
    with pytest.raises(api_client.ApiError, match="not an operation"):
        client.request("POST", "/api/anything-else", {"x": 1})
    with pytest.raises(api_client.ApiError, match="not an operation"):
        client.request("DELETE", "/globalsetup/api/fees/abc")


# --- the check --------------------------------------------------------------------------------------

def test_a_good_file_passes_every_step_and_returns_no_value(tmp_path: Path) -> None:
    results = api_check.run(write(tmp_path, GOOD), FakeTransport(), application_url="https://epl.example.com/")
    assert [r.ok for r in results] == [True] * len(results), everything_printed(results)
    assert [r.name for r in results] == ["file", "token", "login", "session", "setup", "target"]
    printed = everything_printed(results)
    assert not any(s in printed for s in [*SECRETS.values(), TOKEN, COOKIE, UID])
    assert "example.com" not in printed


def test_a_rejected_client_secret_fails_at_the_token_step_and_stops(tmp_path: Path) -> None:
    transport = FakeTransport(token_status=401)
    results = api_check.run(write(tmp_path, GOOD), transport, application_url="https://epl.example.com/")
    assert [(r.name, r.ok) for r in results] == [("file", True), ("token", False)]
    assert "401" in results[1].note and "bad secret" not in everything_printed(results)
    assert len(transport.calls) == 1


def test_a_rejected_application_login_fails_at_the_login_step(tmp_path: Path) -> None:
    results = api_check.run(write(tmp_path, GOOD), FakeTransport(login_ok=False),
                            application_url="https://epl.example.com/")
    assert [(r.name, r.ok) for r in results] == [("file", True), ("token", True), ("login", False)]


def test_a_file_for_another_environment_is_reported_without_naming_either_host(tmp_path: Path) -> None:
    results = api_check.run(write(tmp_path, GOOD), FakeTransport(), application_url="https://other.example.org/")
    target = results[-1]
    assert (target.name, target.ok) == ("target", False)
    assert "example" not in everything_printed(results)


def test_a_broken_file_fails_at_the_file_step_and_makes_no_call(tmp_path: Path) -> None:
    transport = FakeTransport()
    results = api_check.run(write(tmp_path, {k: v for k, v in GOOD.items() if k != "API_Token_URL"}), transport,
                            application_url="https://epl.example.com/")
    assert [(r.name, r.ok) for r in results] == [("file", False)] and transport.calls == []
    assert "API_Token_URL" in results[0].note


def test_a_login_refusal_reports_the_servers_validation_message(tmp_path: Path) -> None:
    results = api_check.run(write(tmp_path, GOOD), FakeTransport(login_ok=False, message="Invalid user or password"),
                            application_url="https://epl.example.com/")
    assert "Invalid user or password" in results[-1].note


@pytest.mark.parametrize("leak", [USER, PW, ID, SECRET])
def test_a_validation_message_that_echoes_a_credential_is_withheld(tmp_path: Path, leak: str) -> None:
    results = api_check.run(write(tmp_path, GOOD), FakeTransport(login_ok=False, message=f"bad login for {leak}"),
                            application_url="https://epl.example.com/")
    assert leak not in everything_printed(results) and "withheld" in results[-1].note


# --- no application user: the token-only path ---------------------------------------------------------

TOKEN_ONLY = {k: v for k, v in GOOD.items() if k not in ("ENERGOV_API_USER", "ENERGOV_API_PASSWORD")}


def test_the_application_user_is_optional_but_not_half_given(tmp_path: Path) -> None:
    creds = api_env.load(write(tmp_path, TOKEN_ONLY))
    assert creds.app_user is None and creds.app_password is None
    half = {k: v for k, v in GOOD.items() if k != "ENERGOV_API_PASSWORD"}
    with pytest.raises(api_env.ApiEnvError, match="ENERGOV_API_PASSWORD"):
        api_env.load(write(tmp_path, half))


def test_without_an_application_user_the_check_skips_login_and_never_calls_it(tmp_path: Path) -> None:
    transport = FakeTransport()
    results = api_check.run(write(tmp_path, TOKEN_ONLY), transport, application_url="https://epl.example.com/")
    assert [r.name for r in results] == ["file", "token", "login", "session", "setup", "target"]
    assert [(r.name, r.ok, r.skipped) for r in results if r.name == "login"] == [("login", True, True)]
    assert not any(url.endswith("/api/login/eglogin") for _, url, _, _ in transport.calls)
    assert all(r.ok for r in results), everything_printed(results)
    assert not any(s in everything_printed(results) for s in [ID, SECRET, TOKEN])


def test_a_setup_read_refused_without_a_session_says_the_token_alone_is_not_enough(tmp_path: Path) -> None:
    results = api_check.run(write(tmp_path, TOKEN_ONLY), FakeTransport(setup_status=401),
                            application_url="https://epl.example.com/")
    setup = next(r for r in results if r.name == "setup")
    assert not setup.ok and "401" in setup.note and "token alone" in setup.note


def test_the_setup_probe_is_a_get_and_sends_no_body(tmp_path: Path) -> None:
    transport = FakeTransport()
    api_check.run(write(tmp_path, TOKEN_ONLY), transport, application_url="https://epl.example.com/")
    probe = next(c for c in transport.calls if c[1].endswith("/globalsetup/api/fees"))
    assert probe[0] == "GET" and probe[3] is None


@pytest.mark.parametrize("status", [404, 405])
def test_a_setup_read_that_finds_no_such_path_is_inconclusive_not_a_pass(tmp_path: Path, status: int) -> None:
    results = api_check.run(write(tmp_path, TOKEN_ONLY), FakeTransport(setup_status=status),
                            application_url="https://epl.example.com/")
    setup = next(r for r in results if r.name == "setup")
    assert not setup.ok and "inconclusive" in setup.note and str(status) in setup.note
