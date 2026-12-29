"""Helpers for the tests of the web API and the chat page."""

import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from typing import Any

import uvicorn

from handbook_assistant.api.application import create_app
from handbook_assistant.api.service import QuestionService
from handbook_assistant.chat_model import ChatModel
from handbook_assistant.documents import Chunk
from handbook_assistant.settings import Settings
from support import FakeChatModel, FakeChunkStore, FakeEmbeddingModel, filled_store


def make_service(
    chunks: list[Chunk],
    answer: str | Exception | ChatModel = "On Fridays [1]",
    store: FakeChunkStore | None = None,
    **settings: Any,
) -> QuestionService:
    """A service with fake parts. Only the settings are real."""
    options = Settings(embedding_model_name="test-model", **settings)
    ready = filled_store(chunks) if store is None else store
    model = FakeChatModel(answer) if isinstance(answer, str | Exception) else answer
    return QuestionService(options, lambda: nullcontext(ready), FakeEmbeddingModel(), None, model)


class SlowModel:
    """Writes only when the test allows it."""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.may_finish = threading.Event()

    def reply(self, prompt: str) -> str:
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
