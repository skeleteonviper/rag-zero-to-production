"""Step 2: finding the right pieces."""

from handbook_assistant.documents import Chunk
from handbook_assistant.search import search


def test_best_piece_comes_first(chunks: list[Chunk]) -> None:
    best = search("Who cleans the coffee machine?", chunks, limit=3)[0]
    assert best.chunk.source == "kitchen.md > Coffee machine"
    assert best.shared_words == ("coffee", "machine")


def test_rare_words_count_more() -> None:
    common, rare = Chunk("common", "office"), Chunk("rare", "dogs")
    results = search("office dogs", [common, Chunk("other", "office"), rare], limit=3)
    assert results[0].chunk == rare


def test_limit_is_respected(chunks: list[Chunk]) -> None:
    assert len(search("office", chunks, limit=10)) > 1
    assert len(search("office", chunks, limit=1)) == 1


def test_nothing_found(chunks: list[Chunk]) -> None:
    assert search("zebra", chunks, limit=3) == []
    assert search("what is the?", chunks, limit=3) == []


def test_letters_with_accents_match() -> None:
    chunk = Chunk("a", "Open the café at nine")
    assert search("CAFÉ", [chunk], limit=1)[0].chunk == chunk
