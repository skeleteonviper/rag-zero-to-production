"""Step 2, retrieve: find the pieces whose meaning is closest to the question."""

from handbook_assistant.chunk_store import ChunkStore, Match
from handbook_assistant.embedding_model import EmbeddingModel
from handbook_assistant.errors import DatabaseError


class HandbookSearch:
    """Searches the stored handbook. Only the question still needs an embedding."""

    def __init__(self, store: ChunkStore, model: EmbeddingModel, model_name: str) -> None:
        """Check first that the store can be searched with this embedding model."""
        stored_models = store.embedding_models()
        if not stored_models:
            raise DatabaseError(
                "The handbook is not in the database yet. Store it with: uv run handbook ingest"
            )
        # Every model has its own map of meanings. Comparing places on two different maps
        # would give wrong results without any error.
        if stored_models != {model_name}:
            raise DatabaseError(
                "The handbook was stored with the embedding model "
                f"{', '.join(sorted(stored_models))}, but the "
                f"settings say {model_name}. Store it again with: uv run handbook ingest"
            )
        self._store = store
        self._model = model

    def search(self, question: str, limit: int) -> list[Match]:
        """Return the pieces closest in meaning, best first.

        There is always a closest piece, even when the handbook has no answer. So a match is
        not proof: the answer model still has to say when the pieces do not help.
        """
        return self._store.find_closest(self._model.embed_question(question), limit)
