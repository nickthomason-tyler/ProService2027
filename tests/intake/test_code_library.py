"""D32 (Nick, 2026-12-02): a code publisher's library for the client, such as Municode, is a valid official
source. It is scoped to the client's own library path, never the publisher's whole domain, so the crawl
cannot wander into other jurisdictions' codes."""

from __future__ import annotations

from pathlib import Path

import pytest
from epl_delivery.intake import crawler, ledger
from epl_delivery.intake.crawler import ReplayFetcher
from epl_delivery.spec.models import SpecValidationError
from epl_delivery.spec.profile import parse_profile_item
from intake_helpers import BASE, ROBOTS, html, write_replay

LIBRARY = "https://library.example-codes.com/fl/example_county"


def _library_site(tmp_path: Path) -> Path:
    return write_replay(tmp_path / "site", {
        f"{BASE}/robots.txt": {"body": ROBOTS, "content_type": "text/plain"},
        f"{BASE}/": {"body": html("Example County", f"{LIBRARY}/codes/code_of_ordinances")},
        "https://library.example-codes.com/robots.txt": {"body": "User-agent: *\nAllow: /\n",
                                                         "content_type": "text/plain"},
        f"{LIBRARY}/codes/code_of_ordinances": {"body": html(
            "Code of Ordinances", f"{LIBRARY}/codes/code_of_ordinances?nodeId=CH6BUCO",
            "https://library.example-codes.com/fl/other_county/codes/code_of_ordinances",
            body="Chapter 6 Buildings and Building Regulations")},
        f"{LIBRARY}/codes/code_of_ordinances?nodeId=CH6BUCO": {"body": html("Chapter 6", body="Permit required.")},
        "https://library.example-codes.com/fl/other_county/codes/code_of_ordinances": {"body": html("Other County")},
    })


def _jurisdiction(**attributes: object) -> dict:
    return {
        "id": "jur-example-county", "kind": "jurisdiction", "owner": "tyler", "process": "Onboarding",
        "source": {"type": "document", "reference": "SRC-001", "captured": "2026-12-02"},
        "evidence": {"state": "Confirmed", "refs": ["SRC-001"]},
        "attributes": {"name": "Example County", "state": "FL", "jurisdiction_type": "county",
                       "base_url": f"{BASE}/", "official_domains": ["example.gov"], **attributes},
    }


def test_a_jurisdiction_may_list_its_code_library_paths() -> None:
    item = parse_profile_item(_jurisdiction(code_library_urls=[LIBRARY]))
    assert item.attributes.code_library_urls == [LIBRARY]
    assert parse_profile_item(_jurisdiction()).attributes.code_library_urls == []


@pytest.mark.parametrize("url", ["https://library.example-codes.com", "https://library.example-codes.com/",
                                 "http://library.example-codes.com/fl/example_county", "library.example-codes.com/fl"])
def test_a_code_library_is_an_https_path_never_a_whole_domain(url: str) -> None:
    with pytest.raises(SpecValidationError):
        parse_profile_item(_jurisdiction(code_library_urls=[url]))


def test_pages_under_the_library_path_are_official_and_followed(record: Path, tmp_path: Path) -> None:
    site = _library_site(tmp_path)
    result = crawler.crawl(record, f"{BASE}/", ["example.gov"], official_prefixes=[LIBRARY],
                           fetcher=ReplayFetcher(site), max_depth=3)
    by_uri = {r.uri: r for r in result.rows}
    chapter = by_uri[f"{LIBRARY}/codes/code_of_ordinances?nodeId=CH6BUCO"]
    assert chapter.source_class.value == "official" and chapter.status.value == "ingested"
    assert not any("other_county" in uri for uri in by_uri)


def test_without_the_library_path_the_publisher_is_never_reached(record: Path, tmp_path: Path) -> None:
    site = _library_site(tmp_path)
    result = crawler.crawl(record, f"{BASE}/", ["example.gov"], fetcher=ReplayFetcher(site), max_depth=3)
    assert not any("example-codes" in r.uri for r in result.rows)


def test_a_seed_under_the_library_path_is_accepted(record: Path, tmp_path: Path) -> None:
    site = _library_site(tmp_path)
    result = crawler.crawl(record, f"{BASE}/", ["example.gov"], official_prefixes=[LIBRARY],
                           seed_urls=[f"{LIBRARY}/codes/code_of_ordinances"], fetcher=ReplayFetcher(site))
    assert result.rows[0].source_class.value == "official"
    with pytest.raises(ValueError, match="official"):
        crawler.crawl(record, f"{BASE}/", ["example.gov"], official_prefixes=[LIBRARY],
                      seed_urls=["https://library.example-codes.com/fl/other_county"], fetcher=ReplayFetcher(site))


@pytest.mark.parametrize("url, inside", [
    (f"{LIBRARY}/codes/x", True),
    (f"{LIBRARY}?nodeId=1", True),
    (LIBRARY, True),
    ("https://library.example-codes.com/fl/example_county_extra/codes", False),
    ("https://library.example-codes.com/fl/other_county", False),
    ("http://library.example-codes.com/fl/example_county/codes", False),
])
def test_the_path_boundary_is_respected(url: str, inside: bool) -> None:
    assert crawler.on_official(url, ["example.gov"], [LIBRARY]) is inside


def test_ledger_rows_from_the_library_carry_its_url(record: Path, tmp_path: Path) -> None:
    site = _library_site(tmp_path)
    crawler.crawl(record, f"{BASE}/", ["example.gov"], official_prefixes=[LIBRARY], fetcher=ReplayFetcher(site),
                  max_depth=3)
    assert any(r.uri.startswith(LIBRARY) for r in ledger.load_rows(record))
