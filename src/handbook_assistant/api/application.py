"""The addresses of the web API, and what happens at each one.

The functions that wait for a model or the database are ordinary ones, without "async". FastAPI
runs each in its own worker, so a slow model never stops the others.
"""

from collections.abc import Iterator
from importlib.metadata import version
from typing import Any
from uuid import UUID

from fastapi import Depends, FastAPI, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from handbook_assistant.answer_check import Source
from handbook_assistant.api.chat_page import add_chat_page
from handbook_assistant.api.problems import PROBLEM_TYPE, add_problem_handlers, describe
from handbook_assistant.api.schemas import (
    AnswerOut,
    ConversationOut,
    PageOut,
    ProblemOut,
    QuestionIn,
    QuestionOut,
    StatusOut,
)
from handbook_assistant.api.service import QuestionService
from handbook_assistant.conversation_store import StoredExchange

# Without a login (lesson 15), only this computer may use the API. This also stops a trick where
# a web page in your browser pretends that its own name belongs to this computer.
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

UNAVAILABLE: dict[int | str, dict[str, Any]] = {
    503: {"model": ProblemOut, "description": "Too busy, or a model or the database is down"}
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


def create_app(service: QuestionService) -> FastAPI:
    """Connect the addresses with the service that does the work."""
    app = FastAPI(
        title="Handbook assistant",
        version=version("handbook-assistant"),
        description="Answers employees' questions from the company handbook, with sources.",
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    add_problem_handlers(app)
    add_chat_page(app)

    def take_place() -> Iterator[None]:
        # FastAPI continues after "yield" when the whole reply is sent, also if the person left.
        with service.place():
            yield

    place = Depends(take_place)

    @app.post(
        "/api/v1/answers",
        tags=["questions"],
        dependencies=[place],
        responses=UNAVAILABLE | UNKNOWN | WRONG_INPUT,
    )
    def ask(asked: QuestionIn) -> AnswerOut:
        """Answer a question. The reply comes when everything is ready."""
        question = service.understand(asked.conversation_id, asked.question)
        answer = service.answer(question, service.search(question), typed=asked.question)
        service.remember(asked.conversation_id, StoredExchange(asked.question, question, answer))
        return AnswerOut.from_answer(question, answer)

    @app.post(
        "/api/v1/answers/stream",
        tags=["questions"],
        dependencies=[place],
        responses=EVENTS | UNAVAILABLE | WRONG_INPUT,
        response_class=EventSourceResponse,
    )
    def ask_and_follow(asked: QuestionIn) -> Iterator[ServerSentEvent]:
        """Answer a question in steps, so that nobody waits in silence.

        First comes the event `question`: how we understood it. Then `pages` with the closest
        pages, and `answer` with the same content as the other address. If something fails on the
        way, the last event is `problem`. Ignore events that you do not know, because later
        versions may add some.
        """
        # The reply has already started, so an error can no longer change its status. It must
        # travel inside the reply.
        try:
            question = service.understand(asked.conversation_id, asked.question)
            yield ServerSentEvent(event="question", data=QuestionOut(understood_as=question))
            matches = service.search(question)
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
                asked.conversation_id, StoredExchange(asked.question, question, answer)
            )
            yield ServerSentEvent(event="answer", data=AnswerOut.from_answer(question, answer))
        except Exception as error:
            problem = describe(error).model_dump(mode="json", exclude_none=True)
            yield ServerSentEvent(event="problem", data=problem)

    @app.post(
        "/api/v1/conversations", tags=["conversations"], status_code=201, responses=UNAVAILABLE
    )
    def start_conversation() -> ConversationOut:
        """Start a conversation. Send its `id` with each question that belongs to it."""
        with service.conversations() as store:
            return ConversationOut(id=store.create(), exchanges=[])

    @app.get(
        "/api/v1/conversations/{conversation_id}",
        tags=["conversations"],
        responses=UNAVAILABLE | UNKNOWN,
    )
    def read_conversation(conversation_id: UUID, response: Response) -> ConversationOut:
        """Return all questions and answers of a conversation."""
        response.headers["Cache-Control"] = "no-store"  # private, so no browser keeps a copy
        with service.conversations() as store:
            return ConversationOut.from_stored(conversation_id, store.exchanges(conversation_id))

    @app.delete(
        "/api/v1/conversations/{conversation_id}",
        tags=["conversations"],
        status_code=204,
        responses=UNAVAILABLE | UNKNOWN,
    )
    def delete_conversation(conversation_id: UUID) -> None:
        """Delete a conversation for good."""
        with service.conversations() as store:
            store.delete(conversation_id)

    @app.get("/health/live", tags=["health"])
    async def live() -> StatusOut:
        """Say that the server runs. If this fails, it needs a restart."""
        # "async" needs no worker. So this still answers when all workers wait for a database.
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
    for address in description["paths"].values():
        for operation in address.values():
            for status, reply in operation["responses"].items():
                if int(status) >= 400:
                    reply["content"] = content
    return description
