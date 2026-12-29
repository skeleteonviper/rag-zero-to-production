"""Helpers for the tests of the web API and the pages."""

import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from typing import Any
from uuid import UUID, uuid4

import uvicorn

from handbook_assistant.api.application import create_app
from handbook_assistant.api.service import QuestionService
from handbook_assistant.chat_model import ChatModel
from handbook_assistant.conversation_store import StoredExchange
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import UnknownConversationError
from handbook_assistant.settings import Settings
from support import FakeChatModel, FakeChunkStore, FakeEmbeddingModel, FakeJobStore, filled_store


class FakeConversationStore:
    """Keeps conversations in memory."""

    def __init__(self) -> None:
        self.conversations: dict[UUID, list[StoredExchange]] = {}

    def check_ready(self) -> None:
        """Memory is always ready."""

    def create(self) -> UUID:
        conversation_id = uuid4()
        self.conversations[conversation_id] = []
        return conversation_id

    def exchanges(self, conversation_id: UUID, last: int | None = None) -> list[StoredExchange]:
        return self._find(conversation_id)[-last if last else 0 :]

    def add(self, conversation_id: UUID, exchange: StoredExchange) -> None:
        self._find(conversation_id).append(exchange)

    def delete(self, conversation_id: UUID) -> None:
        self._find(conversation_id)
        del self.conversations[conversation_id]

    def _find(self, conversation_id: UUID) -> list[StoredExchange]:
        if conversation_id not in self.conversations:
            raise UnknownConversationError
        return self.conversations[conversation_id]


def make_service(
    chunks: list[Chunk],
    answer: str | Exception | ChatModel = "On Fridays [1]",
    store: FakeChunkStore | None = None,
    jobs: FakeJobStore | None = None,
    **settings: Any,
) -> QuestionService:
    """A service with fake parts. Only the settings are real."""
    options = Settings(embedding_model_name="test-model", **settings)
    ready = filled_store(chunks) if store is None else store
    model = FakeChatModel(answer) if isinstance(answer, str | Exception) else answer
    conversations = FakeConversationStore()
    open_jobs = jobs or FakeJobStore()
    return QuestionService(
        options,
        lambda: nullcontext(ready),
        lambda: nullcontext(conversations),
        lambda: nullcontext(open_jobs),
        FakeEmbeddingModel(),
        None,
        model,
    )


class SlowModel:
    """Writes an answer only when the test allows it. Completes a question at once."""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.may_finish = threading.Event()

    def reply(self, prompt: str) -> str:
        if "CONVERSATION" in prompt:
            return "When may dogs come?"
        self.started.set()
        assert self.may_finish.wait(20)
        return "On Fridays [1]"


@contextmanager
def running(service: QuestionService) -> Iterator[str]:
    """Run a real server at a free address, and stop it after the test."""
    with socket.socket() as place:
        place.bind(("127.0.0.1", 0))
        web = uvicorn.Server(uvicorn.Config(create_app(service), log_config=None))
        thread = threading.Thread(target=web.run, kwargs={"sockets": [place]})
        thread.start()
        try:
            wait_until(lambda: web.started)
            yield f"http://127.0.0.1:{place.getsockname()[1]}"
        finally:
            web.should_exit = True
            thread.join(20)
            assert not thread.is_alive()


def wait_until(ready: Callable[[], bool]) -> None:
    end = time.monotonic() + 20
    while not ready():
        assert time.monotonic() < end, "This took too long."
        time.sleep(0.02)
