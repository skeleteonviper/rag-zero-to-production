"""What all requests share: connections to the database and the models, and a limit on work.

Opening these takes seconds, so the server does it once. Each request then borrows what it needs.
"""

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from uuid import UUID

from handbook_assistant.answer_check import Answer
from handbook_assistant.assistant import write_answer
from handbook_assistant.chat_model import ChatModel, create_chat_model
from handbook_assistant.chunk_store import ChunkStore, borrow_chunk_store
from handbook_assistant.conversation_store import (
    ConversationStore,
    StoredExchange,
    borrow_conversation_store,
)
from handbook_assistant.database import open_pool
from handbook_assistant.document_library import DocumentLibrary
from handbook_assistant.embedding_model import EmbeddingModel, create_embedding_model
from handbook_assistant.errors import BusyError, DatabaseError, UnknownConversationError
from handbook_assistant.follow_up import EXCHANGES_TO_READ, Exchange, complete_question
from handbook_assistant.job_store import JobStore, borrow_job_store
from handbook_assistant.model_service import open_client
from handbook_assistant.reranker import Reranker, create_reranker
from handbook_assistant.search import HandbookSearch, Match
from handbook_assistant.session_store import Person, SessionStore, User, borrow_session_store
from handbook_assistant.settings import Settings

log = logging.getLogger(__name__)


class QuestionService:
    """Answers questions from many requests at once. Tests build one with fake parts."""

    def __init__(
        self,
        settings: Settings,
        borrow_store: Callable[[], AbstractContextManager[ChunkStore]],
        borrow_conversations: Callable[[], AbstractContextManager[ConversationStore]],
        borrow_jobs: Callable[[], AbstractContextManager[JobStore]],
        borrow_sessions: Callable[[], AbstractContextManager[SessionStore]],
        embedding_model: EmbeddingModel,
        reranker: Reranker | None,
        chat_model: ChatModel,
    ) -> None:
        self._settings = settings
        self._borrow_store = borrow_store
        self._borrow_conversations = borrow_conversations
        self._borrow_sessions = borrow_sessions
        self.library = DocumentLibrary(settings, borrow_store, borrow_jobs)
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

    def sign_in(self, person: Person, old_token: str | None) -> str:
        """Start a new session, and return its token. The old one of this browser ends."""
        with self._borrow_sessions() as store:
            if old_token:
                store.end(old_token)
            return store.start(person)

    def find_user(self, token: str, is_active: bool) -> User | None:
        """Return who is signed in with this token. An active person stays signed in."""
        with self._borrow_sessions() as store:
            return store.user(token, is_active=is_active)

    def sign_out(self, token: str) -> None:
        """End the session."""
        with self._borrow_sessions() as store:
            store.end(token)

    def conversations(self) -> AbstractContextManager[ConversationStore]:
        """Borrow a connection to start, read or delete a conversation."""
        return self._borrow_conversations()

    def understand(self, owner: UUID, conversation_id: UUID | None, question: str) -> str:
        """Before step 2: complete a follow-up question with the help of its conversation."""
        if conversation_id is None:
            return question
        with self._borrow_conversations() as store:
            stored = store.exchanges(owner, conversation_id, last=EXCHANGES_TO_READ)
        # The completed questions, because "And in Vienna?" would not help with the next one.
        earlier = [Exchange(one.understood_as, one.answer.text) for one in stored]
        return complete_question(self._chat_model, earlier, question)

    def remember(self, owner: UUID, conversation_id: UUID | None, exchange: StoredExchange) -> None:
        """At the end: keep the answer, if the question belongs to a conversation."""
        if conversation_id is None:
            return
        try:
            with self._borrow_conversations() as store:
                store.add(owner, conversation_id, exchange)
        except UnknownConversationError:
            pass  # deleted while the model still wrote, so there is nothing to keep
        except DatabaseError as error:
            # The person has waited for this answer, so they get it. It is only missing when they
            # load the page again.
            log.error("An answer could not be kept in its conversation: %s", error)

    def search(self, question: str) -> list[Match]:
        """Step 2: find the pieces that fit the question best."""
        with self._open_search() as search:
            return search.search(question, self._settings.search_limit)

    def answer(self, question: str, matches: list[Match], typed: str) -> Answer:
        """Steps 3 and 4: let the model answer, then check it.

        This takes much longer than the search and needs no database. So the connection is
        already free again, and others can search in the meantime.
        """
        return write_answer(self._chat_model, question, matches, typed)

    def check_ready(self) -> None:
        """Raise an error when we could not do everything that needs the database."""
        with self._open_search():
            pass  # opening it already checks the database and the stored handbook
        with self._borrow_conversations() as store:
            store.check_ready()
        with self._borrow_sessions() as sessions:
            sessions.check_ready()
        self.library.check_ready()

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
    # One connection for each question, and four more for everything else, such as finding out who
    # is signed in, and the list of documents. Those only need it for a moment.
    connections = settings.questions_at_once + 4
    with (
        open_client(settings) as client,
        open_pool(settings, connections) as pool,
    ):
        service = QuestionService(
            settings,
            lambda: borrow_chunk_store(pool, settings),
            lambda: borrow_conversation_store(pool, settings),
            lambda: borrow_job_store(pool, settings),
            lambda: borrow_session_store(pool, settings),
            create_embedding_model(settings, client),
            create_reranker(settings, client),
            create_chat_model(settings, client),
        )
        service.library.remove_leftovers()
        yield service
