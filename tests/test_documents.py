"""Step 1: reading a folder with documents of every kind."""

import logging
import os
from pathlib import Path

import docx
import pytest

from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DocumentError
from pdf_file import PdfPage, save_pdf
from support import read_folder

REAL_HANDBOOK = Path(__file__).parents[1] / "data" / "handbook"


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
    assert read_folder(tmp_path) == [
        Chunk("a.md > Pets", "Pets\nDogs only."),
        Chunk("c.pdf, page 1", "Lock the door."),
        Chunk("d.docx", "Be on time."),
        Chunk("rules/b.TXT", "No smoking."),
    ]


def test_real_handbook_can_be_read(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        names = {chunk.source.split(" > ")[0] for chunk in read_folder(REAL_HANDBOOK)}
    documents = [path for path in REAL_HANDBOOK.rglob("*.*") if path.name != "access.toml"]
    assert len(names) == len(documents)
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
        assert read_folder(tmp_path) == [Chunk("a.txt", "Text.")]
    assert "prices.xlsx: skipped" in caplog.text
    assert "empty.txt: this document has no text" in caplog.text
    assert len(caplog.records) == 2


def test_missing_folder_is_explained(tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="does not exist"):
        read_folder(tmp_path / "missing")


def test_a_folder_that_cannot_be_opened_is_not_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "hr").mkdir()
    (tmp_path / "hr" / "pay.txt").write_text("Payday is the 25th.")
    (tmp_path / "a.txt").write_text("Text.")
    really_scan = os.scandir

    def refuse(path: Path) -> object:
        if Path(path).name == "hr":
            raise PermissionError(13, "Access is denied", str(path))
        return really_scan(path)

    monkeypatch.setattr(os, "scandir", refuse)
    with pytest.raises(DocumentError, match=r"cannot be opened: .*hr"):
        read_folder(tmp_path)


def test_a_drive_that_disappears_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def disappear(*_: object, **__: object) -> object:
        raise OSError(64, "The network name is no longer available")

    monkeypatch.setattr(Path, "walk", disappear)
    with pytest.raises(DocumentError, match="cannot be opened") as caught:
        read_folder(tmp_path)
    assert str(tmp_path) in str(caught.value)


def test_a_link_to_a_folder_is_skipped_with_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a.txt").write_text("Text.")
    (tmp_path / "shared").mkdir()
    # "walk" lists a link to a folder with the files. Making a real link needs special rights
    # on Windows, so we only return what "walk" would.
    monkeypatch.setattr(Path, "walk", lambda *_, **__: [(tmp_path, [], ["a.txt", "shared"])])
    with caplog.at_level(logging.WARNING):
        assert read_folder(tmp_path) == [Chunk("a.txt", "Text.")]
    assert "shared: skipped, because we do not follow links to folders" in caplog.text


def test_empty_folder_is_explained(tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="No documents"):
        read_folder(tmp_path)


@pytest.mark.parametrize("name", ["bad.md", "bad.txt", "bad.pdf", "bad.docx"])
def test_unreadable_document_is_refused(tmp_path: Path, name: str) -> None:
    (tmp_path / "good.md").write_text("Text.")
    (tmp_path / name).write_bytes(b"\xff\xfe\xfa")
    with pytest.raises(DocumentError, match="It is"):
        read_folder(tmp_path)


def test_text_before_the_first_heading_is_kept(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("Hello\n## Pets\nDogs only.", encoding="utf-8-sig")
    assert [chunk.text for chunk in read_folder(tmp_path)] == ["Hello", "Pets\nDogs only."]
