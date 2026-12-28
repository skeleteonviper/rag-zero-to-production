"""Step 1: reading and splitting the documents."""

from pathlib import Path

import pytest

from handbook_assistant.documents import (
    MAX_CHUNK_CHARACTERS,
    Chunk,
    load_chunks,
    split_document,
)
from handbook_assistant.errors import DocumentError

REAL_HANDBOOK = Path(__file__).parents[1] / "data" / "handbook"


def test_each_section_becomes_a_piece(chunks: list[Chunk]) -> None:
    assert [chunk.source for chunk in chunks] == [
        "holidays.md > Holiday rules",  # the text before the first section is kept too
        "holidays.md > Summer closing",
        "holidays.md > Pets",
        "kitchen.md > Coffee machine",
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("# Only a title", []),
        ("Just some text.", [Chunk("a.md > Introduction", "Just some text.")]),
        ("## Pets\nDogs only.", [Chunk("a.md > Pets", "Pets\nDogs only.")]),
    ],
)
def test_unusual_documents(text: str, expected: list[Chunk]) -> None:
    assert split_document("a.md", text) == expected


def test_real_handbook_can_be_read() -> None:
    assert load_chunks(REAL_HANDBOOK)


def test_missing_folder_is_explained(tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="does not exist"):
        load_chunks(tmp_path / "missing")


def test_empty_folder_is_explained(tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="No Markdown"):
        load_chunks(tmp_path)


def test_unreadable_document_stops_the_program(tmp_path: Path) -> None:
    (tmp_path / "bad.md").write_bytes(b"\xff\xfe\xfa")
    with pytest.raises(DocumentError, match=r"bad\.md"):
        load_chunks(tmp_path)


def test_hidden_windows_mark_is_removed(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("# Title\nHello", encoding="utf-8-sig")
    assert load_chunks(tmp_path) == [Chunk("a.md > Title", "Title\nHello")]


def test_too_long_section_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "long.md"
    path.write_text("## A\n" + "x" * (MAX_CHUNK_CHARACTERS - 2))  # exactly at the limit
    assert load_chunks(tmp_path)

    path.write_text("## A\n" + "x" * MAX_CHUNK_CHARACTERS)
    with pytest.raises(DocumentError, match=r"long\.md > A.*too long"):
        load_chunks(tmp_path)
