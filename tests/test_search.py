"""Step 2: finding pieces by meaning and by words."""

import pytest

from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DatabaseError
from handbook_assistant.search import HandbookSearch, Match
from handbook_assistant.settings import Settings
from support import FakeChunkStore, FakeEmbeddingModel, filled_store

SETTINGS = Settings(embedding_model_name="test-model")


@pytest.fixture
def store(chunks: list[Chunk]) -> FakeChunkStore:
    """A store that already holds the test handbook."""
    return filled_store(chunks)


def test_same_meaning_is_found_without_shared_words(store: FakeChunkStore) -> None:
    search = HandbookSearch(store, FakeEmbeddingModel(), SETTINGS)
    best = search.search("Can I bring my puppy?", limit=3)[0]
    assert best.chunk.source == "holidays.md > Pets"


def test_exact_code_is_found_by_its_words() -> None:
    # The fake embedding model knows none of these codes, so meaning cannot help.
    codes = [Chunk(f"help.md > E-{number}", f"Error E-{number}") for number in range(100, 160)]
    search = HandbookSearch(filled_store(codes), FakeEmbeddingModel(), SETTINGS)
    best = search.search("What is E-142?", limit=3)[0]
    assert best.chunk.source == "help.md > E-142"
    assert best.words_place == 1


def test_good_in_both_searches_beats_best_in_one() -> None:
    chunk = Chunk("a.md", "text")
    both, only_first = Match(chunk, 3, 3), Match(chunk, 1, None)
    assert both.score > only_first.score > Match(chunk, None, 2).score


def test_searching_does_not_read_the_handbook_again(store: FakeChunkStore) -> None:
    model = FakeEmbeddingModel()
    search = HandbookSearch(store, model, SETTINGS)
    search.search("dogs", limit=1)
    search.search("coffee", limit=1)
    assert model.document_calls == 0


def test_an_empty_store_says_what_to_do() -> None:
    with pytest.raises(DatabaseError, match="handbook ingest"):
        HandbookSearch(FakeChunkStore(), FakeEmbeddingModel(), SETTINGS)


def test_another_embedding_model_is_refused(store: FakeChunkStore) -> None:
    with pytest.raises(DatabaseError, match="test-model, but the settings say other-model"):
        HandbookSearch(store, FakeEmbeddingModel(), Settings(embedding_model_name="other-model"))
