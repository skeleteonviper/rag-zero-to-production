"""The addresses of the web API, and what happens at each one.

The functions that wait for a model or the database are ordinary ones, without "async". FastAPI
runs each in its own worker, so a slow model never stops the others.
"""

from collections.abc import Iterator
from importlib.metadata import version
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from handbook_assistant.answer_check import Source
from handbook_assistant.api.chat_page import add_chat_page
from handbook_assistant.api.problems import PROBLEM_TYPE, add_problem_handlers, describe
from handbook_assistant.api.schemas import AnswerOut, PageOut, ProblemOut, QuestionIn, StatusOut
from handbook_assistant.api.service import QuestionService

# Without a login (lesson 15), only this computer may use the API. This also stops a trick where
# a web page in your browser pretends that its own name belongs to this computer.
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

UNAVAILABLE: dict[int | str, dict[str, Any]] = {
    503: {"model": ProblemOut, "description": "Too busy, or a model or the database is down"}
}
WRONG_INPUT: dict[int | str, dict[str, Any]] = {
    422: {"model": ProblemOut, "description": "The question is missing, empty or too long"}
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
        "description": "First the closest pages, then the answer. Or a problem, at any point",
        "content": {
            EventSourceResponse.media_type: {
                "itemSchema": {
                    "oneOf": [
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
        responses=UNAVAILABLE | WRONG_INPUT,
    )
    def ask(asked: QuestionIn) -> AnswerOut:
        """Answer a question. The reply comes when everything is ready."""
        matches = service.search(asked.question)
        return AnswerOut.from_answer(service.answer(asked.question, matches))

    @app.post(
        "/api/v1/answers/stream",
        tags=["questions"],
        dependencies=[place],
        responses=EVENTS | UNAVAILABLE | WRONG_INPUT,
        response_class=EventSourceResponse,
    )
    def ask_and_follow(asked: QuestionIn) -> Iterator[ServerSentEvent]:
        """Answer a question in steps, so that nobody waits in silence.

        First comes the event `pages` with the closest pages. Then `answer`, with the same content
        as the other address. If something fails on the way, the last event is `problem`.
        """
        # The reply has already started, so an error can no longer change its status. It must
        # travel inside the reply.
        try:
            matches = service.search(asked.question)
            pages = [
                PageOut.from_source(Source(number, match.chunk))
                for number, match in enumerate(matches, 1)
            ]
            yield ServerSentEvent(event="pages", data=pages)
            # We do not send the words while the model writes them. We only know at the end if the
            # answer passes our check, and nobody can forget what they have already read.
            answer = service.answer(asked.question, matches)
            yield ServerSentEvent(event="answer", data=AnswerOut.from_answer(answer))
        except Exception as error:
            problem = describe(error).model_dump(mode="json", exclude_none=True)
            yield ServerSentEvent(event="problem", data=problem)

    @app.get("/health/live", tags=["health"])
    async def live() -> StatusOut:
        """Say that the server runs. If this fails, it needs a restart."""
        # "async" needs no worker. So this still answers when all workers wait for a database.
        return StatusOut(status="alive")

    @app.get("/health/ready", tags=["health"], responses=UNAVAILABLE)
    def ready() -> StatusOut:
        """Say if we can search the handbook. If this fails, a restart does not help.

        We do not ask the models, because every request to a hosted one costs money.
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
