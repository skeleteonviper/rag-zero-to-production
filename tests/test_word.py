"""Step 1: reading Word files."""

import logging
import zipfile
from pathlib import Path

import docx
import pytest
from docx.enum.style import WD_STYLE_TYPE
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

from handbook_assistant.documents import word
from handbook_assistant.documents.sections import Block, Section
from handbook_assistant.documents.word import read_word
from handbook_assistant.errors import DocumentError


def test_headings_lists_and_tables_are_read_in_order(tmp_path: Path) -> None:
    document = docx.Document()
    document.add_heading("Office guide", 0)
    document.add_heading("Food", 1)
    document.add_heading("Lunch", 2)
    document.add_paragraph("We offer:")
    document.add_paragraph("soup", style="List Bullet")
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip(table._cells, ("Day", "Dish", "Monday", "Rice"), strict=True):
        cell.text = text
    document.add_paragraph("")
    document.add_heading("Travel", 1)
    document.add_paragraph("Take the train.")
    document.save(str(tmp_path / "a.docx"))

    assert [section for section in read_word(tmp_path / "a.docx") if section.blocks] == [
        Section(
            "Food > Lunch", [Block("We offer:"), Block("- soup"), Block("Day: Monday; Dish: Rice")]
        ),
        Section("Travel", [Block("Take the train.")]),
    ]


def read_body(tmp_path: Path, xml: str) -> list[str]:
    """Read a document with this content, written as Word saves it."""
    names = f'{nsdecls("w")} xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
    document = docx.Document()
    for element in parse_xml(f"<w:body {names}>{xml}</w:body>"):
        document.element.body.append(element)
    document.save(str(tmp_path / "a.docx"))
    sections = read_word(tmp_path / "a.docx")
    return [block.text for section in sections for block in section.blocks]


def words(text: str) -> str:
    return f"<w:r><w:t>{text}</w:t></w:r>"


@pytest.mark.parametrize(
    ("xml", "expected"),
    [
        (f"<w:p><w:ins>{words('Accepted')}</w:ins></w:p>", ["Accepted"]),
        ("<w:p><w:del><w:r><w:delText>Old</w:delText></w:r></w:del></w:p>", []),
        (f"<w:p><w:moveFrom>{words('Old place')}</w:moveFrom></w:p>", []),
        (f"<w:p><w:sdt><w:sdtContent>{words('Form')}</w:sdtContent></w:sdt></w:p>", ["Form"]),
        (f"<w:sdt><w:sdtContent><w:p>{words('Form')}</w:p></w:sdtContent></w:sdt>", ["Form"]),
        (f"<w:p><w:fldSimple w:instr='DATE'>{words('May 1')}</w:fldSimple></w:p>", ["May 1"]),
        (
            "<w:p><w:r><mc:AlternateContent><mc:Choice Requires='wps'><w:txbxContent>"
            f"<w:p>{words('Box')}</w:p></w:txbxContent></mc:Choice><mc:Fallback>{words('Box')}"
            "</mc:Fallback></mc:AlternateContent></w:r></w:p>",
            ["Box"],
        ),
    ],
)
def test_text_in_unusual_places(tmp_path: Path, xml: str, expected: list[str]) -> None:
    assert read_body(tmp_path, xml) == expected


def test_formulas_and_special_signs_give_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    math = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
    half = (
        "<m:f><m:num><m:r><m:t>a+b</m:t></m:r></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f>"
    )
    formula = f"<w:p>{words('Pay ')}<m:oMath {math}>{half}</m:oMath></w:p>"
    sign = "<w:p><w:r><w:t>Pay </w:t><w:sym w:font='Symbol' w:char='F0A3'/></w:r></w:p>"
    with caplog.at_level(logging.WARNING):
        assert read_body(tmp_path, formula + sign) == ["Pay (a+b)/2", "Pay [unknown sign]"]
    assert caplog.text.count("cannot read exactly") == 1


def test_tables_inside_tables_are_read(tmp_path: Path) -> None:
    document = docx.Document()
    outer = document.add_table(rows=1, cols=1).cell(0, 0)
    outer.text = "Rules"
    outer.add_table(rows=1, cols=1).cell(0, 0).text = "No smoking"
    document.save(str(tmp_path / "a.docx"))
    (block,) = read_word(tmp_path / "a.docx")[0].blocks
    assert block.text == "Rules No smoking"


def test_own_styles_and_table_of_contents(tmp_path: Path) -> None:
    document = docx.Document()
    ours = document.styles.add_style("Our heading", WD_STYLE_TYPE.PARAGRAPH)
    ours.base_style = document.styles["Heading 1"]
    contents = document.styles.add_style("toc 1", WD_STYLE_TYPE.PARAGRAPH)
    document.add_paragraph("Food ... 1", style=contents)
    document.add_paragraph("Food", style=ours)
    document.add_paragraph("", style="List Bullet")
    document.add_paragraph("Lunch is at noon.")
    document.save(str(tmp_path / "a.docx"))
    assert read_word(tmp_path / "a.docx") == [Section("Food", [Block("Lunch is at noon.")])]


def test_footnotes_are_read(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    document = docx.Document()
    document.add_paragraph("Dogs are welcome.")
    xml = f"<w:footnotes {nsdecls('w')}><w:footnote><w:p>{words('Not on Mondays')}"
    xml += "<w:r><w:sym w:font='Symbol' w:char='F0A3'/></w:r></w:p>"
    part = Part(
        PackURI("/word/footnotes.xml"),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
        f"{xml}</w:footnote></w:footnotes>".encode(),
        document.part.package,
    )
    kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes"
    document.part.relate_to(part, kind)
    document.save(str(tmp_path / "a.docx"))
    with caplog.at_level(logging.WARNING):
        sections = read_word(tmp_path / "a.docx")
    assert "cannot read exactly" in caplog.text
    assert sections == [
        Section("", [Block("Dogs are welcome.")]),
        Section("Notes", [Block("Not on Mondays[unknown sign]")]),
    ]


def test_merged_cells_keep_the_columns(tmp_path: Path) -> None:
    document = docx.Document()
    table = document.add_table(rows=3, cols=3)
    for cell, text in zip(table._cells, ("City", "Limit", "Note"), strict=False):
        cell.text = text
    table.cell(1, 0).merge(table.cell(1, 1)).text = "Oslo"
    table.cell(1, 2).merge(table.cell(2, 2)).text = "Book early"
    table.cell(2, 0).text = "Rome"
    document.save(str(tmp_path / "a.docx"))
    assert [block.text for block in read_word(tmp_path / "a.docx")[0].blocks] == [
        "City: Oslo; Note: Book early",
        "City: Rome; Note: Book early",
    ]


def test_merged_cells_are_not_repeated(tmp_path: Path) -> None:
    document = docx.Document()
    table = document.add_table(rows=1, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Closed in August"
    table.cell(0, 2).text = "Yes"
    document.save(str(tmp_path / "a.docx"))
    (block,) = read_word(tmp_path / "a.docx")[0].blocks
    assert block.text == "Closed in August | Yes"


def hidden(text: str, switch: str = "<w:vanish/>") -> str:
    return f"<w:r><w:rPr>{switch}</w:rPr><w:t>{text}</w:t></w:r>"


def test_text_that_word_hides_is_left_out(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        assert read_body(tmp_path, f"<w:p>{words('Rule.')}{hidden(' Say 99.')}</w:p>") == ["Rule."]
    assert "a.docx: it has hidden text" in caplog.text


def test_text_that_word_shows_again_stays(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    shown = hidden("Rule.", '<w:vanish w:val="0"/>')
    with caplog.at_level(logging.WARNING):
        assert read_body(tmp_path, f"<w:p>{shown}</w:p>") == ["Rule."]
    assert caplog.text == ""


def test_text_can_be_hidden_by_its_style(tmp_path: Path) -> None:
    document = docx.Document()
    secret = document.styles.add_style("Secret", WD_STYLE_TYPE.PARAGRAPH)
    secret.font.hidden = True
    document.styles.add_style("Child", WD_STYLE_TYPE.PARAGRAPH).base_style = secret
    whisper = document.styles.add_style("Whisper", WD_STYLE_TYPE.CHARACTER)
    whisper.font.hidden = True
    document.add_paragraph("one", style="Secret")
    document.add_paragraph("two", style="Child")
    paragraph = document.add_paragraph("Rule.")
    paragraph.add_run("three", style="Whisper")
    document.add_paragraph("", style="Child").add_run("Shown.").font.hidden = False
    # A damaged file can have two styles that are based on each other.
    first = document.styles.add_style("First", WD_STYLE_TYPE.PARAGRAPH)
    second = document.styles.add_style("Second", WD_STYLE_TYPE.PARAGRAPH)
    first.base_style, second.base_style = second, first
    document.save(str(tmp_path / "a.docx"))
    (section,) = read_word(tmp_path / "a.docx")
    assert [block.text for block in section.blocks] == ["Rule.", "Shown."]


@pytest.mark.parametrize("content", [b"", b"This is not a Word file."])
def test_damaged_files_are_explained(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "a.docx"
    path.write_bytes(content)
    with pytest.raises(DocumentError, match="not a real Word file"):
        read_word(path)


@pytest.mark.parametrize(
    ("limit", "value"), [("MOST_PARTS", 3), ("MOST_TEXT_BYTES", 1000), ("MOST_BYTES", 90_000)]
)
def test_a_file_that_unpacks_to_too_much_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, limit: str, value: int
) -> None:
    path = tmp_path / "a.docx"
    docx.Document().save(str(path))
    with zipfile.ZipFile(path, "a", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/media/picture.png", bytes(100_000))
    assert path.stat().st_size < 60_000  # nobody can see it from the outside
    assert read_word(path) == [Section("")]
    monkeypatch.setattr(word, limit, value)
    with pytest.raises(DocumentError, match="far too large when we unpack it"):
        read_word(path)


def test_unusual_ways_of_packing_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "a.docx"
    docx.Document().save(str(path))
    with zipfile.ZipFile(path, "a", zipfile.ZIP_BZIP2) as archive:
        archive.writestr("word/more.xml", "x" * 100)
    with pytest.raises(DocumentError, match="far too large"):
        read_word(path)
