"""Controlled crawl of a client's official public website into the source ledger.

Rules (docs/design/epl-discovery.md, 4.1 and 7):

- Only pages on the confirmed official domains (and their subdomains) are followed. A contextual
  page is fetched only when listed by name; it is marked contextual and its links are not followed.
- GET only, robots.txt obeyed, at most `max_pages` fetches (1 to 200) and `max_depth` link hops
  (0 to 5). Sign-in and account pages are never fetched; they get a skipped_policy row.
- Breadth-first in seed order, links in page order, de-duplicated after normalizing the URL, so the
  same pages give the same source ids. A re-run over unchanged pages adds no rows.

The fetcher is injectable. NetworkFetcher reads the live site. ReplayFetcher serves a folder written
by `capture`: index.json maps each URL to {file, content_type, final_url, status} (and `error` for a
request that failed), next to the captured files. Tests and evals replay; only `capture` and a real
discovery run use the network.

Ported from AssessDefine2026 crawler.py (docs/provenance.md).
"""

from __future__ import annotations

import http.client
import importlib.metadata
import json
import re
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Protocol

import truststore

from .ingest import SUPPORTED_SUFFIXES, UnsupportedFormat, extract_text, has_text
from .ledger import LedgerRow, RunResult, SourceClass, SourceStatus, add_source

USER_AGENT = f"EPLDelivery/{importlib.metadata.version('epl-delivery')} (Tyler Technologies)"
TIMEOUT_SECONDS = 20.0
MAX_BYTES = 8 * 1024 * 1024
DELAY_SECONDS = 0.15
MAX_PAGES_LIMIT = 200
MAX_DEPTH_LIMIT = 5
PAGE_LOCATOR = "retrieved page"
DEFAULT_PORTS = {"http": 80, "https": 443}
CONTENT_SUFFIXES = {
    "text/html": ".html",
    "application/xhtml+xml": ".html",
    "text/plain": ".txt",
    "text/markdown": ".md",
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
}
SIGN_IN_WORDS = frozenset({
    "login", "logon", "signin", "signon", "auth", "oauth", "oauth2", "sso", "saml", "authenticate",
    "authentication", "authorize", "account", "accounts", "myaccount", "myaccounts",
})
SIGN_IN_PREFIXES = ("login", "logon", "signin", "myaccount")
SIGN_IN_PAIRS = frozenset({("sign", "in"), ("log", "in"), ("log", "on"), ("sign", "on")})
SIGN_IN_NOTE = "Looks like a sign-in or account page. Not fetched."
ROBOTS_NOTE = "Disallowed by robots.txt. Not fetched."
UNREADABLE_ROBOTS_NOTE = (
    "Not fetched: the site's robots.txt could not be read ({reason}), so the whole site is treated as "
    "disallowed. A site behind bot protection answers this way. Save the pages from a browser into the "
    "client inbox instead."
)


@dataclass(frozen=True)
class FetchResult:
    url: str
    final_url: str
    status: int
    content_type: str
    body: bytes


class FetchError(Exception):
    """A request that produced no response: network failure, timeout, or a body over the size cap."""


class NotCaptured(FetchError):
    """Replay only: the URL is not in the capture."""


class RedirectRefused(FetchError):
    """The server redirected to a URL the crawl may not visit. The target was not requested."""

    def __init__(self, target: str, status: int = 302) -> None:
        self.target = target
        self.status = status
        super().__init__(f"Redirect to {target} refused.")


class Fetcher(Protocol):
    def fetch(self, url: str, allow_redirect: Callable[[str], bool]) -> FetchResult: ...


# URLs --------------------------------------------------------------------------------------------


def normalize_url(url: str) -> str | None:
    """Lowercase scheme and host, drop the fragment, user info and default port. None if not http(s)."""
    try:
        parts = urllib.parse.urlsplit(url.strip())
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").rstrip(".")
        port = parts.port
    except ValueError:
        return None
    if scheme not in DEFAULT_PORTS or not host:
        return None
    netloc = f"[{host}]" if ":" in host else host
    if port is not None and port != DEFAULT_PORTS[scheme]:
        netloc += f":{port}"
    return urllib.parse.urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))


def _domain(value: str) -> str:
    value = value.strip().lower()
    if "//" in value:
        value = urllib.parse.urlsplit(value).hostname or ""
    value = value.split("/", 1)[0].split(":", 1)[0].rstrip(".")
    return value.removeprefix("www.")


def _site(url: str) -> str:
    return _domain(urllib.parse.urlsplit(url).hostname or "")


def _on_domains(url: str, domains: frozenset[str]) -> bool:
    host = _site(url)
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def _under_prefix(url: str, prefixes: tuple[str, ...]) -> bool:
    """True when url is at or below one of the code library paths (D32): https only, the same host, and the
    path equal to the prefix or below it at a slash, so /fl/example_county never matches /fl/example_county_2."""
    parts = urllib.parse.urlsplit(url)
    for prefix in prefixes:
        p = urllib.parse.urlsplit(prefix)
        base = p.path.rstrip("/")
        if (parts.scheme == p.scheme == "https" and (parts.hostname or "") == (p.hostname or "").lower()
                and base and (parts.path.rstrip("/") == base or parts.path.startswith(base + "/"))):
            return True
    return False


def on_official(url: str, official_domains: Iterable[str], official_prefixes: Iterable[str] = ()) -> bool:
    """True when url is on the official domains, or at or below one of the jurisdiction's code library paths."""
    normalized = normalize_url(url)
    if normalized is None:
        return False
    domains = frozenset(_domain(d) for d in official_domains)
    return _on_domains(normalized, domains) or _under_prefix(normalized, tuple(official_prefixes))


def on_official_domains(url: str, official_domains: Iterable[str]) -> bool:
    """True when url is http(s) and its host is one of the official domains or a subdomain of one."""
    normalized = normalize_url(url)
    return normalized is not None and _on_domains(normalized, frozenset(_domain(d) for d in official_domains))


def looks_like_sign_in(url: str) -> bool:
    """True when the path or query reads as a sign-in, auth or account page.

    Words are matched whole (with a few login prefixes and two-word forms like sign-in), so
    /water-authority and /finance/accounting are not mistaken for sign-in pages.
    """
    parts = urllib.parse.urlsplit(url)
    words = re.findall(r"[a-z0-9]+", urllib.parse.unquote(f"{parts.path} {parts.query}").lower())
    if any(word in SIGN_IN_WORDS or word.startswith(SIGN_IN_PREFIXES) for word in words):
        return True
    return any(pair in SIGN_IN_PAIRS for pair in zip(words, words[1:], strict=False))


def _suffix_for(content_type: str, url: str) -> str:
    if content_type in CONTENT_SUFFIXES:
        return CONTENT_SUFFIXES[content_type]
    path_suffix = Path(urllib.parse.urlsplit(url).path).suffix.lower()
    return path_suffix if path_suffix in SUPPORTED_SUFFIXES else ".bin"


def _media_type(content_type: str) -> str:
    return content_type.split(";", 1)[0].strip().lower() or "application/octet-stream"


# Fetchers ----------------------------------------------------------------------------------------


class _GuardedRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only when the crawl allows the target, so a refused target is never requested."""

    def __init__(self, allow: Callable[[str], bool]) -> None:
        super().__init__()
        self._allow = allow

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not self._allow(newurl):
            fp.close()
            raise RedirectRefused(newurl, code)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class NetworkFetcher:
    """GET over urllib with the EPLDelivery user agent, a timeout, a size cap and a pause between requests."""

    def __init__(
        self,
        *,
        timeout: float = TIMEOUT_SECONDS,
        max_bytes: int = MAX_BYTES,
        delay: float = DELAY_SECONDS,
        handlers: Sequence[urllib.request.BaseHandler] = (),
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.delay = delay
        self._handlers = list(handlers)
        self._sleep = sleep
        self._clock = clock
        self._last: float | None = None
        # Verify certificates against the operating system's trust store, not a bundle shipped with
        # Python: a python.org build has none until "Install Certificates" runs, and a managed laptop
        # trusts roots that only the keychain holds.
        self.ssl_context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

    def fetch(self, url: str, allow_redirect: Callable[[str], bool]) -> FetchResult:
        self._pace()
        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=self.ssl_context), _GuardedRedirects(allow_redirect), *self._handlers
        )
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
        try:
            with opener.open(request, timeout=self.timeout) as response:
                return self._result(url, response, response.getcode())
        except RedirectRefused:
            raise
        except urllib.error.HTTPError as err:
            with err:
                return self._result(url, err, err.code)
        except urllib.error.URLError as exc:
            raise FetchError(str(exc.reason)) from exc
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise FetchError(f"{type(exc).__name__}: {exc}") from exc

    def _result(self, url: str, response, status: int) -> FetchResult:
        body = response.read(self.max_bytes + 1)
        if len(body) > self.max_bytes:
            raise FetchError(f"Response is larger than the {self.max_bytes} byte cap.")
        headers = response.headers
        content_type = headers.get_content_type() if headers is not None else "application/octet-stream"
        return FetchResult(url=url, final_url=response.geturl() or url, status=int(status),
                           content_type=_media_type(content_type), body=body)

    def _pace(self) -> None:
        now = self._clock()
        if self._last is not None:
            wait = self.delay - (now - self._last)
            if wait > 0:
                self._sleep(wait)
                now = self._clock()
        self._last = now


class ReplayFetcher:
    """Serves a folder written by `capture`. A URL missing from index.json raises NotCaptured."""

    def __init__(self, folder: Path | str) -> None:
        self.folder = Path(folder).resolve()
        raw = json.loads((self.folder / "index.json").read_text(encoding="utf-8"))
        self.index: dict[str, dict] = {}
        for url, entry in raw.items():
            key = normalize_url(url)
            if key is None:
                raise ValueError(f"Replay index has a URL that is not http or https: {url}")
            self.index[key] = entry

    def fetch(self, url: str, allow_redirect: Callable[[str], bool]) -> FetchResult:
        entry = self.index.get(normalize_url(url) or url)
        if entry is None:
            raise NotCaptured(f"Not in the replay capture: {url}")
        if entry.get("error"):
            raise FetchError(str(entry["error"]))
        status = int(entry.get("status", 200))
        if status == 0:
            raise FetchError("The capture recorded a failed request.")
        body = b""
        if entry.get("file"):
            path = (self.folder / str(entry["file"])).resolve()
            if not path.is_relative_to(self.folder) or not path.is_file():
                raise ValueError(f"Replay file for {url} is missing or outside the replay folder")
            body = path.read_bytes()
        return FetchResult(url=url, final_url=entry.get("final_url") or url, status=status,
                           content_type=_media_type(entry.get("content_type") or ""), body=body)


class _RecordingFetcher:
    """Wraps a fetcher and writes what it returns into a replay folder."""

    def __init__(self, inner: Fetcher, folder: Path) -> None:
        self.inner = inner
        self.folder = folder
        self.index: dict[str, dict] = {}

    def fetch(self, url: str, allow_redirect: Callable[[str], bool]) -> FetchResult:
        try:
            result = self.inner.fetch(url, allow_redirect)
        except NotCaptured:
            raise
        except RedirectRefused as exc:
            self.index[url] = {"file": None, "content_type": "", "final_url": exc.target, "status": exc.status}
            raise
        except FetchError as exc:
            self.index[url] = {"file": None, "content_type": "", "final_url": url, "status": 0, "error": str(exc)}
            raise
        name = None
        # Only successful bodies are kept. An error page is never used (it becomes an unavailable row),
        # and a bot challenge page prints the requester's IP address, which must not reach a fixture.
        if result.body and 200 <= result.status < 300:
            name = f"{len(self.index) + 1:04d}{_suffix_for(result.content_type, result.final_url)}"
            (self.folder / name).write_bytes(result.body)
        self.index[url] = {"file": name, "content_type": result.content_type, "final_url": result.final_url,
                           "status": result.status}
        return result


# Crawl -------------------------------------------------------------------------------------------


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self._title: list[str] = []
        self._in_title = False

    @property
    def title(self) -> str:
        return " ".join("".join(self._title).split())

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "title":
            self._in_title = True
        if tag.lower() == "a":
            for key, value in attrs:
                if key.lower() == "href" and value and value.strip():
                    self.links.append(value.strip())

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title.append(data)


class _Crawl:
    def __init__(self, record_dir: Path, domains: frozenset[str], contextual: set[str], fetcher: Fetcher,
                 obey_robots: bool, prefixes: tuple[str, ...] = ()) -> None:
        self.record_dir = record_dir
        self.domains = domains
        self.prefixes = prefixes
        self.contextual = contextual
        self.fetcher = fetcher
        self.obey_robots = obey_robots
        self.fetched = 0
        self.rows: list[LedgerRow] = []
        self.added: list[str] = []
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._robots_unreadable: dict[str, str] = {}

    def record(self, **fields) -> None:
        row, new = add_source(self.record_dir, locator=PAGE_LOCATOR, **fields)
        self.rows.append(row)
        if new:
            self.added.append(row.source_id)

    def redirect_allowed(self, requested: str, target: str) -> bool:
        final = normalize_url(target)
        if final is None or looks_like_sign_in(final):
            return False
        return (_on_domains(final, self.domains) or _under_prefix(final, self.prefixes)
                or _site(final) == _site(requested))

    def robots_allows(self, url: str) -> bool:
        parts = urllib.parse.urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            self._robots[origin] = self._read_robots(origin)
        return self._robots[origin].can_fetch(USER_AGENT, url)

    def robots_note(self, url: str) -> str:
        parts = urllib.parse.urlsplit(url)
        reason = self._robots_unreadable.get(f"{parts.scheme}://{parts.netloc}")
        return UNREADABLE_ROBOTS_NOTE.format(reason=reason) if reason else ROBOTS_NOTE

    def _read_robots(self, origin: str) -> urllib.robotparser.RobotFileParser:
        # Same outcomes as urllib's RobotFileParser.read(), which the source used: 401 or 403 blocks the
        # site, any other 4xx allows it, and a robots.txt that cannot be read blocks it. A replay
        # capture without robots.txt allows everything.
        parser = urllib.robotparser.RobotFileParser(origin + "/robots.txt")
        try:
            result = self.fetcher.fetch(origin + "/robots.txt", lambda target: _same_site_http(target, origin))
        except NotCaptured:
            parser.allow_all = True
            return parser
        except FetchError as exc:
            parser.disallow_all = True
            self._robots_unreadable[origin] = str(exc)[:120]
            return parser
        if 200 <= result.status < 300:
            parser.parse(result.body.decode("utf-8", errors="replace").splitlines())
        elif 400 <= result.status < 500 and result.status not in (401, 403):
            parser.allow_all = True
        else:
            parser.disallow_all = True
            self._robots_unreadable[origin] = f"HTTP {result.status}"
        return parser

    def visit(self, url: str) -> tuple[str | None, list[str]]:
        """Process one queued URL. Returns the final URL fetched (if any) and the links found on it."""
        source_class = SourceClass.contextual if url in self.contextual else SourceClass.official
        base = {"title": url, "uri": url, "source_class": source_class}
        if looks_like_sign_in(url):
            self.record(status=SourceStatus.skipped_policy, notes=SIGN_IN_NOTE, **base)
            return None, []
        if self.obey_robots and not self.robots_allows(url):
            self.record(status=SourceStatus.skipped_robots, notes=self.robots_note(url), **base)
            return None, []

        self.fetched += 1
        try:
            result = self.fetcher.fetch(url, lambda target: self.redirect_allowed(url, target))
        except RedirectRefused as exc:
            self.record(status=SourceStatus.skipped_policy, notes=_redirect_note(exc.target), **base)
            return None, []
        except FetchError as exc:
            self.record(status=SourceStatus.unavailable, notes=(str(exc) or type(exc).__name__)[:300], **base)
            return None, []

        final = normalize_url(result.final_url) or url
        if final != url and not self.redirect_allowed(url, final):
            self.record(status=SourceStatus.skipped_policy, notes=_redirect_note(result.final_url), **base)
            return None, []
        notes = [f"Redirected from {url}."] if final != url else []
        page = {**base, "uri": final, "title": final}
        if not 200 <= result.status < 300:
            self.record(status=SourceStatus.unavailable, notes=" ".join([f"HTTP {result.status}.", *notes]), **page)
            return final, []

        suffix = _suffix_for(result.content_type, final)
        try:
            text = extract_text(result.body, suffix)
        except UnsupportedFormat:
            notes.insert(0, f"Unsupported content type {result.content_type}.")
            self.record(status=SourceStatus.unavailable, content=result.body, notes=" ".join(notes), **page)
            return final, []
        except Exception as exc:  # any reader failure: record it, never guess the content
            notes.insert(0, f"Could not read the page: {type(exc).__name__}: {exc}"[:300])
            self.record(status=SourceStatus.unavailable, content=result.body, notes=" ".join(notes), **page)
            return final, []

        links: list[str] = []
        if suffix == ".html":
            parser = _LinkParser()
            parser.feed(result.body.decode("utf-8", errors="replace"))
            parser.close()
            page["title"] = parser.title or final
            joined = (normalize_url(urllib.parse.urljoin(result.final_url, href)) for href in parser.links)
            links = [link for link in joined if link]
        if not has_text(text):
            notes.append("No text found on the page.")
        self.record(status=SourceStatus.ingested, content=result.body, suffix=suffix, text=text,
                    notes=" ".join(notes), **page)
        return final, links


def _same_site_http(target: str, origin: str) -> bool:
    return normalize_url(target) is not None and _site(target) == _site(origin)


def _redirect_note(target: str) -> str:
    return f"Redirects to {target}, which is a sign-in page or outside the allowed sources. Not stored."


def _required_url(url: str, what: str) -> str:
    normalized = normalize_url(url)
    if normalized is None:
        raise ValueError(f"The {what} must be an http or https URL: {url}")
    return normalized


def crawl(
    record_dir: Path | str,
    base_url: str,
    official_domains: Iterable[str],
    seed_urls: Iterable[str] = (),
    contextual_urls: Iterable[str] = (),
    max_pages: int = 40,
    max_depth: int = 2,
    obey_robots: bool = True,
    fetcher: Fetcher | None = None,
    official_prefixes: Iterable[str] = (),
) -> RunResult:
    """Crawl from the seeds (or the base URL) into `<record>/sources/`. Returns the rows in crawl order.

    Seeds must be http or https URLs on the official domains. Contextual URLs are fetched as listed,
    marked contextual, and their links are not followed. Off-domain links are dropped without a row.
    """
    page_cap = max(1, min(int(max_pages), MAX_PAGES_LIMIT))
    depth_cap = max(0, min(int(max_depth), MAX_DEPTH_LIMIT))
    domains = frozenset(d for d in (_domain(value) for value in official_domains) if d)
    if not domains:
        raise ValueError("At least one official domain is required.")
    prefixes = tuple(p for p in (normalize_url(v) for v in official_prefixes) if p)
    seeds = [_required_url(url, "seed URL") for url in (list(seed_urls) or [base_url])]
    for seed in seeds:
        if not (_on_domains(seed, domains) or _under_prefix(seed, prefixes)):
            raise ValueError(f"Seed URL is not on the official domains or code library paths: {seed}")
    contextual = [_required_url(url, "contextual URL") for url in contextual_urls]

    run = _Crawl(Path(record_dir), domains, set(contextual), fetcher or NetworkFetcher(), obey_robots, prefixes)
    queue: deque[tuple[str, int]] = deque()
    seen: set[str] = set()
    done: set[str] = set()

    def enqueue(url: str, depth: int) -> None:
        if url not in seen:
            seen.add(url)
            queue.append((url, depth))

    for url in [*seeds, *contextual]:
        enqueue(url, 0)
    while queue and run.fetched < page_cap:
        url, depth = queue.popleft()
        if url in done:
            continue  # already reached through a redirect
        final, links = run.visit(url)
        done.update({url, final} - {None})
        if final:
            seen.add(final)
        if depth < depth_cap and url not in run.contextual:
            for link in links:
                if _on_domains(link, domains) or _under_prefix(link, prefixes):
                    enqueue(link, depth + 1)
    return RunResult(rows=run.rows, added=run.added)


def capture(
    replay_dir: Path | str,
    base_url: str,
    official_domains: Iterable[str],
    seed_urls: Iterable[str] = (),
    contextual_urls: Iterable[str] = (),
    max_pages: int = 40,
    max_depth: int = 2,
    obey_robots: bool = True,
    fetcher: Fetcher | None = None,
) -> Path:
    """Crawl (with NetworkFetcher unless told otherwise) and write a replay folder. Returns index.json.

    The crawl runs into a scratch record that is thrown away; only the replay folder is kept. The
    folder must be new or empty, so a capture is never mixed with an older one.
    """
    folder = Path(replay_dir)
    if folder.exists() and any(folder.iterdir()):
        raise FileExistsError(f"Replay folder is not empty: {folder}")
    folder.mkdir(parents=True, exist_ok=True)
    recorder = _RecordingFetcher(fetcher or NetworkFetcher(), folder)
    with tempfile.TemporaryDirectory() as scratch:
        crawl(scratch, base_url, official_domains, seed_urls, contextual_urls, max_pages, max_depth,
              obey_robots, recorder)
    index = folder / "index.json"
    index.write_text(json.dumps(recorder.index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return index
