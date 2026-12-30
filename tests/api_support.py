"""Helpers for the tests of the web API and the pages."""

import socket
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import uvicorn
from fastapi.testclient import TestClient

from handbook_assistant.access import Reader
from handbook_assistant.answer_check import Proposal
from handbook_assistant.api.application import create_app
from handbook_assistant.api.service import QuestionService
from handbook_assistant.audit_store import Action, Event
from handbook_assistant.chat_model import ChatModel
from handbook_assistant.conversation_store import DatedExchange, StoredExchange
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import (
    BlockedUserError,
    LimitError,
    TicketAlreadySentError,
    UnknownConversationError,
    UnknownTicketError,
)
from handbook_assistant.session_store import Person, User
from handbook_assistant.settings import Settings
from handbook_assistant.ticket_store import OpenTicket, Ticket
from handbook_assistant.usage_store import Limit
from support import (
    FakeChatModel,
    FakeChunkStore,
    FakeEmbeddingModel,
    FakeJobStore,
    ModelWithoutTools,
    filled_store,
)

# Three people, and the tokens of their sessions. Anna is a manager, and may change documents. Dana
# belongs to the IT desk.
ANNA = User(uuid4(), "Anna Berg", "anna@example.com", True, Reader(frozenset({"managers"})))
DANA = User(
    uuid4(), "Dana Ito", "dana@example.com", False, Reader(frozenset({"handbook-help-desk"}))
)
BEN = User(uuid4(), "Ben Costa", "ben@example.com", False, Reader(frozenset()))

# What a browser sends along when our own page asks for something.
OWN_PAGE = {"Sec-Fetch-Site": "same-origin"}


class FakeSessionStore:
    """Keeps sessions in memory. These three are already signed in."""

    def __init__(self) -> None:
        self.sessions = {"anna": ANNA, "ben": BEN, "dana": DANA}
        self.people: list[Person] = []  # who has signed in since then
        self.blocked: set[str] = set()
        self.last_was_active = False

    def check_ready(self) -> None:
        """Memory is always ready."""

    def start(self, person: Person) -> str:
        if person.subject in self.blocked:
            raise BlockedUserError("User 1 is blocked.")
        self.people.append(person)
        token = f"token-{len(self.people)}"
        self.sessions[token] = User(
            uuid4(), person.name, person.email, person.may_edit, Reader(person.groups)
        )
        return token

    def user(self, token: str, *, is_active: bool) -> User | None:
        self.last_was_active = is_active
        return self.sessions.get(token)

    def end(self, token: str) -> None:
        self.sessions.pop(token, None)


class FakeConversationStore:
    """Keeps conversations in memory. Uses the rules of the handbook, like the real one."""

    def __init__(self, handbook: FakeChunkStore) -> None:
        self._handbook = handbook
        self.conversations: dict[UUID, list[StoredExchange]] = {}
        self.owners: dict[UUID, UUID] = {}

    def check_ready(self) -> None:
        """Memory is always ready."""

    def create(self, owner: UUID) -> UUID:
        conversation_id = uuid4()
        self.owners[conversation_id] = owner
        self.conversations[conversation_id] = []
        return conversation_id

    def exchanges(
        self, owner: UUID, reader: Reader, conversation_id: UUID, last: int | None = None
    ) -> list[StoredExchange]:
        readable = self._handbook.read_as(reader).rules().keys()
        found = [one for one in self._find(owner, conversation_id) if one.folders <= readable]
        return found[-last if last else 0 :]

    def add(self, owner: UUID, conversation_id: UUID, exchange: StoredExchange) -> None:
        self._find(owner, conversation_id).append(exchange)

    def delete(self, owner: UUID, conversation_id: UUID) -> None:
        self._find(owner, conversation_id)
        del self.conversations[conversation_id]

    def count(self, owner: UUID) -> int:
        return len([one for one in self._of(owner) if self.conversations[one]])

    def everything(self, owner: UUID, reader: Reader) -> tuple[list[DatedExchange], int]:
        found = [
            DatedExchange(
                one,
                datetime(2026, 12, 30, tzinfo=UTC),
                exchange.question,
                exchange.understood_as,
                exchange.answer.text,
                [source.chunk.source for source in exchange.answer.sources],
                _as_stored(exchange.answer.proposal),
            )
            for one in self._of(owner)
            for exchange in self.exchanges(owner, reader, one)
        ]
        return found, sum(len(self.conversations[one]) for one in self._of(owner)) - len(found)

    def delete_all(self, owner: UUID) -> int:
        gone = self._of(owner)
        for one in gone:
            del self.conversations[one]
        return len(gone)

    def _of(self, owner: UUID) -> list[UUID]:
        return [one for one in self.conversations if self.owners[one] == owner]

    def _find(self, owner: UUID, conversation_id: UUID) -> list[StoredExchange]:
        if conversation_id not in self.conversations or self.owners[conversation_id] != owner:
            raise UnknownConversationError
        return self.conversations[conversation_id]


class FakeUsageStore:
    """Counts in memory. The time never ends."""

    def __init__(self) -> None:
        self.used: Counter[tuple[UUID | None, str]] = Counter()

    def check_ready(self) -> None:
        """Memory is always ready."""

    def use(self, limits: Sequence[Limit]) -> None:
        for limit in limits:
            if self.used[limit.user_id, limit.kind] >= limit.most:
                raise LimitError(limit.reason, 700)
        self.used.update((limit.user_id, limit.kind) for limit in limits)


class FakeAuditStore:
    """Keeps the record in memory, or fails like a database that is down."""

    def __init__(self, problem: Exception | None = None) -> None:
        self.events: list[Event] = []
        self.problem = problem

    def check_ready(self) -> None:
        """Memory is always ready."""

    def write(self, user_id: UUID, action: Action, about: Sequence[str] = ()) -> None:
        if self.problem:
            raise self.problem
        self.events.append(Event(datetime.now(UTC), user_id, action.value, list(about)))

    def events_of(self, user_id: UUID) -> list[Event]:
        return [event for event in self.events if event.user_id == user_id]


def _as_stored(proposal: Proposal | None) -> dict[str, str] | None:
    return {**asdict(proposal), "id": str(proposal.id)} if proposal else None


class FakeTicketStore:
    """Keeps tickets in memory, or fails like a database that is down."""

    def __init__(self, problem: Exception | None = None) -> None:
        self.tickets: list[tuple[UUID, Ticket]] = []
        self.problem = problem

    def check_ready(self) -> None:
        """Memory is always ready."""

    def exists(self, owner: UUID, ticket_id: UUID) -> bool:
        return any(ticket.id == ticket_id for ticket in self.of_user(owner))

    def create(self, owner: UUID, ticket_id: UUID, title: str, description: str) -> Ticket:
        if self.problem:
            raise self.problem
        for its_owner, ticket in self.tickets:
            if ticket.id == ticket_id:
                if its_owner != owner:
                    raise UnknownTicketError
                if (ticket.title, ticket.description) != (title, description):
                    raise TicketAlreadySentError
                return ticket
        now = datetime.now(UTC)
        ticket = Ticket(ticket_id, len(self.tickets) + 1, title, description, now, None)
        self.tickets.append((owner, ticket))
        return ticket

    def of_user(self, owner: UUID) -> list[Ticket]:
        return [ticket for its_owner, ticket in reversed(self.tickets) if its_owner == owner]

    def open_tickets(self) -> list[OpenTicket]:
        names = {user.id: user for user in (ANNA, BEN, DANA)}
        return [
            OpenTicket(ticket, names[owner].name, names[owner].email)
            for owner, ticket in self.tickets
            if not ticket.closed_at
        ]

    def close(self, ticket_id: UUID, closed_by: UUID) -> None:
        for place, (owner, ticket) in enumerate(self.tickets):
            if ticket.id == ticket_id and not ticket.closed_at:
                self.tickets[place] = (owner, replace(ticket, closed_at=datetime.now(UTC)))
                return
        raise UnknownTicketError


def make_service(
    chunks: list[Chunk],
    answer: str | Exception | ChatModel = "On Fridays [1]",
    store: FakeChunkStore | None = None,
    jobs: FakeJobStore | None = None,
    sessions: FakeSessionStore | None = None,
    usage: FakeUsageStore | None = None,
    audit: FakeAuditStore | None = None,
    tickets: FakeTicketStore | None = None,
    **settings: Any,
) -> QuestionService:
    """A service with fake parts. Only the settings are real."""
    options = Settings(embedding_model_name="test-model", **settings)
    ready = filled_store(chunks) if store is None else store
    model = FakeChatModel(answer) if isinstance(answer, str | Exception) else answer
    conversations = FakeConversationStore(ready)
    open_jobs = jobs or FakeJobStore()
    open_sessions = sessions or FakeSessionStore()
    open_usage = usage or FakeUsageStore()
    open_audit = audit or FakeAuditStore()
    open_tickets = tickets or FakeTicketStore()
    return QuestionService(
        options,
        lambda: nullcontext(ready),
        lambda: nullcontext(conversations),
        lambda: nullcontext(open_jobs),
        lambda: nullcontext(open_sessions),
        lambda: nullcontext(open_usage),
        lambda: nullcontext(open_audit),
        lambda: nullcontext(open_tickets),
        FakeEmbeddingModel(),
        None,
        model,
    )


def visit(service: QuestionService, session: str = "anna") -> TestClient:
    """A visitor who is signed in, and uses our own page.

    They get the reply that a real one would get, also after a mistake in our code.
    """
    address = "http://127.0.0.1"
    return TestClient(
        create_app(service, Settings(), address),
        base_url=address,
        headers=OWN_PAGE,
        cookies={"handbook": session},
        raise_server_exceptions=False,
        follow_redirects=False,
    )


class SlowModel(ModelWithoutTools):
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
def running(service: QuestionService, name: str = "127.0.0.1", port: int = 0) -> Iterator[str]:
    """Run a real server, and stop it after the test. Port 0 means any free one."""
    with socket.socket() as place:
        if sys.platform != "win32":  # allow the same port again at once. Windows always does
            place.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        place.bind(("127.0.0.1", port))
        address = f"http://{name}:{place.getsockname()[1]}"
        app = create_app(service, Settings(), address)
        # On Windows, Python sometimes misses that a browser has cut a connection. Without a limit,
        # the server would then wait for it forever.
        web = uvicorn.Server(uvicorn.Config(app, log_config=None, timeout_graceful_shutdown=5))
        # "daemon": should it still not stop, then only this test fails, and the others go on.
        thread = threading.Thread(target=web.run, kwargs={"sockets": [place]}, daemon=True)
        thread.start()
        try:
            wait_until(lambda: web.started)
            yield address
        finally:
            web.should_exit = True
            thread.join(20)
            assert not thread.is_alive()


def wait_until(ready: Callable[[], bool]) -> None:
    end = time.monotonic() + 20
    while not ready():
        assert time.monotonic() < end, "This took too long."
        time.sleep(0.02)
