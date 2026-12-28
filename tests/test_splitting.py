"""Step 1: cutting long sections. Nothing may ever be lost."""

import pytest

from handbook_assistant.documents.sections import Block, Chunk, Section
from handbook_assistant.documents.splitting import split_section


def test_short_section_stays_whole() -> None:
    section = Section("Pets", [Block("Dogs only.", (2, 2)), Block("- on Fridays", (3, 3))])
    assert split_section("a.pdf", section, 200) == [
        Chunk("a.pdf > Pets, pages 2-3", "Pets\nDogs only.\n- on Fridays")
    ]


def test_every_piece_has_the_heading_and_respects_the_limit() -> None:
    blocks = [
        Block(f"Rule {number} is short. " + "It is easy to read. " * 5) for number in range(20)
    ]
    chunks = split_section("a.md", Section("Rules", blocks), 300)
    assert len(chunks) > 5
    assert all(chunk.text.startswith("Rules\n") for chunk in chunks)
    assert all(len(chunk.text) <= 300 for chunk in chunks)
    assert {chunk.source for chunk in chunks} == {"a.md > Rules"}


@pytest.mark.parametrize(
    "text",
    [
        " ".join(f"This is sentence number {number}." for number in range(200)),
        " ".join(f"word{number}" for number in range(800)),  # one sentence without an end
        "。".join(f"これは{number}番目の文です" for number in range(200)),  # no spaces
        "".join(f"{number:04}" for number in range(1000)),  # one endless word
    ],
)
def test_nothing_is_lost(text: str) -> None:
    """Every part of the text, however it is written, must be in some piece."""
    chunks = split_section("a.txt", Section("", [Block(text)]), 300)
    assert all(len(chunk.text) <= 300 for chunk in chunks)
    together = "".join("".join(chunk.text.split()) for chunk in chunks)
    whole = "".join(text.split())
    for start in range(0, len(whole) - 8, 8):
        assert whole[start : start + 4] in together
    assert together.endswith(whole[-20:])


def test_last_sentence_is_repeated_in_the_next_piece() -> None:
    blocks = [Block("A" * 100 + ". Ask Tom."), Block("B" * 100 + ".")]
    first, second = split_section("a.md", Section("", blocks), 200)
    assert first.text.endswith("Ask Tom.")
    assert second.text.startswith("Ask Tom.\nB")


def test_huge_heading_leaves_room_for_the_text() -> None:
    chunks = split_section("a.docx", Section("many words " * 100, [Block("The text.")]), 200)
    assert all(len(chunk.text) <= 200 and " ...\n" in chunk.text for chunk in chunks)
    assert sum(chunk.text.count("many words") for chunk in chunks) >= 100  # nothing is lost
    assert chunks[-1].text.endswith("The text.")


def test_heading_without_text_is_kept() -> None:
    chunk = Chunk("a.md > No dogs in the office", "No dogs in the office")
    assert split_section("a.md", Section("No dogs in the office"), 200) == [chunk]
    assert split_section("a.md", Section(""), 200) == []
