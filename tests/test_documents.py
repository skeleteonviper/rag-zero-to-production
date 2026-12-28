"""Step 1: reading a folder with documents of every kind."""

import logging
from pathlib import Path

import docx
import pytest

from handbook_assistant.documents import Chunk, load_chunks
from handbook_assistant.errors import DocumentError
from pdf_file import PdfPage, save_pdf

REAL_HANDBOOK = Path(__file__).parents[1] / "data" / "handbook"
LIMIT = 1200


def test_each_section_becomes_a_piece(chunks: list[Chunk]) -> None:
    assert [chunk.source for chunk in chunks] == [
        "holidays.md > Holiday rules",  # the text before the first section is kept too
        "holidays.md > Summer closing",
        "holidays.md > Pets",
        "kitchen.md > Coffee machine",
    ]


def test_every_kind_of_file_is_read_also_in_folders(tmp_path: Path) -> None:
    (tmp_path / "rules").mkdir()
    (tmp_path / "a.md").write_text("## Pets\nDogs only.")
    (tmp_path / "rules" / "b.TXT").write_text("No smoking.")
    save_pdf(tmp_path / "c.pdf", PdfPage().write("Lock the door."))
    document = docx.Document()
    document.add_paragraph("Be on time.")
    document.save(str(tmp_path / "d.docx"))
    assert load_chunks(tmp_path, LIMIT) == [
        Chunk("a.md > Pets", "Pets\nDogs only."),
        Chunk("c.pdf, page 1", "Lock the door."),
        Chunk("d.docx", "Be on time."),
        Chunk("rules/b.TXT", "No smoking."),
    ]


def test_real_handbook_can_be_read(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        names = {chunk.source.split(" > ")[0] for chunk in load_chunks(REAL_HANDBOOK, LIMIT)}
    assert len(names) == len(list(REAL_HANDBOOK.iterdir()))
    assert caplog.text == ""


def test_other_files_are_skipped_with_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "a.txt").write_text("Text.")
    (tmp_path / "empty.txt").write_text("\n")
    (tmp_path / "prices.xlsx").write_bytes(b"x")
    (tmp_path / "~$open.docx").write_bytes(b"x")  # Word makes these while a file is open
    (tmp_path / ".hidden").write_bytes(b"x")
    with caplog.at_level(logging.WARNING):
        assert load_chunks(tmp_path, LIMIT) == [Chunk("a.txt", "Text.")]
    assert "prices.xlsx: skipped" in caplog.text
    assert "empty.txt: this document has no text" in caplog.text
    assert len(caplog.records) == 2


def test_missing_folder_is_explained(tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="does not exist"):
        load_chunks(tmp_path / "missing", LIMIT)


def test_empty_folder_is_explained(tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="No documents"):
        load_chunks(tmp_path, LIMIT)


@pytest.mark.parametrize("name", ["bad.md", "bad.txt", "bad.pdf", "bad.docx"])
def test_unreadable_document_stops_the_program(tmp_path: Path, name: str) -> None:
    (tmp_path / "good.md").write_text("Text.")
    (tmp_path / name).write_bytes(b"\xff\xfe\xfa")
    with pytest.raises(DocumentError, match=f"Could not read {name}. It is"):
        load_chunks(tmp_path, LIMIT)


def test_text_before_the_first_heading_is_kept(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("Hello\n## Pets\nDogs only.", encoding="utf-8-sig")
    assert [chunk.text for chunk in load_chunks(tmp_path, LIMIT)] == ["Hello", "Pets\nDogs only."]
