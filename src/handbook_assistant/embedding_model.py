"""Turn the meaning of a text into numbers, with a model made for that job.

Such a list of numbers is called an embedding. Texts with a similar meaning get similar
numbers, even when they share no words. The rest of the application only knows
`EmbeddingModel`, so another kind of provider needs only one more class here.
"""

import math
from collections.abc import Callable
from typing import Protocol

import httpx

from handbook_assistant.errors import ModelError
from handbook_assistant.model_service import ModelService, key_header
from handbook_assistant.settings import Settings

Embedding = list[float]

# Called with how many texts are ready, to show progress during a long document.
Progress = Callable[[int], None]

# We send long lists in parts, because services limit how many texts fit in one request. Small
# parts also let a question in between: a local model does one request after the other.
BATCH_SIZE = 16


class EmbeddingModel(Protocol):
    """Anything that can turn texts into embeddings. Tests use a fake one."""

    def embed_documents(
        self, texts: list[str], progress: Progress = lambda ready: None
    ) -> list[Embedding]:
        """Return one embedding per piece of a document, in the same order."""
        ...

    def embed_question(self, question: str) -> Embedding:
        """Return the embedding of a question."""
        ...


class OpenAIStyleEmbeddingModel:
    """Works with Ollama, OpenAI, Gemini, Voyage and others that use the "embeddings" format."""

    def __init__(self, settings: Settings, client: httpx.Client) -> None:
        self._url = f"{settings.embedding_model_url}/embeddings"
        self._service = ModelService(client, "EMBEDDING_MODEL")
        self._name = settings.embedding_model_name
        self._headers = key_header(settings.embedding_model_api_key.get_secret_value())
        # Many models want to be told if a text is a question or a document.
        self._question_prefix = settings.embedding_question_prefix
        self._document_prefix = settings.embedding_document_prefix

    def embed_documents(
        self, texts: list[str], progress: Progress = lambda ready: None
    ) -> list[Embedding]:
        """Return one embedding per piece of a document, in the same order."""
        embeddings: list[Embedding] = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = texts[start : start + BATCH_SIZE]
            embeddings.extend(self._embed([self._document_prefix + text for text in batch]))
            progress(len(embeddings))
        if len({len(embedding) for embedding in embeddings}) > 1:
            raise ModelError("The embedding model sent lists of different lengths. Try again.")
        return embeddings

    def embed_question(self, question: str) -> Embedding:
        """Return the embedding of a question."""
        return self._embed([self._question_prefix + question])[0]

    def _embed(self, texts: list[str]) -> list[Embedding]:
        """Send one request and check the reply."""
        body = {"model": self._name, "input": texts}
        data = self._service.post(self._url, self._headers, body)
        try:
            # "index" says which text each embedding belongs to.
            items = sorted(data["data"], key=lambda item: item["index"])
            embeddings = [[float(number) for number in item["embedding"]] for item in items]
            complete = [item["index"] for item in items] == list(range(len(texts)))
        except (KeyError, TypeError, ValueError):
            raise ModelError("The model service sent a reply we could not read.") from None

        # A missing or broken embedding would connect a piece to the wrong meaning, unnoticed.
        if not complete or not all(_usable(embedding) for embedding in embeddings):
            raise ModelError("The embedding model sent an incomplete reply. Try again.")
        return embeddings


def create_embedding_model(settings: Settings, client: httpx.Client) -> EmbeddingModel:
    """Create the embedding model from the settings. Today, one class covers every provider."""
    return OpenAIStyleEmbeddingModel(settings, client)


def _usable(embedding: Embedding) -> bool:
    """Check for real numbers that are not all zero. Only then can we compare meanings."""
    return any(embedding) and all(math.isfinite(number) for number in embedding)
