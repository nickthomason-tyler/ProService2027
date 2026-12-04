"""A small client for the EnerGov setup API: Okta token, application login, and the listed endpoints only.

Nothing here takes a path from an agent. A write goes only to an endpoint the in-bounds list names, and a read only to
the one identity check. Errors carry the HTTP status, never a response body, which can echo what was sent.
"""

from __future__ import annotations

import base64
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from typing import Any

from epl_delivery.config.api_env import ApiCredentials

Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, dict[str, str], bytes]]
LOGIN_PATH = "/api/login/eglogin"
IDENTITY_PATH = "/api/identity/currentuser"
REACH_PATH = "/api/logincheck/isloggedin"
SETUP_PROBE_PATH = "/globalsetup/api/fees"
COOKIE = ".ASPXAUTH"


class ApiError(Exception):
    pass


def _ssl_context() -> ssl.SSLContext:
    try:
        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:  # pragma: no cover - truststore is a declared dependency
        return ssl.create_default_context()


def urllib_transport(timeout: int = 30) -> Transport:
    context = _ssl_context()

    def send(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, dict[str, str], bytes]:
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
                return response.status, _headers(response.headers), response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, _headers(exc.headers), b""
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ApiError(f"the request could not be sent ({type(exc).__name__})") from exc

    return send


def _headers(message: Any) -> dict[str, str]:
    out = {k.lower(): v for k, v in message.items() if k.lower() != "set-cookie"}
    cookies = message.get_all("Set-Cookie") or []
    if cookies:
        out["set-cookie"] = "\n".join(cookies)
    return out


class SetupApiClient:
    def __init__(self, creds: ApiCredentials, transport: Transport | None = None,
                 allowed_writes: Iterable[str] = ()) -> None:
        self._creds = creds
        self._send = transport or urllib_transport()
        self._allowed = frozenset(" ".join(call.split()).lower() for call in allowed_writes)
        self._token: str | None = None
        self._token_until = 0.0
        self._session: str | None = None

    @property
    def has_session(self) -> bool:
        return self._session is not None

    def token(self) -> str:
        if self._token and time.time() < self._token_until:
            return self._token
        basic = base64.b64encode(f"{self._creds.client_id}:{self._creds.client_secret}".encode()).decode()
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "scope": self._creds.scope}).encode()
        status, _, payload = self._send("POST", self._creds.token_url, {
            "Authorization": f"Basic {basic}", "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json"}, body)
        if status != 200:
            raise ApiError(f"the token request was refused (HTTP {status})")
        try:
            data = json.loads(payload)
            self._token = str(data["access_token"])
            self._token_until = time.time() + int(data.get("expires_in", 3600)) - 60
        except (ValueError, KeyError, TypeError) as exc:
            raise ApiError("the token response was not understood") from exc
        return self._token

    def _call(self, method: str, path: str, body: Any = None) -> tuple[int, dict[str, str], Any]:
        headers = {"Authorization": f"Bearer {self.token()}", "Accept": "application/json"}
        if self._session:
            headers["Cookie"] = f"{COOKIE}={self._session}"
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        status, response_headers, payload = self._send(method, f"{self._creds.api_base}{path}", headers, data)
        try:
            parsed = json.loads(payload) if payload else None
        except ValueError:
            parsed = None
        return status, response_headers, parsed

    def login(self) -> None:
        if not self._creds.has_app_login:
            raise ApiError("the credential file has no application user, so there is no login to make")
        user, pw = self._creds.app_user, self._creds.app_password
        status, headers, result = self._call("POST", LOGIN_PATH, {"userName": user, "password": pw})
        if status != 200 or not isinstance(result, dict) or not (result.get("Success") and result.get("Result")):
            raise ApiError(f"the application login was refused (HTTP {status}){self._server_message(result)}")
        for cookie in headers.get("set-cookie", "").split("\n"):
            if cookie.startswith(f"{COOKIE}="):
                self._session = cookie.split(";", 1)[0].split("=", 1)[1]
        if self._session is None:
            raise ApiError("the login succeeded but set no session cookie")

    def _server_message(self, result: Any) -> str:
        """The server's own validation text, unless it echoes any credential (then it is withheld)."""
        text = ""
        if isinstance(result, dict):
            text = str(result.get("ValidationErrorMessage") or result.get("ErrorMessage") or "").strip()
        if not text:
            return ""
        c = self._creds
        if any(v and v.lower() in text.lower() for v in (c.app_user, c.app_password, c.client_id, c.client_secret)):
            return ": the server's message is withheld because it repeats a credential"
        return f': the server said "{text[:200]}"'

    def reachable(self) -> bool:
        """True when the API host accepts the bearer token (an endpoint that needs no application login)."""
        status, _, _ = self._call("GET", REACH_PATH)
        return status == 200

    def setup_read_status(self) -> int:
        """The HTTP status of one read of a setup collection: whether the token (and session, if any) is accepted
        there. Nothing is written, and the body is discarded."""
        status, _, _ = self._call("GET", SETUP_PROBE_PATH)
        return status

    def current_user(self) -> bool:
        """True when the session is accepted by an authenticated read."""
        status, _, result = self._call("GET", IDENTITY_PATH)
        return status == 200 and isinstance(result, dict) and bool(result.get("Result"))

    def request(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        """A call to an endpoint on the in-bounds list. Anything else is refused before it is sent."""
        key = f"{method.upper()} {path.lstrip('/')}".lower()
        if key not in self._allowed:
            raise ApiError(f"{method.upper()} {path} is not an operation the catalog lists")
        if not self._session:
            raise ApiError("log in before calling an operation")
        status, _, result = self._call(method.upper(), path if path.startswith("/") else f"/{path}", body)
        return status, result
