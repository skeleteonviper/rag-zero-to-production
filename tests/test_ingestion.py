"""Storing the handbook, so that it can be searched."""

from pathlib import Path

import pytest

from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding
from handbook_assistant.errors import DocumentError, ModelError
from handbook_assistant.ingestion import ingest
from support import TEST_HANDBOOK, FakeChunkStore, FakeEmbeddingModel


class BrokenEmbeddingModel(FakeEmbeddingModel):
    """Fails, like a service that is down."""

    def embed_documents(self, texts: list[str]) -> list[Embedding]:
        raise ModelError("The model is asleep.")


@pytest.fixture
def store() -> FakeChunkStore:
    """A store with an older handbook."""
    store = FakeChunkStore()
    store.replace_all([Chunk("old.md > Old", "An old rule")], [[1, 0, 0, 0]], "old-model")
    return store


def test_new_handbook_replaces_the_old_one(store: FakeChunkStore, chunks: list[Chunk]) -> None:
    count = ingest(TEST_HANDBOOK, FakeEmbeddingModel(), "new-model", store)
    assert count == len(chunks)
    assert store.sources() == [chunk.source for chunk in chunks]
    assert store.embedding_model() == "new-model"


def test_old_handbook_stays_when_the_model_fails(store: FakeChunkStore) -> None:
    with pytest.raises(ModelError):
        ingest(TEST_HANDBOOK, BrokenEmbeddingModel(), "new-model", store)
    assert store.sources() == ["old.md > Old"]


def test_old_handbook_stays_when_the_folder_is_empty(store: FakeChunkStore, tmp_path: Path) -> None:
    with pytest.raises(DocumentError):
        ingest(tmp_path, FakeEmbeddingModel(), "new-model", store)
    assert store.sources() == ["old.md > Old"]
