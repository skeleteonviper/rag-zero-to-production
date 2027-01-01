"""What all requests share: connections to the database and the models, and a limit on work.

Opening these takes seconds, so the server does it once. Each request then borrows what it needs.
"""

import logging
import threading
from collections import Counter
from collections.abc import Callable, Collection, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from handbook_assistant.access import folder_of
from handbook_assistant.answer_check import Answer, LeaveProposal, Outcome, Proposal
from handbook_assistant.api.leave_desk import LeaveDesk
from handbook_assistant.assistant import only_pages, write_answer
from handbook_assistant.audit_store import (
    ABOUT_DOCUMENTS,
    Action,
    AuditStore,
    Event,
    borrow_audit_store,
)
from handbook_assistant.backup_store import find_last_backup
from handbook_assistant.cache import Cache, CachedEmbeddingModel
from handbook_assistant.chat_model import ChatModel, create_chat_model
from handbook_assistant.chunk_store import ChunkStore, borrow_chunk_store
from handbook_assistant.conversation_store import (
    ConversationStore,
    DatedExchange,
    StoredExchange,
    borrow_conversation_store,
)
from handbook_assistant.database import open_pool
from handbook_assistant.document_library import DocumentLibrary
from handbook_assistant.embedding_model import EmbeddingModel, create_embedding_model
from handbook_assistant.errors import (
    BusyError,
    DatabaseError,
    HelpDeskOnlyError,
    LimitError,
    ModelError,
    NoHelpDeskError,
    UnknownConversationError,
)
from handbook_assistant.follow_up import EXCHANGES_TO_READ, Exchange, complete_question
from handbook_assistant.job_store import JobStore, borrow_job_store
from handbook_assistant.leave_proposal import show_leave
from handbook_assistant.leave_store import LeaveRequest, LeaveStore, borrow_leave_store
from handbook_assistant.model_service import open_client
from handbook_assistant.monitoring import ANSWERS, PROBLEMS, step
from handbook_assistant.prompt import one_line
from handbook_assistant.reranker import Reranker, create_reranker
from handbook_assistant.search import HandbookSearch, Match, SearchResult, check_searchable
from handbook_assistant.session_store import Person, SessionStore, User, borrow_session_store
from handbook_assistant.settings import Settings, split_names
from handbook_assistant.ticket_proposal import MESSAGES_TO_READ, propose_ticket, show_proposal
from handbook_assistant.ticket_store import OpenTicket, Ticket, TicketStore, borrow_ticket_store
from handbook_assistant.usage_store import DAY, HOUR, Limit, UsageStore, borrow_usage_store

log = logging.getLogger(__name__)

# A person with too many questions at once waits for one of their own, which takes a moment.
WAIT_FOR_OWN_QUESTION = 10

DOWNLOADS_PER_DAY = 10
TICKETS_PER_DAY = 20
LEAVE_REQUESTS_PER_DAY = 20

# In a download, instead of a name that the person may not see any more.
CLOSED_DOCUMENT = "a document that you may no longer read"


@dataclass(frozen=True)
class Understood:
    """A question that makes sense alone."""

    question: str
    # The folders of the earlier answers that helped to complete it. Something from them may be in
    # the question now.
    folders: frozenset[str] = frozenset()
    # Or it was no question, but a request for a ticket or for leave. Then it waits for the person.
    proposal: Proposal | None = None
    leave: LeaveProposal | None = None
    # The answer model has failed already, so there is no use in asking it again for the answer.
    has_failed: bool = False


@dataclass(frozen=True)
class PersonalData:
    """What we know about a person, besides their name and their address."""

    exchanges: list[DatedExchange]
    left_out: int  # answers from folders that this person may no longer read
    events: list[Event]
    tickets: list[Ticket]
    leave: list[LeaveRequest]


class QuestionService:
    """Answers questions from many requests at once. Tests build one with fake parts."""

    def __init__(
        self,
        settings: Settings,
        borrow_store: Callable[[], AbstractContextManager[ChunkStore]],
        borrow_conversations: Callable[[], AbstractContextManager[ConversationStore]],
        borrow_jobs: Callable[[], AbstractContextManager[JobStore]],
        borrow_sessions: Callable[[], AbstractContextManager[SessionStore]],
        borrow_usage: Callable[[], AbstractContextManager[UsageStore]],
        borrow_audit: Callable[[], AbstractContextManager[AuditStore]],
        borrow_tickets: Callable[[], AbstractContextManager[TicketStore]],
        borrow_leave: Callable[[], AbstractContextManager[LeaveStore]],
        find_last_backup: Callable[[], datetime | None],
        embedding_model: EmbeddingModel,
        reranker: Reranker | None,
        chat_model: ChatModel,
    ) -> None:
        self._settings = settings
        self._borrow_store = borrow_store
        self._borrow_conversations = borrow_conversations
        self._borrow_sessions = borrow_sessions
        self._borrow_usage = borrow_usage
        self._borrow_audit = borrow_audit
        self._borrow_tickets = borrow_tickets
        self.find_last_backup = find_last_backup
        self._help_desk = split_names(settings.login_help_desk)
        self._ticket_words = split_names(settings.ticket_words)
        self.library = DocumentLibrary(settings, borrow_store, borrow_jobs)
        self.leave = LeaveDesk(
            settings, borrow_leave, chat_model, self._count_leave_request, self.record
        )
        self._embedding_model = CachedEmbeddingModel(embedding_model, settings.answer_cache_minutes)
        self._reranker = reranker
        self._chat_model = chat_model
        self._answers = Cache[str]("answer", settings.answer_cache_minutes)
        self._free_places = threading.BoundedSemaphore(settings.questions_at_once)
        self._asking: Counter[UUID] = Counter()  # how many questions each person has right now
        self._one_change = threading.Lock()

    @contextmanager
    def place(self, user: User) -> Iterator[None]:
        """Take one of the places for a question, or refuse at once.

        Without this limit, a hundred questions would wait for the same model, and nobody would
        get an answer in time. And one person alone must not take all the places.
        """
        with self._own_place(user), self._shared_place():
            # Only now, so that a refused question does not count.
            self.count_question(user)
            yield

    @contextmanager
    def _own_place(self, user: User) -> Iterator[None]:
        with self._one_change:
            if self._asking[user.id] >= self._settings.questions_per_person_at_once:
                raise LimitError(
                    "Your earlier questions are still being answered.", WAIT_FOR_OWN_QUESTION
                )
            self._asking[user.id] += 1
        try:
            yield
        finally:
            with self._one_change:
                self._asking[user.id] -= 1
                if not self._asking[user.id]:
                    del self._asking[user.id]  # or the list would grow with every new person

    @contextmanager
    def _shared_place(self) -> Iterator[None]:
        if not self._free_places.acquire(blocking=False):
            raise BusyError("All places are taken. Raise QUESTIONS_AT_ONCE if the model allows it.")
        try:
            yield
        finally:
            self._free_places.release()

    def count_question(self, user: User) -> None:
        """Count a question. Raise LimitError when this person, or everybody, has asked enough."""
        settings = self._settings
        hour, day = settings.questions_per_person_per_hour, settings.questions_per_person_per_day
        asked = "You have asked {} questions in {}, and more are not possible."
        limits = [
            Limit("question", user.id, hour, HOUR, asked.format(hour, "an hour")),
            Limit("question in a day", user.id, day, DAY, asked.format(day, "a day")),
        ]
        if settings.questions_per_day:
            reason = "Today, the assistant has answered as many questions as it may."
            limits.append(Limit("question in a day", None, settings.questions_per_day, DAY, reason))
        self._count(limits)

    def count_conversation(self, user: User) -> None:
        """Count a new conversation. One without a question has no use, so the limit is the same."""
        most = self._settings.questions_per_person_per_hour
        reason = f"You have started {most} conversations in an hour, and more are not possible."
        self._count([Limit("conversation", user.id, most, HOUR, reason)])

    def count_upload(self, user: User) -> None:
        """Count an upload, also one that fails later."""
        most = self._settings.uploads_per_person_per_hour
        reason = f"You have uploaded {most} documents in an hour, and more are not possible."
        self._count([Limit("upload", user.id, most, HOUR, reason)])

    def count_download(self, user: User) -> None:
        """Count a download of personal data. It can be large, so nobody needs many of them."""
        reason = f"You have downloaded your data {DOWNLOADS_PER_DAY} times in a day."
        self._count([Limit("download", user.id, DOWNLOADS_PER_DAY, DAY, reason)])

    def _count_ticket(self, user: User) -> None:
        """Count a new ticket. A person has to read each one."""
        reason = f"You have sent {TICKETS_PER_DAY} tickets in a day, and more are not possible."
        self._count([Limit("ticket", user.id, TICKETS_PER_DAY, DAY, reason)])

    def _count_leave_request(self, user: User) -> None:
        """Count a new request for leave. A manager has to read each one."""
        most = LEAVE_REQUESTS_PER_DAY
        reason = f"You can try to send {most} requests for leave in a day, and not more."
        self._count([Limit("leave request", user.id, most, DAY, reason)])

    def _count(self, limits: list[Limit]) -> None:
        with self._borrow_usage() as store:
            store.use(limits)

    def record(self, user: User, action: Action, *about: str) -> None:
        """Write down what a person does, before it happens.

        If we cannot write it down, this raises an error, and then it does not happen.
        """
        with self._borrow_audit() as audit:
            audit.write(user.id, action, about)

    def personal_data(self, user: User) -> PersonalData:
        """Return everything that belongs to a person."""
        self.record(user, Action.DOWNLOADED_DATA)
        with self._borrow_conversations() as conversations:
            exchanges, left_out = conversations.everything(user.id, user.reader)
        with self._borrow_audit() as audit:
            events = audit.events_of(user.id)
        with self._borrow_store() as handbook:
            readable = handbook.read_as(user.reader).rules().keys()
        with self._borrow_tickets() as store:
            tickets = store.of_user(user.id)
        leave = self.leave.requests_of(user)
        seen = [_as_seen_today(event, readable) for event in events]
        return PersonalData(exchanges, left_out, seen, tickets, leave)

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

    @property
    def has_help_desk(self) -> bool:
        """Is there somebody who handles tickets?"""
        return bool(self._help_desk)

    def is_help_desk(self, user: User) -> bool:
        """Does this person handle the tickets of others?"""
        return bool(self._help_desk & user.reader.groups)

    def read_tickets(self, user: User, only_own: bool) -> tuple[list[Ticket], list[OpenTicket]]:
        """Return the tickets of this person. The IT desk also gets the open ones of everybody."""
        with self._tickets() as store:
            own = store.of_user(user.id)
            to_do = store.open_tickets() if self.is_help_desk(user) and not only_own else []
        if to_do:
            self.record(user, Action.SAW_TICKETS)
        return own, to_do

    def send_ticket(self, user: User, ticket_id: UUID, title: str, description: str) -> Ticket:
        """Create a ticket. Sending the same one again is possible at any time, and does not count.

        A person whose connection broke must be able to find out that their ticket has arrived.
        """
        with self._tickets() as store:
            is_new = not store.exists(user.id, ticket_id)
        if is_new:
            self._count_ticket(user)
        with self._tickets() as store:
            return store.create(user.id, ticket_id, title, description)

    def close_ticket(self, user: User, ticket_id: UUID) -> None:
        """Mark a ticket as done. Only the IT desk may do this."""
        if not self.is_help_desk(user):
            raise HelpDeskOnlyError(f"User {user.id} does not handle tickets.")
        with self._tickets() as store:
            store.close(ticket_id, user.id)

    def keeps_tickets_of(self, user: User) -> bool:
        """Are there tickets of this person, also from a time when there was still an IT desk?"""
        with self._borrow_tickets() as store:
            return bool(store.of_user(user.id))

    def _tickets(self) -> AbstractContextManager[TicketStore]:
        if not self.has_help_desk:
            raise NoHelpDeskError("LOGIN_HELP_DESK is empty.")
        return self._borrow_tickets()

    def _prepare(self, user: User, conversation_id: UUID | None, message: str) -> Understood | None:
        """Prepare a ticket or a request for leave, if the person asks for one."""
        earlier: list[str] = []
        if conversation_id is not None:
            with self._borrow_conversations() as store:
                stored = store.exchanges(
                    user.id, user.reader, conversation_id, last=MESSAGES_TO_READ
                )
            # Only what the person has typed. "understood_as" may hold words from an answer, and so
            # from a document.
            earlier = [one.question for one in stored]
            # Somebody who sends the same again still wants it. With both in front of it, a small
            # model believes that it is done already, and says no.
            earlier = [one for one in earlier if one_line(one) != one_line(message)]
        # One after the other, each with its own short prompt. A message seldom has the words of
        # both, so the model is seldom asked twice. In most cases, it is not asked at all.
        if self.has_help_desk:
            ticket = propose_ticket(self._chat_model, self._ticket_words, message, earlier)
            if ticket:
                return Understood(message, proposal=ticket)
        if leave := self.leave.propose(message, earlier):
            return Understood(message, leave=leave)
        return None

    def understand(self, user: User, conversation_id: UUID | None, question: str) -> Understood:
        """Before step 2: prepare a ticket or a leave request, or complete a follow-up question.

        Somebody who asks for an action has no question, so there is nothing to complete.
        """
        try:
            with step("understand"):
                return self._understand(user, conversation_id, question)
        except ModelError as error:
            _report(error)
            return Understood(question, has_failed=True)

    def _understand(self, user: User, conversation_id: UUID | None, question: str) -> Understood:
        if prepared := self._prepare(user, conversation_id, question):
            return prepared
        if conversation_id is None:
            return Understood(question)
        with self._borrow_conversations() as store:
            stored = store.exchanges(user.id, user.reader, conversation_id, last=EXCHANGES_TO_READ)
        # The completed questions, because "And in Vienna?" would not help with the next one.
        earlier = [Exchange(one.understood_as, one.answer.text) for one in stored]
        completed = complete_question(self._chat_model, earlier, question)
        if completed == question:
            return Understood(question)
        return Understood(completed, frozenset().union(*(one.folders for one in stored)))

    def remember(
        self,
        user: User,
        conversation_id: UUID | None,
        typed: str,
        understood: Understood,
        found: SearchResult,
        answer: Answer,
    ) -> UUID | None:
        """At the end: keep the answer, if the question belongs to a conversation.

        Returns the id of the answer. Without one, nobody can rate it.
        """
        # "I cannot answer at the moment" is wrong tomorrow, and helps with no later question.
        if conversation_id is None or answer.outcome is Outcome.UNAVAILABLE:
            return None
        # All pieces that the model got, not only those that the answer names.
        folders = understood.folders | {match.folder for match in found.matches}
        exchange = StoredExchange(typed, understood.question, answer, folders)
        try:
            with self._borrow_conversations() as store:
                return store.add(user.id, conversation_id, exchange)
        except UnknownConversationError:
            pass  # deleted while the model still wrote, so there is nothing to keep
        except DatabaseError as error:
            # The person has waited for this answer, so they get it. It is only missing when they
            # load the page again.
            log.error("An answer could not be kept in its conversation: %s", error)
        return None

    def count_ratings(self) -> dict[str, int]:
        """Return how many answers were helpful in the last days, and how many were not."""
        with self._borrow_conversations() as store:
            return store.count_ratings()

    def search(self, user: User, understood: Understood) -> SearchResult:
        """Step 2: find the pieces that fit the question best, among those that they may read.

        For a ticket we search for its title, because "Please open a ticket for it" finds nothing.
        The person sees them, so we write down from which documents they are.
        """
        # We check the store each time, because somebody may store the handbook again while we are
        # running.
        with step("search"), self._borrow_store() as store:
            search = HandbookSearch(
                store, user.reader, self._embedding_model, self._reranker, self._settings
            )
            proposal = understood.proposal
            wanted = proposal.title if proposal else understood.question
            found = search.search_anyway(wanted, self._settings.search_limit)
        if found.matches:
            self.record(user, Action.SAW, *sorted({match.document for match in found.matches}))
        return found

    def answer(self, understood: Understood, found: SearchResult, typed: str) -> Answer:
        """Steps 3 and 4: let the model answer, then check it. What we have prepared needs none.

        If the model does not work, the person gets the pages that we found.

        This takes much longer than the search and needs no database. So the connection is
        already free again, and others can search in the meantime.
        """
        matches = found.matches
        if understood.proposal:
            answer = show_proposal(understood.proposal, [match.chunk for match in matches])
        elif understood.leave:
            answer = show_leave(understood.leave, [match.chunk for match in matches])
        elif understood.has_failed:
            answer = only_pages(matches)
        else:
            answer = self._write_answer(understood.question, matches, typed)
        if found.is_limited and answer.outcome is Outcome.NOT_FOUND:
            # "I could not find that in the handbook" would be wrong: we have not really looked.
            answer = only_pages(matches)
        answer = replace(answer, is_limited=found.is_limited)
        ANSWERS.labels(answer.outcome.value).inc()
        return answer

    def _write_answer(self, question: str, matches: list[Match], typed: str) -> Answer:
        try:
            return write_answer(self._chat_model, question, matches, typed, self._answers)
        except ModelError as error:
            _report(error)
            return only_pages(matches)

    def check_ready(self) -> None:
        """Raise an error when we could not do everything that needs the database."""
        with self._borrow_store() as handbook:
            check_searchable(handbook, self._settings)
        with self._borrow_conversations() as store:
            store.check_ready()
        with self._borrow_sessions() as sessions:
            sessions.check_ready()
        with self._borrow_usage() as usage:
            usage.check_ready()
        with self._borrow_audit() as audit:
            audit.check_ready()
        with self._borrow_tickets() as tickets:
            tickets.check_ready()
        self.leave.check_ready()
        self.library.check_ready()


def _report(error: ModelError) -> None:
    """Count it and write it down. The person gets pages and no error, but we must know."""
    PROBLEMS.labels("model").inc()
    log.error("The answer model failed, so a person gets only pages: %s", error)


def _as_seen_today(event: Event, readable: Collection[str]) -> Event:
    """Hide the names of documents in folders that the person may no longer read."""
    if event.action not in ABOUT_DOCUMENTS:
        return event
    about = [one if folder_of(one) in readable else CLOSED_DOCUMENT for one in event.about]
    return replace(event, about=about)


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
            lambda: borrow_usage_store(pool, settings),
            lambda: borrow_audit_store(pool, settings),
            lambda: borrow_ticket_store(pool, settings),
            lambda: borrow_leave_store(pool, settings),
            lambda: find_last_backup(pool, settings),
            create_embedding_model(settings, client),
            create_reranker(settings, client),
            create_chat_model(settings, client),
        )
        service.library.remove_leftovers()
        yield service
