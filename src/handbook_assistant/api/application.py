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
from fastapi import Depends, FastAPI, Request, Response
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
    DocumentOut,
    DocumentsOut,
    FolderOut,
    PageOut,
    PersonalDataOut,
    PrivacyOut,
    ProblemOut,
    QuestionIn,
    QuestionOut,
    StatusOut,
    UserOut,
)
from handbook_assistant.api.service import QuestionService
from handbook_assistant.audit_store import Action
from handbook_assistant.documents import READERS
from handbook_assistant.job_store import Job
from handbook_assistant.settings import THIS_COMPUTER, Settings

UNAVAILABLE: dict[int | str, dict[str, Any]] = {
    503: {"model": ProblemOut, "description": "Too busy, or a model or the database is down"}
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

NOT_ALLOWED: dict[int | str, dict[str, Any]] = {
    403: {"model": ProblemOut, "description": "This person may not change the documents"}
}

UNKNOWN_DOCUMENT: dict[int | str, dict[str, Any]] = {
    404: {"model": ProblemOut, "description": "There is no such document"}
}
REFUSED_DOCUMENT: dict[int | str, dict[str, Any]] = {
    409: {"model": ProblemOut, "description": "Another document has almost the same name"},
    413: {"model": ProblemOut, "description": "The document is too large"},
    422: {"model": ProblemOut, "description": "The document is empty, or we cannot use its name"},
}


# The most bytes of a request, except for documents. A question of 1,000 letters is much smaller.
MOST_BYTES = 20_000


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
    )
    # A request passes these from the bottom to the top: first the name of our server, then the
    # cookie of a login in progress, then the guard.
    app.add_middleware(Guard, find_user=service.find_user, public_url=public_url)
    add_login(app, service, settings, public_url, login_transport)
    # Accept only our own names. This stops a trick where a web page pretends that its name belongs
    # to our server.
    allowed = [urlsplit(public_url).hostname or "", *THIS_COMPUTER]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed)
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
        """Answer a question. The reply comes when everything is ready."""
        understood = service.understand(user, asked.conversation_id, asked.question)
        matches = service.search(user, understood.question)
        answer = service.answer(understood.question, matches, typed=asked.question)
        service.remember(user, asked.conversation_id, asked.question, understood, matches, answer)
        return AnswerOut.from_answer(understood.question, answer)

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
            matches = service.search(user, question)
            pages = [
                PageOut.from_source(Source(number, match.chunk))
                for number, match in enumerate(matches, 1)
            ]
            yield ServerSentEvent(event="pages", data=pages)
            # We do not send the words while the model writes them. We only know at the end if the
            # answer passes our check, and nobody can forget what they have already read.
            answer = service.answer(question, matches, typed=asked.question)
            # Before we send it: a person who left while the model was writing finds the answer
            # when they come back.
            service.remember(
                user, asked.conversation_id, asked.question, understood, matches, answer
            )
            yield ServerSentEvent(event="answer", data=AnswerOut.from_answer(question, answer))
        except Exception as error:
            problem = describe(error).model_dump(mode="json", exclude_none=True)
            yield ServerSentEvent(event="problem", data=problem)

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
    def read_user(user: SignedIn, response: Response) -> UserOut:
        """Return who is signed in."""
        response.headers["Cache-Control"] = "no-store"
        return UserOut(id=user.id, name=user.name, email=user.email, may_edit=user.may_edit)

    @app.get("/api/v1/me/privacy", tags=["user"], responses=UNAVAILABLE)
    def read_privacy(user: SignedIn, response: Response) -> PrivacyOut:
        """Say what we keep about this person, and for how long."""
        response.headers["Cache-Control"] = "no-store"
        with service.conversations() as store:
            return PrivacyOut.from_settings(settings, store.count(user.id))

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
