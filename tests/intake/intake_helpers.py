"""Helpers for the intake tests: synthetic replay folders, a fetch spy and a sample site.

Everything here is offline. A replay folder is what `capture` writes: index.json mapping a URL to
{file, content_type, final_url, status} plus the captured files. The sample site lives on
example.gov, a reserved-style name that never resolves to a real jurisdiction.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

BASE = "https://example.gov"
ROBOTS = "User-agent: *\nDisallow: /private/\n"


def html(title: str, *links: str, body: str = "") -> str:
    anchors = "".join(f'<a href="{href}">{href}</a>' for href in links)
    return (
        f"<html><head><title>{title}</title><script>var hidden = 1;</script>"
        f"<style>p {{ color: red; }}</style></head>"
        f"<body><p>{body or title}</p>{anchors}</body></html>"
    )


def write_replay(folder: Path, pages: dict[str, dict]) -> Path:
    """Write a replay folder. Each page: body (str, bytes or None), content_type, status, final_url, error."""
    folder.mkdir(parents=True, exist_ok=True)
    index: dict[str, dict] = {}
    for number, (url, page) in enumerate(pages.items(), start=1):
        entry: dict = {
            "file": None,
            "content_type": page.get("content_type", "text/html"),
            "final_url": page.get("final_url", url),
            "status": page.get("status", 200),
        }
        body = page.get("body")
        if body is not None:
            name = f"{number:04d}.dat"
            (folder / name).write_bytes(body.encode("utf-8") if isinstance(body, str) else body)
            entry["file"] = name
        if "error" in page:
            entry["error"] = page["error"]
        index[url] = entry
    (folder / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    return folder


def site_pages() -> dict[str, dict]:
    """The sample site. Crawled from / with the default caps it yields seven rows (see test_crawler)."""
    return {
        f"{BASE}/robots.txt": {"body": ROBOTS, "content_type": "text/plain"},
        f"{BASE}/": {
            "body": html(
                "Example County",
                "/permits",
                "/fees#top",
                "HTTPS://EXAMPLE.GOV:443/fees",
                "https://other.org/news",
                "/portal/login?next=/permits",
                "/private/report",
                "/missing",
                "mailto:clerk@example.gov",
                "javascript:void(0)",
            )
        },
        f"{BASE}/permits": {"body": html("Permits", "/permits/residential", "/")},
        f"{BASE}/permits/residential": {"body": html("Residential Permits", "/permits/residential/deep")},
        f"{BASE}/permits/residential/deep": {"body": html("Deep Page")},
        f"{BASE}/fees": {"body": html("Fees", body="Building permit fee is 100 dollars.")},
        f"{BASE}/private/report": {"body": html("Private Report")},
        f"{BASE}/portal/login?next=/permits": {"body": html("Sign In")},
        f"{BASE}/missing": {"body": "Not found", "content_type": "text/plain", "status": 404},
        "https://other.org/news": {"body": html("Other News")},
        "https://state.example.org/licensing": {
            "body": html("State Licensing", "https://state.example.org/other", f"{BASE}/from-state",
                         body="State license rules.")
        },
        f"{BASE}/from-state": {"body": html("Only Linked From The State Page")},
        "https://state.example.org/other": {"body": html("State Other")},
    }


class SpyFetcher:
    """Wraps a fetcher and records every URL requested, robots.txt included."""

    def __init__(self, inner) -> None:
        self.inner = inner
        self.requested: list[str] = []

    def fetch(self, url: str, allow_redirect: Callable[[str], bool]):
        self.requested.append(url)
        return self.inner.fetch(url, allow_redirect)

    @property
    def pages(self) -> list[str]:
        return [u for u in self.requested if not u.endswith("/robots.txt")]


def tiny_pdf(pages: list[str]) -> bytes:
    """A minimal PDF with one Helvetica text line per page (an empty string gives a blank page)."""
    count = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(count))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, text in enumerate(pages):
        content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode() if text else b""
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> "
            f"/Contents {5 + 2 * i} 0 R >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
