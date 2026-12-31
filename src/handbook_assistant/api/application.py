"""The addresses of the web API, and what happens at each one.

The functions that wait for a model or the database are ordinary ones, without "async". FastAPI
runs each in its own thread, so a slow model never stops the others.
"""

import sys
from collections.abc import Iterator
from functools import partial
from importlib.metadata import version
from typing import Annotated, Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx2
from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.concurrency import contextmanager_in_threadpool, run_in_threadpool
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from handbook_assistant.answer_check import Source
from handbook_assistant.api.guard import PUBLIC, Editor, Guard, SignedIn
from handbook_assistant.api.login import add_login
from handbook_assistant.api.pages import add_pages
from handbook_assistant.api.problems import PROBLEM_TYPE, add_problem_handlers, describe
from handbook_assistant.api.schemas import (
    AnswerOut,
    ConversationOut,
    DecisionIn,
    DocumentOut,
    DocumentsOut,
    FolderOut,
    LeaveIn,
    LeaveListOut,
    LeaveOut,
    PageOut,
    PersonalDataOut,
    PrivacyOut,
    ProblemOut,
    QuestionIn,
    QuestionOut,
    RatingIn,
    SignedInOut,
    StatusOut,
    TicketIn,
    TicketOut,
    TicketsOut,
)
from handbook_assistant.api.service import QuestionService
from handbook_assistant.api.watch import Watch
from handbook_assistant.audit_store import Action
from handbook_assistant.documents import READERS
from handbook_assistant.job_store import Job
from handbook_assistant.settings import THIS_COMPUTER, Settings

UNAVAILABLE: dict[int | str, dict[str, Any]] = {
    503: {"model": ProblemOut, "description": "Too busy, or the database cannot be used"}
}
TOO_MANY: dict[int | str, dict[str, Any]] = {
    429: {
        "model": ProblemOut,
        "description": "This person, or everybody together, has reached a limit. Retry-After says "
        "after how many seconds to try again",
    }
}
WRONG_INPUT: dict[int | str, dict[str, Any]] = {
    422: {
        "model": ProblemOut,
        "description": "The question is missing, empty or too long, or the id of the "
        "conversation has the wrong form",
    }
}
UNKNOWN: dict[int | str, dict[str, Any]] = {
    404: {"model": ProblemOut, "description": "There is no such conversation"}
}
NO_ANSWER: dict[int | str, dict[str, Any]] = {
    404: {"model": ProblemOut, "description": "There is no such answer in a conversation of theirs"}
}
NOT_ALLOWED: dict[int | str, dict[str, Any]] = {
    403: {"model": ProblemOut, "description": "This person may not change the documents"}
}

NO_TICKET: dict[int | str, dict[str, Any]] = {
    404: {"model": ProblemOut, "description": "There is no such ticket, or there is no IT desk"}
}
ALREADY_SENT: dict[int | str, dict[str, Any]] = {
    409: {"model": ProblemOut, "description": "This ticket was already sent, with another text"}
}
HELP_DESK_ONLY: dict[int | str, dict[str, Any]] = {
    403: {"model": ProblemOut, "description": "This person does not handle tickets"}
}

NO_LEAVE: dict[int | str, dict[str, Any]] = {
    404: {"model": ProblemOut, "description": "There is no such request, or nobody approves leave"}
}
LEAVE_CONFLICT: dict[int | str, dict[str, Any]] = {
    409: {
        "model": ProblemOut,
        "description": "It was already sent with other days, or somebody has already decided",
    }
}
WRONG_LEAVE: dict[int | str, dict[str, Any]] = {
    422: {
        "model": ProblemOut,
        "description": "The days make no sense or are already taken, or the reason is missing",
    }
}
APPROVERS_ONLY: dict[int | str, dict[str, Any]] = {
    403: {"model": ProblemOut, "description": "Only a manager decides, and never about their own"}
}
UNKNOWN_DOCUMENT: dict[int | str, dict[str, Any]] = {
    404: {"model": ProblemOut, "description": "There is no such document"}
}
REFUSED_DOCUMENT: dict[int | str, dict[str, Any]] = {
    409: {"model": ProblemOut, "description": "Another document has almost the same name"},
    413: {"model": ProblemOut, "description": "The document is too large"},
    422: {"model": ProblemOut, "description": "The document is empty, or we cannot use its name"},
}

OnlyOwn = Annotated[
    bool,
    Query(description="Leave out what others have sent. Then nothing about it is in the record"),
]

# The most bytes of a request, except for documents. The longest is a ticket with 4,000 letters. As
# JSON, a letter can need 12 bytes.
MOST_BYTES = 60_000


def _schema(model: type[BaseModel]) -> dict[str, str]:
    """Point to the description of one of our shapes."""
    return {"$ref": f"#/components/schemas/{model.__name__}"}


def _event(name: str, content: dict[str, Any]) -> dict[str, Any]:
    """Describe one kind of event in the stream."""
    data = {"type": "string", "contentMediaType": "application/json", "contentSchema": content}
    return {"properties": {"event": {"const": name}, "data": data}, "required": ["event", "data"]}


# FastAPI cannot know which events we send, so we tell it. Then other programs can rely on them.
EVENTS: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "How we understood the question, the closest pages, and then the answer. "
        "Or a problem, at any point",
        "content": {
            EventSourceResponse.media_type: {
                "itemSchema": {
                    "oneOf": [
                        _event("question", _schema(QuestionOut)),
                        _event("pages", {"type": "array", "items": _schema(PageOut)}),
                        _event("answer", _schema(AnswerOut)),
                        _event("problem", _schema(ProblemOut)),
                    ]
                }
            }
        },
    }
}


def create_app(
    service: QuestionService,
    settings: Settings,
    public_url: str,
    login_transport: httpx2.AsyncBaseTransport | None = None,
) -> FastAPI:
    """Connect the addresses with the service that does the work.

    People open the pages at public_url. Tests give a transport, to be the login service.
    """
    app = FastAPI(
        title="Handbook assistant",
        version=version("handbook-assistant"),
        description="Answers employees' questions from the company handbook, with sources.",
        max_body_size=MOST_BYTES,
        # FastAPI can also record what happens. But it writes down whole addresses and the texts of
        # errors, and both can say something about a person. We have watch.py instead.
        telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False},
    )
    # A request passes these from the bottom to the top: first it gets a number, then we check the
    # name of our server, then comes the cookie of a login in progress, then the guard.
    app.add_middleware(
        Guard,
        find_user=service.find_user,
        public_url=public_url,
        most_per_person=settings.requests_per_person_per_minute,
        most_per_address=settings.requests_per_address_per_minute,
    )
    add_login(app, service, settings, public_url, login_transport)
    # Accept only our own names. This stops a trick where a web page pretends that its name belongs
    # to our server.
    allowed = [urlsplit(public_url).hostname or "", *THIS_COMPUTER]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed)
    app.add_middleware(Watch)
    add_problem_handlers(app)
    add_pages(app)

    def take_place(user: SignedIn, asked: QuestionIn) -> Iterator[QuestionIn]:
        # The question comes through here, so that FastAPI checks it first. A wrong one takes no
        # place, and does not count.
        with service.place(user):
            # FastAPI continues below when the whole reply is sent, also if the person left.
            yield asked

    WithPlace = Annotated[QuestionIn, Depends(take_place)]

    @app.post(
        "/api/v1/answers",
        tags=["questions"],
        responses=UNAVAILABLE | TOO_MANY | UNKNOWN | WRONG_INPUT,
    )
    def ask(user: SignedIn, asked: WithPlace) -> AnswerOut:
        """Answer a question. The reply comes when everything is ready.

        When the person asks for a ticket, the outcome is `proposed`. Nothing has been created yet:
        show the ticket in `proposal` to the person, and send it to `/api/v1/tickets/{id}` only when
        they agree. In the same way, `leave` is for `/api/v1/leave/{id}`.

        When a model fails and we cannot give an honest answer, the outcome is `unavailable`, with
        the closest pages, if there are any. This is still useful, so the status is 200.
        `is_limited` says that only a part of the search worked.
        """
        understood = service.understand(user, asked.conversation_id, asked.question)
        found = service.search(user, understood)
        answer = service.answer(understood, found, asked.question)
        answer_id = service.remember(
            user, asked.conversation_id, asked.question, understood, found, answer
        )
        return AnswerOut.from_answer(understood.question, answer, answer_id)

    @app.post(
        "/api/v1/answers/stream",
        tags=["questions"],
        responses=EVENTS | UNAVAILABLE | TOO_MANY | WRONG_INPUT,
        response_class=EventSourceResponse,
    )
    def ask_and_follow(user: SignedIn, asked: WithPlace) -> Iterator[ServerSentEvent]:
        """Answer a question in steps, so that nobody waits in silence.

        First comes the event `question`: how we understood it. Then `pages` with the closest
        pages, and `answer` with the same content as the other address. If something fails on the
        way, the last event is `problem`. Ignore events that you do not know, because later
        versions may add some.
        """
        # The reply has already started, so an error can no longer change its status. It must
        # travel inside the reply.
        try:
            understood = service.understand(user, asked.conversation_id, asked.question)
            question = understood.question
            yield ServerSentEvent(event="question", data=QuestionOut(understood_as=question))
            found = service.search(user, understood)
            pages = [
                PageOut.from_source(Source(number, match.chunk))
                for number, match in enumerate(found.matches, 1)
            ]
            yield ServerSentEvent(event="pages", data=pages)
            # We do not send the words while the model writes them. We only know at the end if the
            # answer passes our check, and nobody can forget what they have already read.
            answer = service.answer(understood, found, asked.question)
            # Before we send it: a person who left while the model was writing finds the answer
            # when they come back.
            answer_id = service.remember(
                user, asked.conversation_id, asked.question, understood, found, answer
            )
            done = AnswerOut.from_answer(question, answer, answer_id)
            yield ServerSentEvent(event="answer", data=done)
        except Exception as error:
            problem = describe(error).model_dump(mode="json", exclude_none=True)
            yield ServerSentEvent(event="problem", data=problem)

    @app.put(
        "/api/v1/answers/{answer_id}/rating",
        tags=["questions"],
        status_code=204,
        responses=UNAVAILABLE | NO_ANSWER,
    )
    def rate_answer(user: SignedIn, answer_id: UUID, rating: RatingIn) -> None:
        """Say if an answer helped. A second rating of the same answer replaces the first.

        The people who look after the assistant can read the question and the answer of a rating
        that says "not helpful", and what we have understood from the conversation. Tell the person
        before you send it.
        """
        with service.conversations() as store:
            store.rate(user.id, answer_id, rating.to_rating())

    @app.delete(
        "/api/v1/answers/{answer_id}/rating",
        tags=["questions"],
        status_code=204,
        responses=UNAVAILABLE | NO_ANSWER,
    )
    def take_rating_back(user: SignedIn, answer_id: UUID) -> None:
        """Delete a rating. The answer stays."""
        with service.conversations() as store:
            store.rate(user.id, answer_id, None)

    @app.post(
        "/api/v1/conversations",
        tags=["conversations"],
        status_code=201,
        responses=UNAVAILABLE | TOO_MANY,
    )
    def start_conversation(user: SignedIn) -> ConversationOut:
        """Start a conversation. Send its `id` with each question that belongs to it."""
        service.count_conversation(user)
        with service.conversations() as store:
            return ConversationOut(id=store.create(user.id), exchanges=[])

    @app.get(
        "/api/v1/conversations/{conversation_id}",
        tags=["conversations"],
        responses=UNAVAILABLE | UNKNOWN,
    )
    def read_conversation(
        user: SignedIn, conversation_id: UUID, response: Response
    ) -> ConversationOut:
        """Return the questions and answers of a conversation.

        An answer is missing when the person may no longer read a folder that it came from.
        """
        response.headers["Cache-Control"] = "no-store"  # private, so no browser keeps a copy
        with service.conversations() as store:
            exchanges = store.exchanges(user.id, user.reader, conversation_id)
        return ConversationOut.from_stored(conversation_id, exchanges)

    @app.delete(
        "/api/v1/conversations/{conversation_id}",
        tags=["conversations"],
        status_code=204,
        responses=UNAVAILABLE | UNKNOWN,
    )
    def delete_conversation(user: SignedIn, conversation_id: UUID) -> None:
        """Delete a conversation for good."""
        with service.conversations() as store:
            store.delete(user.id, conversation_id)

    @app.get("/api/v1/me", tags=["user"])
    def read_user(user: SignedIn, response: Response) -> SignedInOut:
        """Return who is signed in, and what they may do."""
        response.headers["Cache-Control"] = "no-store"
        return SignedInOut(
            id=user.id,
            name=user.name,
            email=user.email,
            may_edit=user.may_edit,
            has_tickets=service.has_help_desk,
            is_help_desk=service.is_help_desk(user),
            has_leave=service.leave.is_open,
            approves_leave=service.leave.is_approver(user),
        )

    @app.get("/api/v1/me/privacy", tags=["user"], responses=UNAVAILABLE)
    def read_privacy(user: SignedIn, response: Response) -> PrivacyOut:
        """Say what we keep about this person, and for how long."""
        response.headers["Cache-Control"] = "no-store"
        has_tickets = service.keeps_tickets_of(user)
        has_leave = bool(service.leave.requests_of(user))
        with service.conversations() as store:
            count = store.count(user.id)
        return PrivacyOut.from_settings(settings, count, has_tickets, has_leave)

    @app.post("/api/v1/me/data", tags=["user"], responses=UNAVAILABLE | TOO_MANY)
    def download_data(user: SignedIn, response: Response) -> PersonalDataOut:
        """Return what this person has asked and done, as a file.

        It counts and is written down, so it is not a GET. Another web site could start
        one of those.
        """
        service.count_download(user)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Disposition"] = 'attachment; filename="my-handbook-data.json"'
        return PersonalDataOut.from_data(user, service.personal_data(user))

    @app.delete("/api/v1/me/conversations", tags=["user"], status_code=204, responses=UNAVAILABLE)
    def delete_all_conversations(user: SignedIn) -> None:
        """Delete all conversations of this person for good."""
        with service.conversations() as store:
            store.delete_all(user.id)

    @app.get("/api/v1/tickets", tags=["tickets"], responses=UNAVAILABLE | NO_TICKET)
    def list_tickets(user: SignedIn, response: Response, only_own: OnlyOwn = False) -> TicketsOut:
        """Return the tickets of this person. The IT desk also gets the open ones of everybody."""
        response.headers["Cache-Control"] = "no-store"
        return TicketsOut.from_stored(*service.read_tickets(user, only_own))

    @app.put(
        "/api/v1/tickets/{ticket_id}",
        tags=["tickets"],
        responses=UNAVAILABLE | TOO_MANY | NO_TICKET | ALREADY_SENT,
    )
    def create_ticket(user: SignedIn, ticket_id: UUID, ticket: TicketIn) -> TicketOut:
        """Send a ticket to the IT desk. Do this only when the person has checked it.

        Take the id of the proposal, or a new random one. If the reply is lost, send the same
        again: there will be only one ticket.
        """
        sent = service.send_ticket(user, ticket_id, ticket.title, ticket.description)
        return TicketOut.from_ticket(sent)

    @app.post(
        "/api/v1/tickets/{ticket_id}/close",
        tags=["tickets"],
        status_code=204,
        responses=UNAVAILABLE | HELP_DESK_ONLY | NO_TICKET,
    )
    def close_ticket(user: SignedIn, ticket_id: UUID) -> None:
        """Mark a ticket as done. Only the IT desk may do this."""
        service.close_ticket(user, ticket_id)

    @app.get("/api/v1/leave", tags=["leave"], responses=UNAVAILABLE | NO_LEAVE)
    def list_leave(user: SignedIn, response: Response, only_own: OnlyOwn = False) -> LeaveListOut:
        """Return this person's requests for leave. A manager also gets what waits for them."""
        response.headers["Cache-Control"] = "no-store"
        return LeaveListOut.from_stored(*service.leave.read(user, only_own))

    @app.put(
        "/api/v1/leave/{request_id}",
        tags=["leave"],
        responses=UNAVAILABLE | TOO_MANY | NO_LEAVE | LEAVE_CONFLICT | WRONG_LEAVE,
    )
    def request_leave(user: SignedIn, request_id: UUID, days: LeaveIn) -> LeaveOut:
        """Ask for leave. Do this only when the person has checked the days.

        Take the id of the proposal, or a new random one. If the reply is lost, send the same
        again: there will be only one request.
        """
        sent = service.leave.send(user, request_id, days.first_day, days.last_day)
        return LeaveOut.from_request(sent)

    @app.post(
        "/api/v1/leave/{request_id}/withdraw",
        tags=["leave"],
        status_code=204,
        responses=UNAVAILABLE | NO_LEAVE | LEAVE_CONFLICT,
    )
    def withdraw_leave(user: SignedIn, request_id: UUID) -> None:
        """Take back a request that nobody has decided about yet."""
        service.leave.withdraw(user, request_id)

    @app.post(
        "/api/v1/leave/{request_id}/decision",
        tags=["leave"],
        status_code=204,
        responses=UNAVAILABLE | NO_LEAVE | LEAVE_CONFLICT | WRONG_LEAVE | APPROVERS_ONLY,
    )
    def decide_leave(user: SignedIn, request_id: UUID, decision: DecisionIn) -> None:
        """Approve or decline the request of somebody else. Only a manager may do this."""
        service.leave.decide(user, request_id, decision.approved, decision.reason)

    @app.get("/api/v1/documents", tags=["documents"], responses=UNAVAILABLE)
    def list_documents(user: SignedIn, response: Response) -> DocumentsOut:
        """Return the documents that the person may read, and what the worker does with each."""
        response.headers["Cache-Control"] = "no-store"  # it changes all the time
        # Only those who can add a document need to know the groups.
        folders = service.library.folders(user.reader) if user.may_edit else {}
        return DocumentsOut(
            documents=[
                DocumentOut.from_library(name, job, in_search)
                for name, (job, in_search) in service.library.documents(user.reader).items()
            ],
            folders=[
                FolderOut(name=name, readers=list(readers)) for name, readers in folders.items()
            ],
            kinds=list(READERS),
            most_bytes=service.library.most_bytes,
            worker_running=service.library.is_worker_running(),
        )

    @app.put(
        "/api/v1/documents/{name:path}",
        tags=["documents"],
        status_code=202,
        dependencies=[Editor],
        max_body_size=sys.maxsize,  # "upload" counts the bytes itself, and explains the limit
        responses=UNAVAILABLE | TOO_MANY | NOT_ALLOWED | REFUSED_DOCUMENT,
        openapi_extra={
            "requestBody": {"required": True, "content": {"application/octet-stream": {}}}
        },
    )
    async def upload_document(user: SignedIn, name: str, request: Request) -> DocumentOut:
        """Add a document, or replace the one with the same name. Send the file as the body.

        The reply comes when we have the file. A worker prepares it later: follow it in the list
        of documents. When the reply is lost, simply send the file again.
        """
        # "async", because the file arrives in small parts over a long time. A thread for each
        # upload would soon leave none for the questions. Only the slow steps get one.
        await run_in_threadpool(service.count_upload, user)
        write_down = partial(service.record, user, Action.UPLOADED)
        receiving = service.library.receive(user.reader, name, write_down)
        async with contextmanager_in_threadpool(receiving) as upload:
            # Most programs say the size first. Then we can refuse before the file arrives.
            upload.check_size(int(request.headers.get("content-length", 0)))
            async for part in request.stream():
                await run_in_threadpool(upload.write, part)
        return DocumentOut.from_library(upload.name, Job(upload.name, "waiting"), upload.in_search)

    @app.delete(
        "/api/v1/documents/{name:path}",
        tags=["documents"],
        status_code=202,
        dependencies=[Editor],
        responses=UNAVAILABLE | NOT_ALLOWED | UNKNOWN_DOCUMENT,
    )
    def delete_document(user: SignedIn, name: str) -> None:
        """Delete a document. New answers no longer use it.

        It stays in the list until the worker has checked that nothing is left. Only if somebody
        was storing the document at this very moment, answers can use it until then.
        """
        service.library.delete(user.reader, name, partial(service.record, user, Action.DELETED))

    @app.get("/health/live", tags=["health"])
    async def live() -> StatusOut:
        """Say that the server runs. If this fails, it needs a restart."""
        # "async" needs no thread. So this still answers when all threads wait for a database.
        return StatusOut(status="alive")

    @app.get("/health/ready", tags=["health"], responses=UNAVAILABLE)
    def ready() -> StatusOut:
        """Say if we can search the handbook and keep conversations.

        If this fails, a restart does not help. We do not ask the models, because every
        request to a hosted one costs money.
        """
        service.check_ready()
        return StatusOut(status="ready")

    make_api = app.openapi
    app.openapi = lambda: _describe_problems(make_api())  # type: ignore[method-assign]
    return app


def _describe_problems(description: dict[str, Any]) -> dict[str, Any]:
    """Correct how the API describes its failures: they have their own type of content."""
    content = {PROBLEM_TYPE: {"schema": _schema(ProblemOut)}}
    for address, operations in description["paths"].items():
        for operation in operations.values():
            if address not in PUBLIC:
                operation["responses"]["401"] = {
                    "description": "Nobody is signed in, or the session has ended"
                }
            for status, reply in operation["responses"].items():
                if int(status) >= 400:
                    reply["content"] = content
    return description
