"""Phase 9: the A&D documents are written into the Tyler Word template (D30, spec-authoring section 8).

A generated document clears the template's sample body, keeps its styles, headers and images, fills the
header placeholders, sets its own author, and marks verify, TBD and conflict statements in visible text.
The template facts the tests compare against are read from the template itself, so no name from its
metadata is written here.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import docx
import pytest
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from epl_delivery.documents.word import TEMPLATE_PATH, Statement, StatementCounts, TylerDocument
from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W_NS}
IMAGE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
TITLE = "Discovery Report"
SUBTITLE = "Sample County, Permitting"


def _xml(path: Path, member: str) -> etree._Element:
    with zipfile.ZipFile(path) as package:
        return etree.fromstring(package.read(member))


def _members(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as package:
        return {name: package.read(name) for name in package.namelist()}


def _paragraph_texts(element: etree._Element) -> list[str]:
    return ["".join(p.itertext()) for p in element.iter(qn("w:p"))]


def _template_author() -> str:
    core = _xml(TEMPLATE_PATH, "docProps/core.xml")
    creator = core.find("{http://purl.org/dc/elements/1.1/}creator")
    assert creator is not None and creator.text, "the template names an author; the test relies on it"
    return creator.text


def _sample(tmp_path: Path, **kwargs) -> Path:
    doc = TylerDocument(TITLE, SUBTITLE, **kwargs)
    doc.heading("Scope", 1)
    doc.paragraph("The client licenses Permitting.")
    return doc.save(tmp_path / "sample.docx")


def test_body_is_cleared_and_written_in_the_template_styles(tmp_path: Path) -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    doc.heading("Scope", 1)
    doc.heading("Permit types", 2)
    doc.paragraph("The client licenses Permitting.")
    out = doc.save(tmp_path / "styles.docx")

    reopened = docx.Document(str(out))
    used = [(p.style.name, p.text) for p in reopened.paragraphs]
    # The document opens with Heading 1: no Title or Subtitle paragraph (Nick, 2026-12-02).
    assert used == [
        ("Heading 1", "Scope"),
        ("Heading 2", "Permit types"),
        ("Body Copy", "The client licenses Permitting."),
    ]

    template_body = _xml(TEMPLATE_PATH, "word/document.xml").find("w:body", NS)
    sample_texts = {t.strip() for t in _paragraph_texts(template_body) if t.strip()}
    assert "Mini-Style Guide" in sample_texts, "the template's sample text has changed; update this test"
    generated_body = _xml(out, "word/document.xml").find("w:body", NS)
    generated_texts = {t.strip() for t in _paragraph_texts(generated_body)}
    assert not sample_texts & generated_texts
    assert "Tyler Connect" not in "".join(generated_body.itertext())


def test_keeps_the_template_styles_headers_footer_and_images(tmp_path: Path) -> None:
    out = _sample(tmp_path)
    template, generated = _members(TEMPLATE_PATH), _members(out)

    def style_ids(blob: bytes) -> set[str]:
        return {s.get(qn("w:styleId")) for s in etree.fromstring(blob).iter(qn("w:style"))}

    assert style_ids(generated["word/styles.xml"]) == style_ids(template["word/styles.xml"])
    assert {"Title", "Subtitle", "BodyCopy", "Heading1", "ListParagraph"} <= style_ids(generated["word/styles.xml"])

    def section_refs(path: Path) -> list[tuple[str, str]]:
        sect = _xml(path, "word/document.xml").find("w:body/w:sectPr", NS)
        refs = (qn("w:headerReference"), qn("w:footerReference"))
        return [(ref.tag, ref.get(qn("w:type"))) for ref in sect if ref.tag in refs]

    assert section_refs(out) == section_refs(TEMPLATE_PATH)

    media = {n: hashlib.sha256(blob).hexdigest() for n, blob in template.items() if n.startswith("word/media/")}
    assert media, "the template holds images"
    assert {name: hashlib.sha256(generated[name]).hexdigest() for name in media} == media

    reopened = docx.Document(str(out))
    default_header = reopened.sections[0].header
    images = [rel for rel in default_header.part.rels.values() if rel.reltype == IMAGE_REL]
    assert images, "the default header keeps its background image relationship"
    for rel in images:
        assert "word/" + rel.target_ref in generated


def test_header_placeholders_hold_the_title_and_subtitle(tmp_path: Path) -> None:
    out = _sample(tmp_path)
    generated = _members(out)
    header_parts = [n for n in generated if re.fullmatch(r"word/(header|footer)\d+\.xml", n)]
    assert header_parts
    for name in header_parts:
        text = generated[name].decode()
        assert "Body Title" not in text and "Body Subtitle" not in text, name

    reopened = docx.Document(str(out))
    placeholder_header = reopened.sections[0].even_page_header
    texts = [p.text for p in placeholder_header.paragraphs]
    assert TITLE in texts and SUBTITLE in texts
    # The watermark picture shares the title's paragraph; filling the title must not drop it.
    assert list(placeholder_header._element.iter("{urn:schemas-microsoft-com:vml}imagedata"))


def test_footer_holds_the_title_and_a_page_number_field(tmp_path: Path) -> None:
    out = _sample(tmp_path)
    footer = docx.Document(str(out)).sections[0].footer
    assert footer.is_linked_to_previous is False
    text_paragraphs = [p for p in footer.paragraphs if p.text.strip()]
    assert len(text_paragraphs) == 1
    paragraph = text_paragraphs[0]
    assert paragraph.style.style_id == "Footer"
    assert paragraph.text == f"{TITLE}  |  Page 1"
    assert paragraph.alignment == WD_ALIGN_PARAGRAPH.CENTER  # the template art fills both footer corners
    instructions = [t.text.strip() for t in paragraph._p.iter(qn("w:instrText"))]
    assert instructions == ["PAGE"]
    kinds = [f.get(qn("w:fldCharType")) for f in paragraph._p.iter(qn("w:fldChar"))]
    assert kinds == ["begin", "separate", "end"]
    # The template's own empty footer paragraphs are kept.
    assert len(footer.paragraphs) == 2
    # The subtitle stays in the header placeholder; it is not in the footer.
    assert SUBTITLE not in "".join(p.text for p in footer.paragraphs)


def test_core_properties_name_the_given_author_and_clear_the_template_author(tmp_path: Path) -> None:
    template_author = _template_author()

    default = docx.Document(str(_sample(tmp_path))).core_properties
    assert default.author == "Tyler Technologies"
    assert default.last_modified_by == "Tyler Technologies"
    assert default.title == TITLE
    assert default.subject == SUBTITLE

    out = TylerDocument(TITLE, SUBTITLE, author="Permitting Consultant", subject="Assess and Define").save(
        tmp_path / "named.docx"
    )
    named = docx.Document(str(out)).core_properties
    assert (named.author, named.last_modified_by, named.subject) == (
        "Permitting Consultant",
        "Permitting Consultant",
        "Assess and Define",
    )
    assert named.revision == 1

    for name, blob in _members(out).items():
        if name.startswith("docProps/"):
            assert template_author not in blob.decode(), name
    assert "Grammarly" not in _members(out)["docProps/custom.xml"].decode()


def test_flags_render_a_bold_marker_and_plain_statements_none(tmp_path: Path) -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    doc.paragraph("Permits expire after 180 days.")
    doc.paragraph("Permits expire after 180 days.", flag="verify")
    doc.paragraph("The reinspection fee amount.", flag="tbd")
    doc.paragraph("180 days (ordinance) versus 365 days (website).", flag="conflict")
    out = doc.save(tmp_path / "flags.docx")

    body = docx.Document(str(out)).paragraphs
    assert [p.text for p in body] == [
        "Permits expire after 180 days.",
        "Verify: Permits expire after 180 days.",
        "TBD: The reinspection fee amount.",
        "Conflict: 180 days (ordinance) versus 365 days (website).",
    ]
    assert not any(run.bold for run in body[0].runs)
    for paragraph, marker in zip(body[1:], ("Verify:", "TBD:", "Conflict:"), strict=True):
        assert paragraph.runs[0].text == marker
        assert paragraph.runs[0].bold is True
        assert paragraph.style.name == "Body Copy"
    assert "\u2014" not in _members(out)["word/document.xml"].decode()  # no em dash


def test_bad_flags_and_empty_statements_are_refused() -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    with pytest.raises(ValueError):
        doc.paragraph("x", flag="maybe")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        doc.paragraph("")
    with pytest.raises(ValueError):
        doc.paragraph("  ", flag="verify")
    with pytest.raises(ValueError):
        doc.heading("Scope", 8)
    with pytest.raises(ValueError):
        TylerDocument("", SUBTITLE)
    doc.paragraph("", flag="tbd")  # a bare TBD is allowed: the value is what is missing
    assert doc.statement_counts().tbd == 1


def test_statement_counts_cover_paragraphs_bullets_and_flagged_cells(tmp_path: Path) -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    doc.heading("Scope", 1)
    doc.paragraph("Plain one.")
    doc.paragraph("Inferred.", flag="verify")
    doc.bullets(["Plain two.", Statement("Unknown owner.", "tbd"), Statement("Inferred again.", "verify")])
    doc.table(
        ["Field", "Value"],
        [
            ["Expiration", Statement("180 days")],
            ["Fee", Statement("", "tbd")],
            ["Valuation", Statement("Table A versus table B", "conflict")],
        ],
    )
    counts = doc.statement_counts()
    assert counts == StatementCounts(plain=3, verify=2, tbd=2, conflict=1)
    assert counts.total == 8
    doc.save(tmp_path / "counts.docx")


def test_bullets_use_the_template_bullet_numbering(tmp_path: Path) -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    doc.bullets(["Building permits", Statement("Sign permits", "verify")])
    out = doc.save(tmp_path / "bullets.docx")

    items = docx.Document(str(out)).paragraphs
    assert [p.text for p in items] == ["Building permits", "Verify: Sign permits"]
    numbering = _xml(out, "word/numbering.xml")
    for item in items:
        assert item.style.name == "List Paragraph"
        num_id = item._p.pPr.numPr.numId.val
        num = numbering.find(f"w:num[@w:numId='{num_id}']", NS)
        abstract_id = num.find("w:abstractNumId", NS).get(qn("w:val"))
        level = numbering.find(f"w:abstractNum[@w:abstractNumId='{abstract_id}']/w:lvl[@w:ilvl='0']", NS)
        assert level.find("w:numFmt", NS).get(qn("w:val")) == "bullet"


def test_table_round_trips_with_a_bold_repeated_header_row(tmp_path: Path) -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    headers = ["Permit type", "Work class", "Expiration"]
    rows = [
        ["Building", "New construction", Statement("180 days")],
        ["Building", "Alteration", Statement("Not stated", "tbd")],
    ]
    doc.table(headers, rows, widths=[2.0, 2.5, 2.0])
    out = doc.save(tmp_path / "table.docx")

    table = docx.Document(str(out)).tables[0]
    assert [[c.text for c in row.cells] for row in table.rows] == [
        headers,
        ["Building", "New construction", "180 days"],
        ["Building", "Alteration", "TBD: Not stated"],
    ]
    header = table.rows[0]
    assert header._tr.trPr.find(qn("w:tblHeader")) is not None
    for cell in header.cells:
        runs = cell.paragraphs[0].runs
        assert runs and all(run.bold for run in runs)
        assert cell._tc.tcPr.find(qn("w:shd")) is not None
    for row in table.rows:
        for cell in row.cells:
            assert cell.paragraphs[0].style.name == "Body Copy"
    borders = table._tbl.tblPr.find(qn("w:tblBorders"))
    assert borders is not None
    assert {child.tag for child in borders} >= {qn(f"w:{edge}") for edge in ("top", "bottom", "insideH", "insideV")}
    assert [round(col.width.inches, 2) for col in table.columns] == [2.0, 2.5, 2.0]


def test_table_shape_is_checked() -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    with pytest.raises(ValueError):
        doc.table(["A", "B"], [["only one"]])
    with pytest.raises(ValueError):
        doc.table(["A", "B"], [["a", "b"]], widths=[1.0])
    with pytest.raises(ValueError):
        doc.table(["A", "B"], [["a", "b"]], widths=[4.0, 4.0])  # wider than the page's text block
    with pytest.raises(ValueError):
        doc.table([], [])
    with pytest.raises(TypeError):
        doc.table(["A", "B"], [[Statement("counted?"), 3]])  # type: ignore[list-item]
    assert doc.statement_counts().total == 0


def test_page_break(tmp_path: Path) -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    doc.paragraph("Before.")
    doc.page_break()
    doc.paragraph("After.")
    body = _xml(doc.save(tmp_path / "break.docx"), "word/document.xml").find("w:body", NS)
    breaks = body.findall(".//w:br[@w:type='page']", NS)
    assert len(breaks) == 1


def test_saving_twice_to_the_same_path_works(tmp_path: Path) -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    doc.paragraph("First.")
    path = tmp_path / "out" / "twice.docx"
    assert doc.save(path) == path
    doc.paragraph("Second.")
    assert doc.save(path) == path
    assert [p.name for p in path.parent.iterdir()] == ["twice.docx"]  # no temporary file left behind
    reopened = docx.Document(str(path))
    assert [p.text for p in reopened.paragraphs][-2:] == ["First.", "Second."]
    content_types = _members(path)["[Content_Types].xml"].decode()
    assert "wordprocessingml.document.main+xml" in content_types
    assert "wordprocessingml.template.main+xml" not in content_types
    with pytest.raises(ValueError):
        doc.save(tmp_path / "wrong.dotx")


def test_the_template_file_is_never_modified(tmp_path: Path) -> None:
    before = hashlib.sha256(TEMPLATE_PATH.read_bytes()).hexdigest()
    _sample(tmp_path)
    assert hashlib.sha256(TEMPLATE_PATH.read_bytes()).hexdigest() == before


@pytest.mark.skipif(shutil.which("qlmanage") is None, reason="needs macOS Quick Look")
def test_quick_look_renders_a_generated_document(tmp_path: Path) -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    doc.heading("Scope", 1)
    doc.paragraph("The client licenses Permitting.")
    doc.paragraph("Permits expire after 180 days.", flag="verify")
    doc.table(["Field", "Value"], [["Fee", Statement("", "tbd")]])
    out = doc.save(tmp_path / "render.docx")
    render_dir = tmp_path / "render"
    render_dir.mkdir()
    subprocess.run(
        ["qlmanage", "-t", "-s", "1000", "-o", str(render_dir), str(out)],
        check=True,
        capture_output=True,
        timeout=120,
    )
    assert list(render_dir.glob("*.png"))


def test_a_note_is_body_text_that_is_not_a_statement(tmp_path: Path) -> None:
    doc = TylerDocument(TITLE, SUBTITLE)
    doc.note("Markers: Verify, TBD and Conflict flag statements the sources do not settle.")
    doc.paragraph("The client licenses Permitting.")
    assert doc.statement_counts() == StatementCounts(plain=1)  # the note is not counted
    out = doc.save(tmp_path / "note.docx")
    paragraphs = docx.Document(str(out)).paragraphs
    assert [p.style.name for p in paragraphs] == ["Body Copy", "Body Copy"]
    assert paragraphs[0].runs[0].italic is True
    with pytest.raises(ValueError):
        doc.note("  ")
