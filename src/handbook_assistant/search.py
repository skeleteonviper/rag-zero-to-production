"""Step 2, retrieve: find the pieces that fit the question, and put the best ones first.

Search by meaning understands "vacation" when the handbook says "annual leave". Search by words
finds exact codes and names, such as "VPN-821". Each is good where the other one is weak, so we
use both and combine their results. Then a reranker reads the best ones again, to improve the order.
"""

import logging
from collections import defaultdict
from dataclasses import dataclass, replace

from handbook_assistant.access import Reader
from handbook_assistant.chunk_store import ChunkStore, Found
from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding, EmbeddingModel
from handbook_assistant.errors import DatabaseError, ModelError
from handbook_assistant.monitoring import PROBLEMS, step
from handbook_assistant.reranker import Reranker
from handbook_assistant.settings import Settings

log = logging.getLogger(__name__)

# How many results each search may suggest, before we choose the best of both.
CANDIDATES = 50

# How many of them the reranker reads, or SEARCH_LIMIT if that is higher. More takes longer, and
# did not help in our measurement.
RERANK_CANDIDATES = 10

# From the method "reciprocal rank fusion". A larger number makes first places count less.
RANK_CONSTANT = 60


@dataclass(frozen=True)
class Match:
    """A piece of the handbook that may help, and why we think so."""

    chunk: Chunk
    folder: str  # whoever sees something from this piece must be allowed to read this folder
    document: str = ""  # its name. Empty for a text that is not from the handbook
    meaning_place: int | None = None  # its place in the search by meaning. 1 is the best
    words_place: int | None = None  # its place in the search by words
    reranker_place: int | None = None  # its place after the reranker read it

    @property
    def score(self) -> float:
        """A piece that is near the top of one list is good. Near the top of both is better.

        We use places and not the scores of the two searches, because those cannot be compared:
        one measures an angle, and the other adds the weights of words.
        """
        return _points(self.meaning_place) + _points(self.words_place)


@dataclass(frozen=True)
class SearchResult:
    """What we found, and if a part of the search did not work."""

    matches: list[Match]
    is_limited: bool = False  # only the search by words worked, so a good piece may be missing


class HandbookSearch:
    """Searches what one reader may read. Only the question still needs an embedding."""

    def __init__(
        self,
        store: ChunkStore,
        reader: Reader,
        model: EmbeddingModel,
        reranker: Reranker | None,
        settings: Settings,
    ) -> None:
        """Check first that the store can be searched."""
        check_searchable(store, settings)
        self._handbook = store.read_as(reader)
        self._model = model
        self._reranker = reranker
        self._language = settings.handbook_language

    def search(self, question: str, limit: int) -> list[Match]:
        """Return the best pieces of both searches, best first. Raise an error if a model fails.

        There is always a closest piece, even when the handbook has no answer. So a match is
        not proof: the answer model still has to say when the pieces do not help.
        """
        matches = self._find(question, self._embed(question))
        if self._reranker:
            matches = self._rerank(self._reranker, question, matches[: _candidates(limit)])
        return matches[:limit]

    def search_anyway(self, question: str, limit: int) -> SearchResult:
        """The same for a person who waits: when a model fails, use the parts that still work.

        The commands and the exam do not use this one. They must show that something is wrong.
        """
        embedding = None
        try:
            embedding = self._embed(question)
        except ModelError as error:
            PROBLEMS.labels("model").inc()
            log.error("Search uses only words now, and not the meaning: %s", error)
        matches = self._find(question, embedding)
        if self._reranker and matches:
            try:
                matches = self._rerank(self._reranker, question, matches[: _candidates(limit)])
            except ModelError as error:
                PROBLEMS.labels("model").inc()
                log.error("Search leaves out the reranker: %s", error)
        return SearchResult(matches[:limit], is_limited=embedding is None)

    def _embed(self, question: str) -> Embedding:
        with step("embedding"):
            return self._model.embed_question(question)

    def _find(self, question: str, embedding: Embedding | None) -> list[Match]:
        """Return the results of both searches, best first. Without an embedding, only of one."""
        with step("database"):
            by_meaning = self._handbook.find_closest(embedding, CANDIDATES) if embedding else []
            by_words = self._handbook.find_words(
                question, self._language, CANDIDATES, any_word=embedding is None
            )

        places: dict[Found, dict[str, int]] = defaultdict(dict)
        for name, results in (("meaning_place", by_meaning), ("words_place", by_words)):
            for place, found in enumerate(results, 1):
                places[found].setdefault(name, place)
        matches = [
            Match(found.chunk, found.folder, found.document, **where)
            for found, where in places.items()
        ]
        return sorted(matches, key=lambda match: match.score, reverse=True)

    def _rerank(self, reranker: Reranker, question: str, matches: list[Match]) -> list[Match]:
        """Improve the order: combine the opinion of the reranker with the order we had."""
        with step("reranker"):
            scores = reranker.score(question, [match.chunk.text for match in matches])
        ranked = sorted(zip(scores, matches, strict=True), key=lambda pair: pair[0], reverse=True)
        judged = {match: place for place, (_, match) in enumerate(ranked, 1)}
        # A small reranker is sometimes wrong. The old order protects us from its worst mistakes.
        points = {
            match: _points(place) + _points(judged[match]) for place, match in enumerate(matches, 1)
        }
        ordered = sorted(matches, key=lambda match: points[match], reverse=True)
        return [replace(match, reranker_place=judged[match]) for match in ordered]


def check_searchable(store: ChunkStore, settings: Settings) -> None:
    """Raise an error when nobody could search the store with these settings."""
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
    if not store.rules():
        raise DatabaseError(
            "Nobody may read the handbook yet, because the database has no rules about that. "
            "Load them with: uv run handbook access"
        )


def _candidates(limit: int) -> int:
    """Return how many pieces the reranker reads."""
    return max(limit, RERANK_CANDIDATES)


def _points(place: int | None) -> float:
    """Turn a place in a list into points. The best place gives the most."""
    return 1 / (RANK_CONSTANT + place) if place else 0
