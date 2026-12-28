"""Helpers that several test files import."""

import json
import math
from pathlib import Path
from typing import Any

import httpx

from handbook_assistant.chunk_store import Match
from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding
from handbook_assistant.errors import ModelError

TEST_HANDBOOK = Path(__file__).parent / "handbook"
TEST_QUESTIONS = Path(__file__).parent / "evaluation" / "questions.toml"


class FakeService:
    """Stands in for a model provider: remembers requests and sends a fixed response."""

    def __init__(self, response: httpx.Response | Exception) -> None:
        self.requests: list[httpx.Request] = []
        self._response = response
        self.client = httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self._response, Exception):
            raise self._response
        return self._response

    @property
    def body(self) -> Any:
        """The content of the only request."""
        (request,) = self.requests
        return json.loads(request.content)


class FakeChatModel:
    """Remembers what it was asked. Gives a fixed answer, or fails like a real service."""

    def __init__(self, answer: str | ModelError) -> None:
        self.prompts: list[str] = []
        self._answer = answer

    def reply(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if isinstance(self._answer, ModelError):
            raise self._answer
        return self._answer


class FakeEmbeddingModel:
    """Knows only a few topics. Each topic has its own place in the list of numbers."""

    TOPICS = (("dog", "puppy", "pets"), ("coffee",), ("closing", "closes", "august"))

    def __init__(self) -> None:
        self.document_calls = 0

    def embed_documents(self, texts: list[str]) -> list[Embedding]:
        self.document_calls += 1
        return [self._embed(text) for text in texts]

    def embed_question(self, question: str) -> Embedding:
        return self._embed(question)

    def _embed(self, text: str) -> Embedding:
        found = [float(any(word in text.lower() for word in topic)) for topic in self.TOPICS]
        return [*found, 0.1]  # the last number is never zero, like in a real embedding


class FakeChunkStore:
    """Keeps the pieces in memory, so that most tests need no database."""

    def __init__(self) -> None:
        self._rows: list[tuple[Chunk, Embedding]] = []
        self._model: str | None = None

    def replace_all(
        self, chunks: list[Chunk], embeddings: list[Embedding], embedding_model: str
    ) -> None:
        self._rows = list(zip(chunks, embeddings, strict=True))
        self._model = embedding_model

    def find_closest(self, embedding: Embedding, limit: int) -> list[Match]:
        matches = [Match(chunk, _similarity(embedding, stored)) for chunk, stored in self._rows]
        return sorted(matches, key=lambda match: match.score, reverse=True)[:limit]

    def sources(self) -> list[str]:
        return [chunk.source for chunk, _ in self._rows]

    def embedding_model(self) -> str | None:
        return self._model


def _similarity(first: Embedding, second: Embedding) -> float:
    return math.sumprod(first, second) / (math.hypot(*first) * math.hypot(*second))
