"""Step 2, retrieve: find the pieces whose meaning is closest to the question.

Lesson 5 replaces the list in memory with a database, so that we do not have to read the
whole handbook again for every question.
"""

import math
from dataclasses import dataclass

from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding, EmbeddingModel
from handbook_assistant.errors import ModelError


@dataclass(frozen=True)
class Match:
    """A piece of the handbook, and how close its meaning is to the question."""

    chunk: Chunk
    score: float  # 1 means the same meaning. Lower means less related.


class SearchIndex:
    """All the pieces with their embeddings, ready to be searched."""

    def __init__(self, chunks: list[Chunk], model: EmbeddingModel) -> None:
        self._model = model
        self._chunks = chunks
        # The slow part. We do it once, and not again for every question.
        self._embeddings = model.embed_documents([chunk.text for chunk in chunks])

    def search(self, question: str, limit: int) -> list[Match]:
        """Return the pieces closest in meaning, best first.

        There is always a closest piece, even when the handbook has no answer. So a match is
        not proof: the answer model still has to say when the pieces do not help.
        """
        asked = self._model.embed_question(question)
        matches = [
            Match(chunk, similarity(asked, embedding))
            for chunk, embedding in zip(self._chunks, self._embeddings, strict=True)
        ]
        return sorted(matches, key=lambda match: match.score, reverse=True)[:limit]


def similarity(first: Embedding, second: Embedding) -> float:
    """Compare two embeddings by their direction (this is called cosine similarity)."""
    if len(first) != len(second):
        raise ModelError("The embedding model sent lists of different lengths. Try again.")
    return math.sumprod(first, second) / (math.hypot(*first) * math.hypot(*second))
