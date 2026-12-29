"""Step 2, retrieve: find the pieces that fit the question, by meaning and by words.

Search by meaning understands "vacation" when the handbook says "annual leave". Search by words
finds exact codes and names, such as "VPN-821". Each is good where the other one is weak, so we
use both and combine their results.
"""

from collections import defaultdict
from dataclasses import dataclass

from handbook_assistant.chunk_store import ChunkStore
from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import EmbeddingModel
from handbook_assistant.errors import DatabaseError
from handbook_assistant.settings import Settings

# How many results each search may suggest, before we choose the best of both.
CANDIDATES = 50

# From the method "reciprocal rank fusion". A larger number makes first places count less.
RANK_CONSTANT = 60


@dataclass(frozen=True)
class Match:
    """A piece of the handbook that may help, and why we think so."""

    chunk: Chunk
    meaning_place: int | None = None  # its place in the search by meaning. 1 is the best
    words_place: int | None = None  # its place in the search by words

    @property
    def score(self) -> float:
        """A piece that is near the top of one list is good. Near the top of both is better.

        We use places and not the scores of the two searches, because those cannot be compared:
        one measures an angle, and the other counts words.
        """
        places = (self.meaning_place, self.words_place)
        return sum(1 / (RANK_CONSTANT + place) for place in places if place)


class HandbookSearch:
    """Searches the stored handbook. Only the question still needs an embedding."""

    def __init__(self, store: ChunkStore, model: EmbeddingModel, settings: Settings) -> None:
        """Check first that the store can be searched with this embedding model."""
        model_name = settings.embedding_model_name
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
        self._language = settings.handbook_language

    def search(self, question: str, limit: int) -> list[Match]:
        """Return the best pieces of both searches, best first.

        There is always a closest piece, even when the handbook has no answer. So a match is
        not proof: the answer model still has to say when the pieces do not help.
        """
        by_meaning = self._store.find_closest(self._model.embed_question(question), CANDIDATES)
        by_words = self._store.find_words(question, self._language, CANDIDATES)

        places: dict[Chunk, dict[str, int]] = defaultdict(dict)
        for name, found in (("meaning_place", by_meaning), ("words_place", by_words)):
            for place, chunk in enumerate(found, 1):
                places[chunk].setdefault(name, place)
        matches = [Match(chunk, **where) for chunk, where in places.items()]
        return sorted(matches, key=lambda match: match.score, reverse=True)[:limit]
