"""Step 2: finding the pieces closest in meaning."""

import pytest

from handbook_assistant.documents import Chunk
from handbook_assistant.errors import ModelError
from handbook_assistant.search import SearchIndex, similarity
from support import FakeEmbeddingModel


def test_same_meaning_is_found_without_shared_words(chunks: list[Chunk]) -> None:
    index = SearchIndex(chunks, FakeEmbeddingModel())
    best = index.search("Can I bring my puppy?", limit=3)[0]
    assert best.chunk.source == "holidays.md > Pets"


def test_best_piece_comes_first_and_limit_is_respected(chunks: list[Chunk]) -> None:
    index = SearchIndex(chunks, FakeEmbeddingModel())
    scores = [match.score for match in index.search("dogs", limit=10)]
    assert len(scores) == len(chunks)
    assert scores == sorted(scores, reverse=True)
    assert len(index.search("dogs", limit=1)) == 1


def test_documents_are_embedded_only_once(chunks: list[Chunk]) -> None:
    model = FakeEmbeddingModel()
    index = SearchIndex(chunks, model)
    index.search("dogs", limit=1)
    index.search("coffee", limit=1)
    assert model.document_calls == 1


def test_an_empty_index_finds_nothing() -> None:
    assert SearchIndex([], FakeEmbeddingModel()).search("dogs", limit=3) == []


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ([1, 0], [1, 0], 1),  # same direction: same meaning
        ([1, 0], [5, 0], 1),  # the length does not matter
        ([1, 0], [0, 1], 0),  # nothing in common
        ([1, 0], [-1, 0], -1),  # opposite
    ],
)
def test_similarity(first: list[float], second: list[float], expected: float) -> None:
    assert similarity(first, second) == pytest.approx(expected)


def test_different_lengths_cannot_be_compared() -> None:
    with pytest.raises(ModelError, match="different lengths"):
        similarity([1, 0], [1, 0, 0])
