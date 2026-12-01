"""Phase 8: the crawl stays on official domains, obeys robots.txt and the caps, never signs in, and is repeatable."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from epl_delivery.intake import crawler, ledger
from epl_delivery.intake.crawler import ReplayFetcher
from intake_helpers import BASE, ROBOTS, SpyFetcher, html, site_pages, write_replay

EXPECTED = [
    ("SRC-001", f"{BASE}/", "ingested"),
    ("SRC-002", f"{BASE}/permits", "ingested"),
    ("SRC-003", f"{BASE}/fees", "ingested"),
    ("SRC-004", f"{BASE}/portal/login?next=/permits", "skipped_policy"),
    ("SRC-005", f"{BASE}/private/report", "skipped_robots"),
    ("SRC-006", f"{BASE}/missing", "unavailable"),
    ("SRC-007", f"{BASE}/permits/residential", "ingested"),
]


def _crawl(record: Path, folder: Path, **options):
    spy = SpyFetcher(ReplayFetcher(folder))
    result = crawler.crawl(record, BASE + "/", ["example.gov"], fetcher=spy, **options)
    return result, spy


def _summary(rows) -> list[tuple[str, str, str]]:
    return [(r.source_id, r.uri, r.status.value) for r in rows]


def test_crawl_is_breadth_first_in_page_order_with_one_row_per_url(record: Path, site: Path) -> None:
    result, _ = _crawl(record, site)
    assert _summary(ledger.load_rows(record)) == EXPECTED
    assert _summary(result.rows) == EXPECTED
    assert result.added == [sid for sid, _, _ in EXPECTED]


def test_off_domain_and_non_http_links_are_never_fetched(record: Path, site: Path) -> None:
    _, spy = _crawl(record, site)
    assert all(url.startswith(BASE + "/") for url in spy.requested)
    assert not any("other.org" in r.uri for r in ledger.load_rows(record))


def test_contextual_page_is_not_fetched_unless_listed(record: Path, site: Path) -> None:
    _, spy = _crawl(record, site)
    assert not any("state.example.org" in url for url in spy.requested)


def test_listed_contextual_page_is_fetched_marked_contextual_and_its_links_not_followed(
    record: Path, site: Path
) -> None:
    result, spy = _crawl(record, site, contextual_urls=["https://state.example.org/licensing"])
    row = next(r for r in result.rows if "state.example.org" in r.uri)
    assert row.source_id == "SRC-002"
    assert row.source_class == "contextual"
    assert row.authority == "secondary"
    assert row.status == "ingested"
    assert "https://state.example.org/other" not in spy.requested
    assert f"{BASE}/from-state" not in spy.requested


def test_sign_in_page_is_recorded_as_skipped_policy_and_not_fetched(record: Path, site: Path) -> None:
    _, spy = _crawl(record, site)
    row = ledger.get_row(record, "SRC-004")
    assert row.status == "skipped_policy"
    assert row.notes
    assert not any("login" in url for url in spy.requested)


@pytest.mark.parametrize(
    "path",
    ["/login", "/Account/Login.aspx", "/sign-in", "/portal/login?next=/permits", "/?returnUrl=%2Fmyaccount",
     "/auth/callback", "/oauth2/authorize", "/MyAccount/Dashboard", "/signin", "/logon"],
)
def test_sign_in_urls_are_recognized(path: str) -> None:
    assert crawler.looks_like_sign_in(BASE + path)


@pytest.mark.parametrize("path", ["/water-authority", "/finance/accounting", "/permits/signs", "/catalog-online", "/"])
def test_ordinary_pages_are_not_mistaken_for_sign_in(path: str) -> None:
    assert not crawler.looks_like_sign_in(BASE + path)


def test_robots_disallowed_page_is_recorded_and_not_fetched(record: Path, site: Path) -> None:
    _, spy = _crawl(record, site)
    assert ledger.get_row(record, "SRC-005").status == "skipped_robots"
    assert f"{BASE}/private/report" not in spy.requested
    assert f"{BASE}/robots.txt" in spy.requested


def test_robots_can_be_turned_off(record: Path, site: Path) -> None:
    _, spy = _crawl(record, site, obey_robots=False)
    assert f"{BASE}/private/report" in spy.pages
    assert f"{BASE}/robots.txt" not in spy.requested


def test_replay_without_robots_allows_everything(record: Path, tmp_path: Path) -> None:
    pages = site_pages()
    del pages[f"{BASE}/robots.txt"]
    _crawl(record, write_replay(tmp_path / "norobots", pages))
    statuses = {r.uri: r.status.value for r in ledger.load_rows(record)}
    assert statuses[f"{BASE}/private/report"] == "ingested"


def test_robots_that_cannot_be_read_blocks_the_site(record: Path, tmp_path: Path) -> None:
    pages = site_pages()
    pages[f"{BASE}/robots.txt"] = {"body": "oops", "content_type": "text/plain", "status": 503}
    result, spy = _crawl(record, write_replay(tmp_path / "robots503", pages))
    assert _summary(result.rows) == [("SRC-001", f"{BASE}/", "skipped_robots")]
    assert spy.pages == []


def test_a_refused_robots_txt_says_why_the_site_was_not_crawled(record: Path, tmp_path: Path) -> None:
    pages = site_pages()
    pages[f"{BASE}/robots.txt"] = {"body": "Attention Required", "status": 403}  # a bot challenge, for example
    _crawl(record, write_replay(tmp_path / "robots403", pages))
    note = ledger.get_row(record, "SRC-001").notes
    assert "HTTP 403" in note and "inbox" in note


def test_a_robots_rule_says_it_was_a_rule(record: Path, site: Path) -> None:
    _crawl(record, site)
    assert ledger.get_row(record, "SRC-005").notes == "Disallowed by robots.txt. Not fetched."


def test_robots_not_found_allows_everything(record: Path, tmp_path: Path) -> None:
    pages = site_pages()
    pages[f"{BASE}/robots.txt"] = {"body": "none", "content_type": "text/plain", "status": 404}
    _crawl(record, write_replay(tmp_path / "robots404", pages))
    statuses = {r.uri: r.status.value for r in ledger.load_rows(record)}
    assert statuses[f"{BASE}/private/report"] == "ingested"


def test_depth_cap_stops_link_following(record: Path, site: Path) -> None:
    _, spy = _crawl(record, site)
    assert f"{BASE}/permits/residential/deep" not in spy.requested
    _, spy1 = _crawl(record.parent / "d1", site, max_depth=1)
    assert f"{BASE}/permits/residential" not in spy1.requested
    _, spy0 = _crawl(record.parent / "d0", site, max_depth=0)
    assert spy0.pages == [f"{BASE}/"]


def test_page_cap_counts_fetched_pages(record: Path, site: Path) -> None:
    result, spy = _crawl(record, site, max_pages=2)
    assert spy.pages == [f"{BASE}/", f"{BASE}/permits"]
    assert _summary(result.rows) == EXPECTED[:2]


def _chain(folder: Path, length: int) -> Path:
    pages = {f"{BASE}/c{n}": {"body": html(f"C{n}", f"/c{n + 1}")} for n in range(length)}
    return write_replay(folder, pages)


def _crawl_from(record: Path, folder: Path, seed: str, **options) -> SpyFetcher:
    spy = SpyFetcher(ReplayFetcher(folder))
    crawler.crawl(record, BASE, ["example.gov"], seed_urls=[seed], fetcher=spy, **options)
    return spy


def test_depth_is_clamped_to_0_through_5(tmp_path: Path) -> None:
    chain = _chain(tmp_path / "chain", 8)
    deep = _crawl_from(tmp_path / "r1", chain, f"{BASE}/c0", max_depth=99)
    assert deep.pages == [f"{BASE}/c{n}" for n in range(6)]
    shallow = _crawl_from(tmp_path / "r2", chain, f"{BASE}/c0", max_depth=-3)
    assert shallow.pages == [f"{BASE}/c0"]


def test_pages_are_clamped_to_1_through_200(tmp_path: Path) -> None:
    links = [f"/p{n}" for n in range(205)]
    pages = {f"{BASE}/hub": {"body": html("Hub", *links)}}
    pages.update({f"{BASE}/p{n}": {"body": html(f"P{n}")} for n in range(205)})
    hub = write_replay(tmp_path / "hub", pages)
    assert len(_crawl_from(tmp_path / "r1", hub, f"{BASE}/hub", max_pages=1000).pages) == 200
    assert len(_crawl_from(tmp_path / "r2", hub, f"{BASE}/hub", max_pages=0).pages) == 1


def test_unavailable_page_gets_a_row_with_the_error(record: Path, site: Path) -> None:
    _crawl(record, site)
    row = ledger.get_row(record, "SRC-006")
    assert row.status == "unavailable"
    assert "404" in row.notes
    assert row.snapshot_path == ""


def test_page_missing_from_the_capture_and_failed_requests_are_unavailable(record: Path, tmp_path: Path) -> None:
    folder = write_replay(tmp_path / "errors", {
        f"{BASE}/": {"body": html("Home", "/gone", "/timeout")},
        f"{BASE}/timeout": {"status": 0, "error": "timed out"},
    })
    result, _ = _crawl(record, folder)
    notes = {r.uri: (r.status.value, r.notes) for r in result.rows}
    assert notes[f"{BASE}/gone"][0] == "unavailable"
    assert "capture" in notes[f"{BASE}/gone"][1]
    assert notes[f"{BASE}/timeout"] == ("unavailable", "timed out")


def test_two_records_from_the_same_replay_get_the_same_ids_and_order(tmp_path: Path, site: Path) -> None:
    first, _ = _crawl(tmp_path / "a", site)
    second, _ = _crawl(tmp_path / "b", site)

    def key(rows):
        return [(r.source_id, r.uri, r.status, r.checksum_sha256, r.snapshot_path, r.text_path, r.title) for r in rows]

    assert key(first.rows) == key(second.rows)


def test_rerun_against_the_same_replay_adds_nothing(record: Path, site: Path) -> None:
    _crawl(record, site)
    before = ledger.ledger_path(record).read_text()
    result, _ = _crawl(record, site)
    assert result.added == []
    assert ledger.ledger_path(record).read_text() == before
    assert _summary(result.rows) == EXPECTED


def test_changed_page_adds_a_new_row_and_keeps_the_old_one(record: Path, site: Path, tmp_path: Path) -> None:
    _crawl(record, site)
    before = json.loads(ledger.ledger_path(record).read_text())
    pages = site_pages()
    pages[f"{BASE}/fees"] = {"body": html("Fees", body="Building permit fee is 120 dollars.")}
    result, _ = _crawl(record, write_replay(tmp_path / "changed", pages))
    assert result.added == ["SRC-008"]
    newer = ledger.get_row(record, "SRC-008")
    assert newer.uri == f"{BASE}/fees"
    assert "SRC-003" in newer.notes
    assert json.loads(ledger.ledger_path(record).read_text())[:7] == before
    assert "120 dollars" in ledger.read_text(record, "SRC-008")
    assert "100 dollars" in ledger.read_text(record, "SRC-003")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("HTTPS://Example.GOV:443/Fees#top", "https://example.gov/Fees"),
        ("http://example.gov:80", "http://example.gov/"),
        ("https://example.gov:8443/a?b=1", "https://example.gov:8443/a?b=1"),
        ("mailto:clerk@example.gov", None),
        ("ftp://example.gov/file", None),
        ("javascript:void(0)", None),
    ],
)
def test_urls_are_normalized(raw: str, expected: str | None) -> None:
    assert crawler.normalize_url(raw) == expected


def test_seed_must_be_http_on_an_official_domain(record: Path, site: Path) -> None:
    with pytest.raises(ValueError):
        crawler.crawl(record, "https://other.org/", ["example.gov"], fetcher=ReplayFetcher(site))
    with pytest.raises(ValueError):
        crawler.crawl(record, BASE, ["example.gov"], seed_urls=["ftp://example.gov/x"], fetcher=ReplayFetcher(site))
    with pytest.raises(ValueError):
        crawler.crawl(record, BASE, [], fetcher=ReplayFetcher(site))


def test_subdomains_and_www_count_as_official(record: Path, tmp_path: Path) -> None:
    folder = write_replay(tmp_path / "sub", {
        f"{BASE}/": {"body": html("Home", "https://www.example.gov/a", "https://permits.example.gov/b")},
        "https://www.example.gov/a": {"body": html("A")},
        "https://permits.example.gov/b": {"body": html("B")},
    })
    _, spy = _crawl(record, folder)
    assert spy.pages == [f"{BASE}/", "https://www.example.gov/a", "https://permits.example.gov/b"]


def test_redirect_off_the_official_domains_is_skipped_policy(record: Path, tmp_path: Path) -> None:
    folder = write_replay(tmp_path / "redirect", {
        f"{BASE}/": {"body": html("Home", "/apply")},
        f"{BASE}/apply": {"body": html("Vendor"), "final_url": "https://vendor.example.com/apply"},
    })
    result, _ = _crawl(record, folder)
    row = result.rows[1]
    assert (row.uri, row.status) == (f"{BASE}/apply", "skipped_policy")
    assert "vendor.example.com" in row.notes
    assert row.snapshot_path == ""


def test_redirect_inside_the_official_domains_records_the_final_url(record: Path, tmp_path: Path) -> None:
    folder = write_replay(tmp_path / "redirect", {
        f"{BASE}/": {"body": html("Home", "/old-fees")},
        f"{BASE}/old-fees": {"body": html("Fees"), "final_url": f"{BASE}/fees"},
    })
    result, _ = _crawl(record, folder)
    row = result.rows[1]
    assert (row.uri, row.status) == (f"{BASE}/fees", "ingested")
    assert "old-fees" in row.notes


def test_snapshot_keeps_the_raw_page_and_text_drops_script_and_style(record: Path, site: Path) -> None:
    _crawl(record, site)
    row = ledger.get_row(record, "SRC-003")
    assert row.title == "Fees"
    assert row.snapshot_path == "sources/snapshots/SRC-003.html"
    assert (record / row.snapshot_path).read_bytes() == site_pages()[f"{BASE}/fees"]["body"].encode()
    text = ledger.read_text(record, "SRC-003")
    assert "Building permit fee is 100 dollars." in text
    assert "var hidden" not in text
    assert "color: red" not in text


def test_non_text_content_is_unavailable_with_the_reason(record: Path, tmp_path: Path) -> None:
    folder = write_replay(tmp_path / "image", {
        f"{BASE}/": {"body": html("Home", "/map.png")},
        f"{BASE}/map.png": {"body": b"\x89PNG fake", "content_type": "image/png"},
    })
    result, _ = _crawl(record, folder)
    row = result.rows[1]
    assert row.status == "unavailable"
    assert "image/png" in row.notes
    assert row.checksum_sha256


def test_capture_writes_a_replay_folder_that_reproduces_the_crawl(tmp_path: Path, site: Path) -> None:
    captured = tmp_path / "captured"
    index = crawler.capture(captured, BASE + "/", ["example.gov"], fetcher=ReplayFetcher(site))
    assert index == captured / "index.json"
    entries = json.loads(index.read_text())
    assert entries[f"{BASE}/robots.txt"]["status"] == 200
    assert (captured / entries[f"{BASE}/robots.txt"]["file"]).read_text() == ROBOTS
    assert entries[f"{BASE}/missing"]["status"] == 404
    assert entries[f"{BASE}/missing"]["file"] is None  # error pages are never kept: a bot challenge shows our IP

    original, _ = _crawl(tmp_path / "a", site)
    replayed, _ = _crawl(tmp_path / "b", captured)
    assert [(r.uri, r.status, r.checksum_sha256) for r in replayed.rows] == [
        (r.uri, r.status, r.checksum_sha256) for r in original.rows
    ]


def test_capture_refuses_a_folder_that_is_not_empty(tmp_path: Path, site: Path) -> None:
    with pytest.raises(FileExistsError):
        crawler.capture(site, BASE + "/", ["example.gov"], fetcher=ReplayFetcher(site))


def test_replay_refuses_a_file_outside_its_folder(tmp_path: Path) -> None:
    folder = tmp_path / "bad"
    folder.mkdir()
    (folder / "index.json").write_text(json.dumps({f"{BASE}/": {"file": "../secret.html", "status": 200}}))
    with pytest.raises(ValueError):
        ReplayFetcher(folder).fetch(f"{BASE}/", lambda _url: True)


def test_page_reached_by_redirect_is_not_fetched_again(record: Path, tmp_path: Path) -> None:
    folder = write_replay(tmp_path / "redirect", {
        f"{BASE}/": {"body": html("Home", "/old-fees", "/fees")},
        f"{BASE}/old-fees": {"body": html("Fees"), "final_url": f"{BASE}/fees"},
        f"{BASE}/fees": {"body": html("Fees")},
    })
    result, spy = _crawl(record, folder)
    assert spy.pages == [f"{BASE}/", f"{BASE}/old-fees"]
    assert [r.uri for r in result.rows] == [f"{BASE}/", f"{BASE}/fees"]


class _RedirectProbe:
    """Answers robots.txt by asking the crawl which redirect targets it would allow."""

    def __init__(self) -> None:
        self.answers: list[bool] = []

    def fetch(self, url: str, allow_redirect):
        if url.endswith("/robots.txt"):
            for target in ["https://example.gov/robots.txt", "ftp://example.gov/robots.txt",
                           "https://other.org/robots.txt"]:
                self.answers.append(allow_redirect(target))
        raise crawler.NotCaptured(url)


def test_robots_redirects_stay_on_the_same_site_and_on_http(record: Path) -> None:
    probe = _RedirectProbe()
    crawler.crawl(record, BASE + "/", ["example.gov"], fetcher=probe)
    assert probe.answers == [True, False, False]
