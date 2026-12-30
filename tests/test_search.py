"""Step 2: finding pieces by meaning and by words."""

import pytest

from handbook_assistant.access import Reader
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DatabaseError
from handbook_assistant.search import RERANK_CANDIDATES, HandbookSearch, Match
from handbook_assistant.settings import Settings
from support import FakeChunkStore, FakeEmbeddingModel, FakeReranker, filled_store

GUEST = Reader(frozenset())
SETTINGS = Settings(embedding_model_name="test-model")


@pytest.fixture
def store(chunks: list[Chunk]) -> FakeChunkStore:
    """A store that already holds the test handbook."""
    return filled_store(chunks)


def test_same_meaning_is_found_without_shared_words(store: FakeChunkStore) -> None:
    search = HandbookSearch(store, GUEST, FakeEmbeddingModel(), None, SETTINGS)
    best = search.search("Can I bring my puppy?", limit=3)[0]
    assert best.chunk.source == "holidays.md > Pets"


def test_exact_code_is_found_by_its_words() -> None:
    # The fake embedding model knows none of these codes, so meaning cannot help.
    codes = [Chunk(f"help.md > E-{number}", f"Error E-{number}") for number in range(100, 160)]
    search = HandbookSearch(filled_store(codes), GUEST, FakeEmbeddingModel(), None, SETTINGS)
    best = search.search("What is E-142?", limit=3)[0]
    assert best.chunk.source == "help.md > E-142"
    assert best.words_place == 1


def test_good_in_both_searches_beats_best_in_one() -> None:
    chunk = Chunk("a.md", "text")
    both, only_first = Match(chunk, ".", "a.md", 3, 3), Match(chunk, ".", "a.md", 1, None)
    assert both.score > only_first.score > Match(chunk, ".", "a.md", None, 2).score


def test_reranker_moves_a_good_piece_up() -> None:
    pieces = [Chunk(f"a.md > {number}", f"Coffee {number}") for number in range(30)]
    reranker = FakeReranker("Coffee 4")
    search = HandbookSearch(filled_store(pieces), GUEST, FakeEmbeddingModel(), reranker, SETTINGS)
    places = [match.chunk.source for match in search.search("coffee", limit=3)]
    assert "a.md > 4" in places  # it was in place 5
    assert places[0] == "a.md > 0"  # the old order still counts
    assert len(reranker.texts) == RERANK_CANDIDATES


def test_reranker_never_returns_fewer_pieces_than_asked_for() -> None:
    pieces = [Chunk(f"a.md > {number}", f"Coffee {number}") for number in range(30)]
    reranker = FakeReranker("Coffee 4")
    search = HandbookSearch(filled_store(pieces), GUEST, FakeEmbeddingModel(), reranker, SETTINGS)
    assert len(search.search("coffee", limit=15)) == 15


def test_searching_does_not_read_the_handbook_again(store: FakeChunkStore) -> None:
    model = FakeEmbeddingModel()
    search = HandbookSearch(store, GUEST, model, None, SETTINGS)
    search.search("dogs", limit=1)
    search.search("coffee", limit=1)
    assert model.document_calls == 0


def test_an_empty_store_says_what_to_do() -> None:
    with pytest.raises(DatabaseError, match="handbook ingest"):
        HandbookSearch(FakeChunkStore(), GUEST, FakeEmbeddingModel(), None, SETTINGS)


def test_another_embedding_model_is_refused(store: FakeChunkStore) -> None:
    with pytest.raises(DatabaseError, match="test-model, but the settings say other-model"):
        HandbookSearch(
            store, GUEST, FakeEmbeddingModel(), None, Settings(embedding_model_name="other-model")
        )
