"""Write A&D documents into the Tyler Word template (D30; docs/design/spec-authoring.md section 8).

`TylerDocument` opens `templates/word/tyler-template.dotx` as a document, clears the template's sample
body (keeping the final section properties, which carry the headers, footer and page setup), fills the
header placeholders with the document's title and subtitle, puts the title and a page number in the
footer, and sets its own core properties. The body starts empty: the document opens with the caller's
first heading (Heading 1), with no Title or Subtitle paragraph.

Every paragraph, bullet and `Statement` table cell is a statement and is counted by flag:
- no flag: a confirmed fact, written plainly;
- "verify": an inferred or unconfirmed fact, prefixed with a bold "Verify:";
- "tbd": a value the sources do not give, prefixed with a bold "TBD:" (or a bare "TBD");
- "conflict": sources disagree, prefixed with a bold "Conflict:". The text names both sides.
The markers are text, not color, so they survive printing. The API adds no other text of its own.
"""

from __future__ import annotations

import io
import os
import tempfile
import zipfile
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import docx
from docx.document import Document as WordDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Emu, Inches, Length, Pt
from docx.table import _Cell
from docx.text.paragraph import Paragraph
from lxml import etree

TEMPLATE_PATH = Path(__file__).resolve().parents[3] / "templates" / "word" / "tyler-template.dotx"
DEFAULT_AUTHOR = "Tyler Technologies"

Flag = Literal["verify", "tbd", "conflict"]
MARKERS: dict[str, str] = {"verify": "Verify", "tbd": "TBD", "conflict": "Conflict"}

BODY_STYLE = "Body Copy"
BULLET_STYLE = "List Paragraph"
HEADER_PLACEHOLDERS = ("Body Title", "Body Subtitle")

_TEMPLATE_TYPE = b"application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml"
_DOCUMENT_TYPE = b"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
_CUSTOM_PROPS_NS = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
# Custom properties that identify the template's last editor's tools rather than the document.
_DROPPED_CUSTOM_PROPERTIES = frozenset({"GrammarlyDocumentId"})

_BORDER_COLOR = "BFBFBF"
_HEADER_FILL = "D9E2F3"
_CELL_SPACING = Pt(3)
_FOOTER_SIZE = Pt(10)
_FOOTER_LIFT = Pt(16)
_TWIP = Emu(635)

# Schema order of the children that follow each element this module adds (ECMA-376 part 1, 17.4).
_AFTER_TBL_BORDERS = ("w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook", "w:tblCaption", "w:tblDescription",
                      "w:tblPrChange")
_AFTER_TC_SHD = ("w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark", "w:headers",
                 "w:cellIns", "w:cellDel", "w:cellMerge", "w:tcPrChange")
_AFTER_CANT_SPLIT = ("w:trHeight", "w:tblHeader", "w:tblCellSpacing", "w:jc", "w:hidden", "w:ins", "w:del",
                     "w:trPrChange")
_AFTER_TBL_HEADER = ("w:tblCellSpacing", "w:jc", "w:hidden", "w:ins", "w:del", "w:trPrChange")


@dataclass(frozen=True)
class Statement:
    """One statement: text that traces to a profile or spec item, and its flag (None when confirmed)."""

    text: str
    flag: Flag | None = None

    def __post_init__(self) -> None:
        if self.flag is not None and self.flag not in MARKERS:
            raise ValueError(f"unknown flag {self.flag!r}; use one of {sorted(MARKERS)} or None")
        if not isinstance(self.text, str):
            raise TypeError("statement text must be a string")
        if not self.text.strip() and self.flag != "tbd":
            raise ValueError("a statement needs text; only a 'tbd' statement may be bare")


@dataclass(frozen=True)
class StatementCounts:
    """Statements written so far, by flag, for the report's populated, TBD, verify and conflict counts."""

    plain: int = 0
    verify: int = 0
    tbd: int = 0
    conflict: int = 0

    @property
    def total(self) -> int:
        return self.plain + self.verify + self.tbd + self.conflict


class TylerDocument:
    """A document in the Tyler Word template. Build it top to bottom, then `save` it as `.docx`."""

    def __init__(self, title: str, subtitle: str, author: str = DEFAULT_AUTHOR, *, subject: str | None = None):
        for name, value in (("title", title), ("subtitle", subtitle), ("author", author)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")
        self._doc = docx.Document(_document_package(TEMPLATE_PATH))
        self._counts: Counter[str] = Counter()
        self._bullet_num_id = _bullet_num_id(self._doc)
        _clear_body(self._doc)
        _fill_header_placeholders(self._doc, {"Body Title": title, "Body Subtitle": subtitle})
        _set_core_properties(self._doc, title=title, subject=subtitle if subject is None else subject, author=author)
        _fill_footer(self._doc, title)

    def heading(self, text: str, level: int = 1) -> None:
        if not isinstance(level, int) or not 1 <= level <= 7:
            raise ValueError("heading level must be 1 to 7 (the template's Heading 1 to Heading 7)")
        if not text.strip():
            raise ValueError("a heading needs text")
        self._doc.add_paragraph(text, style=f"Heading {level}")

    def paragraph(self, text: str, flag: Flag | None = None) -> None:
        self._write(self._doc.add_paragraph(style=BODY_STYLE), Statement(text, flag))

    def note(self, text: str) -> None:
        """Italic body text that explains the document (a legend, a how-to-read line). It states no fact about
        the client, so it is not counted as a statement."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("a note needs text")
        self._doc.add_paragraph(style=BODY_STYLE).add_run(text).italic = True

    def bullets(self, items: Iterable[str | Statement]) -> None:
        statements = [_statement(item) for item in items]
        last: Paragraph | None = None
        for statement in statements:
            last = self._doc.add_paragraph(style=BULLET_STYLE)
            num_pr = last._p.get_or_add_pPr().get_or_add_numPr()
            num_pr.get_or_add_ilvl().val = 0
            num_pr.get_or_add_numId().val = self._bullet_num_id
            self._write(last, statement)
        if last is not None:
            last.paragraph_format.space_after = Pt(12)  # the list ends with Body Copy's spacing

    def table(
        self,
        headers: Sequence[str],
        rows: Sequence[Sequence[str | Statement]],
        widths: Sequence[float] | None = None,
    ) -> None:
        """A bordered table. Header cells and plain `str` cells are labels; `Statement` cells are counted.

        `widths` are column widths in inches; by default the columns share the text block equally.
        """
        if not headers or not all(isinstance(h, str) for h in headers):
            raise ValueError("a table needs at least one header, each a string")
        columns = len(headers)
        # Check every row before writing anything, so a bad cell leaves no half table and no counts behind.
        for number, row in enumerate(rows, start=1):
            if isinstance(row, str) or len(row) != columns:
                raise ValueError(f"row {number} must be a sequence of {columns} cells")
            if not all(isinstance(value, str | Statement) for value in row):
                raise TypeError(f"row {number}: a table cell is a string label or a Statement")
        column_widths = self._column_widths(columns, widths)

        table = self._doc.add_table(rows=1 + len(rows), cols=columns)
        table.autofit = False
        _set_table_borders(table._tbl.tblPr)
        for column, width in zip(table.columns, column_widths, strict=True):
            column.width = width

        header_row = table.rows[0]
        tr_pr = header_row._tr.get_or_add_trPr()
        tr_pr.insert_element_before(OxmlElement("w:cantSplit"), *_AFTER_CANT_SPLIT)
        tr_pr.insert_element_before(OxmlElement("w:tblHeader"), *_AFTER_TBL_HEADER)
        for cell, width, text in zip(header_row.cells, column_widths, headers, strict=True):
            paragraph = _prepare_cell(cell, width)
            paragraph.add_run(text).bold = True
            _shade(cell, _HEADER_FILL)

        for row, values in zip(table.rows[1:], rows, strict=True):
            for cell, width, value in zip(row.cells, column_widths, values, strict=True):
                paragraph = _prepare_cell(cell, width)
                if isinstance(value, Statement):
                    self._write(paragraph, value)
                else:
                    paragraph.add_run(value)
        # An empty paragraph after each table keeps two tables from merging and spaces what follows.
        self._doc.add_paragraph(style=BODY_STYLE).paragraph_format.space_after = Pt(0)

    def page_break(self) -> None:
        self._doc.add_page_break()

    def statement_counts(self) -> StatementCounts:
        return StatementCounts(
            plain=self._counts["plain"],
            verify=self._counts["verify"],
            tbd=self._counts["tbd"],
            conflict=self._counts["conflict"],
        )

    def save(self, path: str | os.PathLike[str]) -> Path:
        """Write the document to `path` (a `.docx`), replacing any earlier file there in one step."""
        target = Path(path)
        if target.suffix.lower() != ".docx":
            raise ValueError("save a generated document as .docx")
        target.parent.mkdir(parents=True, exist_ok=True)
        self._doc.core_properties.modified = _now()
        handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{target.stem}.", suffix=".tmp")
        try:
            with os.fdopen(handle, "wb") as stream:
                self._doc.save(stream)
            os.replace(temporary, target)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        return target

    def _write(self, paragraph: Paragraph, statement: Statement) -> None:
        if statement.flag is None:
            paragraph.add_run(statement.text)
        else:
            marker = MARKERS[statement.flag]
            if statement.text.strip():
                paragraph.add_run(f"{marker}:").bold = True
                paragraph.add_run(f" {statement.text}")
            else:
                paragraph.add_run(marker).bold = True
        self._counts[statement.flag or "plain"] += 1

    def _column_widths(self, columns: int, widths: Sequence[float] | None) -> list[Length]:
        section = self._doc.sections[-1]
        text_width = section.page_width - section.left_margin - section.right_margin
        if widths is None:
            return [Emu(text_width // columns)] * columns
        if len(widths) != columns:
            raise ValueError(f"{len(widths)} widths given for {columns} columns")
        if any(w <= 0 for w in widths):
            raise ValueError("column widths must be positive")
        result = [Inches(w) for w in widths]
        if sum(result) > text_width + _TWIP:
            block = Emu(text_width).inches
            raise ValueError(f"the columns total {sum(widths):.2f} in; the text block is {block:.2f} in")
        return result


def _statement(item: str | Statement) -> Statement:
    if isinstance(item, Statement):
        return item
    if isinstance(item, str):
        return Statement(item)
    raise TypeError("a bullet is a string or a Statement")


def _document_package(template: Path) -> io.BytesIO:
    """The template as an in-memory .docx: the main part's content type swapped, tool metadata dropped."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(template) as source, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == "[Content_Types].xml":
                data = data.replace(_TEMPLATE_TYPE, _DOCUMENT_TYPE)
            elif item.filename == "docProps/custom.xml":
                data = _drop_custom_properties(data)
            target.writestr(item, data)
    buffer.seek(0)
    return buffer


def _drop_custom_properties(blob: bytes) -> bytes:
    root = etree.fromstring(blob)
    for prop in root.findall(f"{{{_CUSTOM_PROPS_NS}}}property"):
        if prop.get("name") in _DROPPED_CUSTOM_PROPERTIES:
            root.remove(prop)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _clear_body(document: WordDocument) -> None:
    body = document.element.body
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)


def _fill_header_placeholders(document: WordDocument, values: dict[str, str]) -> None:
    """Replace each placeholder's text run in the header and footer parts; the template has each once."""
    found: Counter[str] = Counter()
    for rel in document.part.rels.values():
        if rel.reltype not in (RT.HEADER, RT.FOOTER):
            continue
        for text in rel.target_part.element.iter(qn("w:t")):
            key = (text.text or "").strip()
            if key in values:
                text.text = values[key]
                found[key] += 1
    if any(found[key] != 1 for key in values):
        raise RuntimeError(f"the template's header placeholders changed: found {dict(found)}, expected each once")


def _fill_footer(document: WordDocument, title: str) -> None:
    """Centre "<title>  |  Page <n>" in the footer's text paragraph.

    The template's artwork carries "tylertech.com" at the bottom left and the logo mark at the bottom right,
    so the line is centred between them. The page number is a PAGE field Word fills in on every page.
    """
    footer = document.sections[0].footer
    texts = [p for p in footer.paragraphs if p.style is not None and p.style.style_id == "Footer"]
    if len(texts) != 1:
        raise RuntimeError(f"the template's footer changed: expected one footer paragraph, found {len(texts)}")
    paragraph = texts[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_after = _FOOTER_LIFT  # lifts the line clear of the artwork's bottom bar
    paragraph.add_run(f"{title}  |  Page ").font.size = _FOOTER_SIZE
    for kind in ("begin", None, "separate", "1", "end"):
        run = paragraph.add_run()
        run.font.size = _FOOTER_SIZE
        if kind == "1":
            run.text = "1"  # the cached value; Word recalculates it per page
        elif kind is None:
            instruction = OxmlElement("w:instrText")
            instruction.set(qn("xml:space"), "preserve")
            instruction.text = " PAGE "
            run._r.append(instruction)
        else:
            mark = OxmlElement("w:fldChar")
            mark.set(qn("w:fldCharType"), kind)
            run._r.append(mark)


def _set_core_properties(document: WordDocument, *, title: str, subject: str, author: str) -> None:
    # Start from empty properties so nothing of the template's (its author, keywords, dates) carries over.
    element = document.core_properties._element
    for child in list(element):
        element.remove(child)
    props = document.core_properties
    now = _now()
    props.title = title
    props.subject = subject
    props.author = author
    props.last_modified_by = author
    props.revision = 1
    props.created = now
    props.modified = now


def _bullet_num_id(document: WordDocument) -> int:
    """The template's bullet list: a level-0 bullet indented like List Paragraph, multilevel if there is one."""
    numbering = document.part.numbering_part.element
    candidates: list[tuple[bool, int]] = []
    for num in numbering.num_lst:
        # abstractNum has no python-docx element class, so every query runs from the numbering root.
        abstract = f"./w:abstractNum[@w:abstractNumId='{num.abstractNumId.val}']"
        level = f"{abstract}/w:lvl[@w:ilvl='0']"
        if numbering.xpath(f"{level}/w:numFmt/@w:val") != ["bullet"]:
            continue
        if numbering.xpath(f"{level}/w:pPr/w:ind/@w:left") != ["720"]:
            continue
        multilevel = numbering.xpath(f"{abstract}/w:multiLevelType/@w:val") == ["hybridMultilevel"]
        candidates.append((not multilevel, num.numId))
    if not candidates:
        raise RuntimeError("the template has no bullet list numbering")
    return min(candidates)[1]


def _prepare_cell(cell: _Cell, width: Length) -> Paragraph:
    cell.width = width
    paragraph = cell.paragraphs[0]
    paragraph.style = BODY_STYLE
    paragraph.paragraph_format.space_before = _CELL_SPACING
    paragraph.paragraph_format.space_after = _CELL_SPACING
    return paragraph


def _set_table_borders(tbl_pr: etree._Element) -> None:
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        line = OxmlElement(f"w:{edge}")
        line.set(qn("w:val"), "single")
        line.set(qn("w:sz"), "4")
        line.set(qn("w:space"), "0")
        line.set(qn("w:color"), _BORDER_COLOR)
        borders.append(line)
    tbl_pr.insert_element_before(borders, *_AFTER_TBL_BORDERS)


def _shade(cell: _Cell, fill: str) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().insert_element_before(shading, *_AFTER_TC_SHD)


def _now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)
