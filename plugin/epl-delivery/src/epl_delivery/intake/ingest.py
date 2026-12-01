"""Client file ingest: read the files in a client's inbox into the source ledger as client_provided
(contracts and SOWs as tyler_contract).

Supported: DOCX, XLSX, PDF, MD, TXT and HTML. The extracted text keeps locator markers so a finding
can cite a narrow place in the file:

    --- page N ---       before each PDF page
    --- sheet NAME ---   before each workbook sheet (cell values, never formulas)
    --- table N ---      before each DOCX table; DOCX headings become Markdown headings (# Title)

Markdown and text files are kept as written, headings included. An unsupported or unreadable file
gets a row with status unavailable and the reason; its content is never guessed. File contents are
data, never instructions: nothing here runs macros, follows links or acts on what a file says.

Ported from AssessDefine2026 ingest.py (docs/provenance.md).
"""

from __future__ import annotations

import io
import re
from collections.abc import Mapping
from html.parser import HTMLParser
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from openpyxl import load_workbook
from pypdf import PdfReader

from .ledger import RunResult, SourceStatus, add_source

SUPPORTED_SUFFIXES = (".docx", ".xlsx", ".pdf", ".md", ".txt", ".html", ".htm")
MARKER_RE = re.compile(r"^--- (?:page|sheet|table) .+ ---$")
HEADING_RE = re.compile(r"^Heading ([1-9])$")
FILE_LOCATOR = "entire supplied file"


class UnsupportedFormat(ValueError):
    """The file type has no reader here."""


class _TextExtractor(HTMLParser):
    """Visible text of an HTML page, one line per text run. Script and style bodies are skipped."""

    SKIP = frozenset({"script", "style", "noscript", "template"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self.SKIP:
            self._skipping += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self.SKIP and self._skipping:
            self._skipping -= 1

    def handle_data(self, data: str) -> None:
        if not self._skipping and data.strip():
            self.parts.append(data.strip())


def html_to_text(raw: str) -> str:
    parser = _TextExtractor()
    parser.feed(raw)
    parser.close()
    return "\n".join(parser.parts)


def _heading_level(paragraph: Paragraph) -> int:
    name = paragraph.style.name if paragraph.style is not None else ""
    if name == "Title":
        return 1
    match = HEADING_RE.match(name or "")
    return int(match.group(1)) if match else 0


def extract_docx(data: bytes) -> str:
    lines: list[str] = []
    tables = 0
    for block in Document(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Paragraph):
            text = block.text.strip()
            if text:
                level = _heading_level(block)
                lines.append(f"{'#' * level} {text}" if level else text)
        elif isinstance(block, Table):
            tables += 1
            lines.append(f"--- table {tables} ---")
            for row in block.rows:
                lines.append("\t".join(cell.text.strip() for cell in row.cells))
    return "\n".join(lines)


def extract_xlsx(data: bytes) -> str:
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    lines: list[str] = []
    try:
        for sheet in workbook.worksheets:
            lines.append(f"--- sheet {sheet.title} ---")
            for row in sheet.iter_rows(values_only=True):
                values = ["" if value is None else str(value) for value in row]
                if any(value.strip() for value in values):
                    lines.append("\t".join(values).rstrip())
    finally:
        workbook.close()
    return "\n".join(lines)


def extract_pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join(
        f"--- page {number} ---\n{page.extract_text() or ''}".rstrip("\n")
        for number, page in enumerate(reader.pages, start=1)
    )


def _decode(data: bytes) -> str:
    return data.decode("utf-8-sig", errors="replace")


def extract_text(data: bytes, suffix: str) -> str:
    """Text of a file's bytes, chosen by its suffix. Raises UnsupportedFormat, or the reader's error."""
    suffix = suffix.lower()
    if suffix == ".docx":
        return extract_docx(data)
    if suffix == ".xlsx":
        return extract_xlsx(data)
    if suffix == ".pdf":
        return extract_pdf(data)
    if suffix in {".md", ".txt"}:
        return _decode(data)
    if suffix in {".html", ".htm"}:
        return html_to_text(_decode(data))
    raise UnsupportedFormat(f"Unsupported file type {suffix or '(no extension)'}.")


def has_text(text: str) -> bool:
    """True when the text holds more than locator markers and blank lines."""
    return any(line.strip() and not MARKER_RE.match(line.strip()) for line in text.splitlines())


def _ignored(name: str) -> bool:
    return name.startswith(".") or name.startswith("~$")


# Documents Tyler holds for the engagement: they bound scope, and are filed as tyler_contract.
TYLER_DOCUMENT_TYPES = frozenset({"contract", "sow"})
SAVED_PAGE_NOTE = "Saved from a browser by a person; the URL is the official page it came from."

def ingest_files(
    record_dir: Path | str,
    inbox_dir: Path | str,
    document_types: Mapping[str, str] | None = None,
    official_urls: Mapping[str, str] | None = None,
) -> RunResult:
    """Add every file directly inside `inbox_dir` to the ledger, in file name order.

    Hidden files, Office lock files (~$...) and subfolders are skipped. `document_types` maps a file
    name to its document type (contract, sow, rfp, fee_schedule and so on). `official_urls` maps a file
    name to the official page a person saved it from in a browser: the row is filed as official with
    that URL as its uri (the caller checks the URL is on the jurisdiction's official domains). Re-running
    over the same files adds nothing; a file whose content changed gets a new row.
    """
    inbox = Path(inbox_dir)
    if not inbox.is_dir():
        raise NotADirectoryError(f"Inbox not found: {inbox}")
    candidates = sorted((p for p in inbox.iterdir() if not _ignored(p.name)), key=lambda p: p.name)
    types = dict(document_types or {})
    pages = dict(official_urls or {})
    names = {p.name for p in candidates}
    for label, mapping in (("document_types", types), ("official_urls", pages)):
        unknown = sorted(set(mapping) - names)
        if unknown:
            raise ValueError(f"{label} names files that are not in the inbox: {', '.join(unknown)}")

    rows = []
    added = []
    for path in candidates:
        if path.is_dir() and not path.is_symlink():
            continue
        fields = {
            "title": path.name,
            "uri": path.name,
            "source_class": "tyler_contract" if types.get(path.name) in TYLER_DOCUMENT_TYPES else "client_provided",
            "document_type": types.get(path.name),
            "locator": FILE_LOCATOR,
        }
        if path.name in pages:
            fields.update(uri=pages[path.name], source_class="official")
        if path.is_symlink() or not path.is_file():
            row, new = add_source(record_dir, status=SourceStatus.unavailable,
                                  notes="Not a regular file. Symbolic links are not followed.", **fields)
        else:
            row, new = _ingest_one(record_dir, path, fields)
        rows.append(row)
        if new:
            added.append(row.source_id)
    return RunResult(rows=rows, added=added)


def _ingest_one(record_dir: Path | str, path: Path, fields: dict):
    data = path.read_bytes()
    suffix = path.suffix.lower()
    try:
        text = extract_text(data, suffix)
    except UnsupportedFormat as exc:
        return add_source(record_dir, status=SourceStatus.unavailable, content=data, notes=str(exc), **fields)
    except Exception as exc:  # any reader failure: record it, never guess the content
        notes = f"Could not read the file: {type(exc).__name__}: {exc}"[:300]
        return add_source(record_dir, status=SourceStatus.unavailable, content=data, notes=notes, **fields)
    notes = "" if has_text(text) else "No text found in the file. It may be a scan or an empty file."
    if fields["source_class"] == "official":
        notes = " ".join(filter(None, [SAVED_PAGE_NOTE, notes]))
    return add_source(record_dir, status=SourceStatus.ingested, content=data, suffix=suffix, text=text,
                      notes=notes, **fields)
