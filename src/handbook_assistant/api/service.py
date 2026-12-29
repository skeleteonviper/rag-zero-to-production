"""What all requests share: connections to the database and the models, and a limit on work.

Opening these takes seconds, so the server does it once. Each request then borrows what it needs.
"""

import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

from handbook_assistant.answer_check import Answer
from handbook_assistant.assistant import write_answer
from handbook_assistant.chat_model import ChatModel, create_chat_model
from handbook_assistant.chunk_store import ChunkStore, open_chunk_store_pool
from handbook_assistant.embedding_model import EmbeddingModel, create_embedding_model
from handbook_assistant.errors import BusyError
from handbook_assistant.model_service import open_client
from handbook_assistant.reranker import Reranker, create_reranker
from handbook_assistant.search import HandbookSearch, Match
from handbook_assistant.settings import Settings


class QuestionService:
    """Answers questions from many requests at once. Tests build one with fake parts."""

    def __init__(
        self,
        settings: Settings,
        borrow_store: Callable[[], AbstractContextManager[ChunkStore]],
        embedding_model: EmbeddingModel,
        reranker: Reranker | None,
        chat_model: ChatModel,
    ) -> None:
        self._settings = settings
        self._borrow_store = borrow_store
        self._embedding_model = embedding_model
        self._reranker = reranker
        self._chat_model = chat_model
        self._free_places = threading.BoundedSemaphore(settings.questions_at_once)

    @contextmanager
    def place(self) -> Iterator[None]:
        """Take one of the places for a question, or refuse at once when all are taken.

        Without this limit, a hundred questions would wait for the same model, and nobody would
        get an answer in time.
        """
        if not self._free_places.acquire(blocking=False):
            raise BusyError("All places are taken. Raise QUESTIONS_AT_ONCE if the model allows it.")
        try:
            yield
        finally:
            self._free_places.release()

    def search(self, question: str) -> list[Match]:
        """Step 2: find the pieces that fit the question best."""
        with self._open_search() as search:
            return search.search(question, self._settings.search_limit)

    def answer(self, question: str, matches: list[Match]) -> Answer:
        """Steps 3 and 4: let the model answer, then check it.

        This takes much longer than the search and needs no database. So the connection is
        already free again, and others can search in the meantime.
        """
        return write_answer(self._chat_model, question, matches)

    def check_ready(self) -> None:
        """Raise an error when we could not search right now."""
        with self._open_search():
            pass  # opening it already checks the database and the stored handbook

    @contextmanager
    def _open_search(self) -> Iterator[HandbookSearch]:
        """Borrow a connection, and check that the handbook in the database can be searched.

        We check each time, because somebody may store the handbook again while we are running.
        """
        with self._borrow_store() as store:
            yield HandbookSearch(store, self._embedding_model, self._reranker, self._settings)


@contextmanager
def open_service(settings: Settings) -> Iterator[QuestionService]:
    """Open everything that the requests share, and close it when the server stops."""
    # One connection for each question, and one more, so that a health check can look too.
    connections = settings.questions_at_once + 1
    with (
        open_client(settings) as client,
        open_chunk_store_pool(settings, connections) as borrow_store,
    ):
        yield QuestionService(
            settings,
            borrow_store,
            create_embedding_model(settings, client),
            create_reranker(settings, client),
            create_chat_model(settings, client),
        )
