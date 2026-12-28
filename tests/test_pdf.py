"""Step 1: reading PDF files."""

import logging
from pathlib import Path

import pytest

from handbook_assistant.documents.pdf import read_pdf
from handbook_assistant.documents.sections import Block
from handbook_assistant.errors import DocumentError
from pdf_file import PdfPage, save_pdf


def test_title_headings_and_paragraphs_are_found(tmp_path: Path) -> None:
    page = (
        PdfPage()
        .write("Office guide", size=24)
        .write("Welcome.", space=10)
        .write("Food", size=16, space=20)
        .write("Lunch is at noon", "in the kitchen.", space=10)
        .write("Dinner is not served.", space=12)
        .write("Drinks", size=16, space=20)
        .write("Coffee is free.", space=10)
    )
    sections = read_pdf(save_pdf(tmp_path / "a.pdf", page))
    assert [
        (section.heading, [block.text for block in section.blocks]) for section in sections
    ] == [
        ("", []),
        ("Office guide", ["Welcome."]),
        ("Food", ["Lunch is at noon in the kitchen.", "Dinner is not served."]),
        ("Drinks", ["Coffee is free."]),
    ]


def test_smaller_headings_belong_to_larger_ones(tmp_path: Path) -> None:
    page = PdfPage()
    for chapter in ("Food", "Travel"):
        page.write(chapter, size=20, space=20).write("Rules", size=15, space=10)
        page.write(f"These are the rules about {chapter}.", space=10)
    sections = read_pdf(save_pdf(tmp_path / "a.pdf", page))
    assert [s.heading for s in sections if s.blocks] == ["Food > Rules", "Travel > Rules"]


def test_page_numbers_are_left_out_and_sentences_continue(tmp_path: Path) -> None:
    pages = [
        PdfPage().write("The first page ends in").footer("Page 1 of 3"),
        PdfPage().write("the middle of a sentence.").footer("Page 2 of 3"),
        PdfPage().write("The last page.").footer("Page 3 of 3"),
    ]
    sections = read_pdf(save_pdf(tmp_path / "a.pdf", *pages))
    assert sections[0].blocks == [
        Block("The first page ends in the middle of a sentence.", (1, 2)),
        Block("The last page.", (3, 3)),
    ]


def test_every_table_row_makes_sense_alone_also_on_the_next_page(tmp_path: Path) -> None:
    first = PdfPage().write("Hotel limits:").table(("City", "Limit"), ("Oslo", "190"))
    second = PdfPage().table(("Rome", "160"), ("Bern", "200")).write("Ask us.", space=20)
    sections = read_pdf(save_pdf(tmp_path / "a.pdf", first, second))
    assert [block.text for block in sections[0].blocks] == [
        "Hotel limits:",
        "City: Oslo; Limit: 190",
        "City: Rome; Limit: 160",
        "City: Bern; Limit: 200",
        "Ask us.",
    ]


def test_a_scan_is_refused(tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="probably a scan"):
        read_pdf(save_pdf(tmp_path / "scan.pdf", PdfPage(), PdfPage()))


def test_one_page_without_text_gives_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        read_pdf(save_pdf(tmp_path / "mixed.pdf", PdfPage().write("Text."), PdfPage()))
    assert "mixed.pdf: found no text on page 2" in caplog.text


def test_password_is_explained(tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="password"):
        read_pdf(save_pdf(tmp_path / "a.pdf", PdfPage().write("Secret"), password=True))


def test_letters_without_a_meaning_are_refused(tmp_path: Path) -> None:
    page = PdfPage().write(r"\(cid:12\)\(cid:7\)\(cid:31\)")
    with pytest.raises(DocumentError, match="letters cannot be read"):
        read_pdf(save_pdf(tmp_path / "a.pdf", page))


@pytest.mark.parametrize("content", [b"", b"This is not a PDF.", b"%PDF-1.4 but nothing else"])
def test_damaged_files_are_explained(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "a.pdf"
    path.write_bytes(content)
    with pytest.raises(DocumentError, match="damaged"):
        read_pdf(path)
