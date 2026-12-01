"""Phase 8: the network fetcher sends GET only, names itself, caps size, paces requests and guards redirects.

No test here touches a network. A fake urllib handler answers every https request in memory.
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
import urllib.response
from email.message import Message
from pathlib import Path

import pytest
from epl_delivery.intake.crawler import USER_AGENT, FetchError, NetworkFetcher, RedirectRefused


class FakeWeb(urllib.request.BaseHandler):
    handler_order = 100  # ahead of the real HTTPS handler

    def __init__(self, pages: dict[str, tuple[int, dict[str, str], bytes]]) -> None:
        self.pages = pages
        self.requests: list[tuple[str, str, str | None, float | None]] = []

    def https_open(self, request: urllib.request.Request):
        self.requests.append((request.get_method(), request.full_url, request.get_header("User-agent"),
                              request.timeout))
        if request.full_url not in self.pages:
            raise urllib.error.URLError("no route to host")
        status, headers, body = self.pages[request.full_url]
        message = Message()
        for key, value in headers.items():
            message[key] = value
        response = urllib.response.addinfourl(io.BytesIO(body), message, request.full_url, status)
        response.msg = "OK" if status < 300 else "Status"
        return response


def _fetcher(pages, **options) -> tuple[NetworkFetcher, FakeWeb]:
    web = FakeWeb(pages)
    options.setdefault("sleep", lambda _seconds: None)
    return NetworkFetcher(handlers=[web], **options), web


HTML = {"Content-Type": "text/html; charset=utf-8"}


def test_fetch_is_a_get_with_the_epl_delivery_user_agent_and_a_20_second_timeout() -> None:
    fetcher, web = _fetcher({"https://example.gov/": (200, HTML, b"<p>hi</p>")})
    result = fetcher.fetch("https://example.gov/", lambda _url: True)
    assert (result.status, result.content_type, result.body) == (200, "text/html", b"<p>hi</p>")
    assert result.final_url == "https://example.gov/"
    assert web.requests == [("GET", "https://example.gov/", USER_AGENT, 20)]
    manifest = json.loads((Path(__file__).resolve().parents[2] / "plugin" / "epl-delivery" / ".claude-plugin"
                           / "plugin.json").read_text())
    assert USER_AGENT == f"EPLDelivery/{manifest['version']} (Tyler Technologies)"  # follows the release


def test_http_error_returns_its_status() -> None:
    fetcher, _ = _fetcher({"https://example.gov/missing": (404, HTML, b"gone")})
    assert fetcher.fetch("https://example.gov/missing", lambda _url: True).status == 404


def test_body_over_the_cap_is_an_error_not_a_truncated_page() -> None:
    fetcher, _ = _fetcher({"https://example.gov/big": (200, HTML, b"x" * 11)}, max_bytes=10)
    with pytest.raises(FetchError, match="cap"):
        fetcher.fetch("https://example.gov/big", lambda _url: True)


def test_network_failure_is_a_fetch_error() -> None:
    fetcher, _ = _fetcher({})
    with pytest.raises(FetchError, match="no route"):
        fetcher.fetch("https://example.gov/", lambda _url: True)


def test_allowed_redirect_is_followed_and_reports_the_final_url() -> None:
    fetcher, _ = _fetcher({
        "https://example.gov/old": (302, {"Location": "https://example.gov/new"}, b""),
        "https://example.gov/new": (200, HTML, b"new"),
    })
    result = fetcher.fetch("https://example.gov/old", lambda _url: True)
    assert (result.final_url, result.body) == ("https://example.gov/new", b"new")


def test_refused_redirect_is_never_requested() -> None:
    fetcher, web = _fetcher({
        "https://example.gov/apply": (302, {"Location": "https://vendor.example.com/apply"}, b""),
    })
    with pytest.raises(RedirectRefused) as caught:
        fetcher.fetch("https://example.gov/apply", lambda url: "vendor" not in url)
    assert caught.value.target == "https://vendor.example.com/apply"
    assert [r[1] for r in web.requests] == ["https://example.gov/apply"]


def test_requests_are_spaced_by_the_delay() -> None:
    sleeps: list[float] = []
    fetcher, _ = _fetcher({"https://example.gov/": (200, HTML, b"x")}, sleep=sleeps.append, clock=lambda: 100.0)
    fetcher.fetch("https://example.gov/", lambda _url: True)
    assert sleeps == []
    fetcher.fetch("https://example.gov/", lambda _url: True)
    assert sleeps == [0.15]


def test_https_verifies_certificates_against_the_operating_system_trust_store() -> None:
    import ssl

    import truststore

    context = NetworkFetcher().ssl_context
    assert isinstance(context, truststore.SSLContext)  # the keychain, so a managed laptop's roots are trusted
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
