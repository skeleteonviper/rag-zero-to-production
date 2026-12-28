"""Step 2: finding the pieces closest in meaning."""

import pytest

from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DatabaseError
from handbook_assistant.search import HandbookSearch
from support import FakeChunkStore, FakeEmbeddingModel

MODEL = "test-model"


@pytest.fixture
def store(chunks: list[Chunk]) -> FakeChunkStore:
    """A store that already holds the test handbook."""
    store = FakeChunkStore()
    texts = [chunk.text for chunk in chunks]
    store.replace_all(chunks, FakeEmbeddingModel().embed_documents(texts), MODEL)
    return store


def test_same_meaning_is_found_without_shared_words(store: FakeChunkStore) -> None:
    search = HandbookSearch(store, FakeEmbeddingModel(), MODEL)
    best = search.search("Can I bring my puppy?", limit=3)[0]
    assert best.chunk.source == "holidays.md > Pets"


def test_searching_does_not_read_the_handbook_again(store: FakeChunkStore) -> None:
    model = FakeEmbeddingModel()
    search = HandbookSearch(store, model, MODEL)
    search.search("dogs", limit=1)
    search.search("coffee", limit=1)
    assert model.document_calls == 0


def test_an_empty_store_says_what_to_do() -> None:
    with pytest.raises(DatabaseError, match="handbook ingest"):
        HandbookSearch(FakeChunkStore(), FakeEmbeddingModel(), MODEL)


def test_another_embedding_model_is_refused(store: FakeChunkStore) -> None:
    with pytest.raises(DatabaseError, match="test-model, but the settings say other-model"):
        HandbookSearch(store, FakeEmbeddingModel(), "other-model")
