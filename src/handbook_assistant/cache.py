"""Remember results for a while, so that a model does not do the same work twice.

Many people ask the same: how do I get the guest WiFi? The second person gets the answer at once. It
costs nothing, and it even works while the model is down.

This stays in the memory of this server, and is gone when the server stops. A question is never in
here in plain text, but an answer is.
"""

import hashlib
import threading
import time
from collections import OrderedDict
from typing import Literal

from handbook_assistant.embedding_model import Embedding, EmbeddingModel, Progress
from handbook_assistant.monitoring import CACHE

# More than this would need too much memory. Then the one that nobody has used for longest goes.
MOST = 1000


class Cache[Value]:
    """Keeps results for some minutes. Many requests use it at the same time.

    The key must hold everything that the result depends on. For an answer, this is the whole text
    for the model, with the pieces of the handbook. So a person who may read other documents, or a
    document that has changed, gives another key, and nobody sees an answer that is not for them.
    """

    def __init__(self, name: Literal["answer", "embedding"], minutes: int) -> None:
        self._name = name
        self._seconds = minutes * 60
        self._lock = threading.Lock()
        self._kept: OrderedDict[bytes, tuple[float, Value]] = OrderedDict()

    def get(self, key: str) -> Value | None:
        """Return what we have for this key, or None."""
        name = _hash(key)
        with self._lock:
            until, value = self._kept.get(name, (0.0, None))
            if value is not None and time.monotonic() >= until:
                del self._kept[name]
                value = None
            if value is not None:
                self._kept.move_to_end(name)
        CACHE.labels(self._name, "miss" if value is None else "hit").inc()
        return value

    def put(self, key: str, value: Value) -> None:
        """Keep a result, unless ANSWER_CACHE_MINUTES is 0."""
        if not self._seconds:
            return
        name, now = _hash(key), time.monotonic()
        with self._lock:
            # Also throw away what nobody has asked for again. It can be about something private.
            for old in [old for old, (until, _) in self._kept.items() if now >= until]:
                del self._kept[old]
            self._kept[name] = (now + self._seconds, value)
            self._kept.move_to_end(name)
            while len(self._kept) > MOST:
                self._kept.popitem(last=False)


class CachedEmbeddingModel:
    """Remembers the embeddings of questions. Those of documents are in the database."""

    def __init__(self, model: EmbeddingModel, minutes: int) -> None:
        self._model = model
        self._cache = Cache[Embedding]("embedding", minutes)

    def embed_documents(
        self, texts: list[str], progress: Progress = lambda ready: None
    ) -> list[Embedding]:
        """Return one embedding per piece of a document, in the same order."""
        return self._model.embed_documents(texts, progress)

    def embed_question(self, question: str) -> Embedding:
        """Return the embedding of a question."""
        embedding = self._cache.get(question)
        if embedding is None:
            embedding = self._model.embed_question(question)
            self._cache.put(question, embedding)
        return embedding


def _hash(key: str) -> bytes:
    return hashlib.sha256(key.encode()).digest()
