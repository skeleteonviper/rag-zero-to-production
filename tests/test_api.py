"""The web API, with fake models and a fake store. The last tests use a real web server."""

import json
import logging
import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from handbook_assistant import cli
from handbook_assistant.api import server
from handbook_assistant.api.application import create_app
from handbook_assistant.api.service import QuestionService
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DatabaseError, ModelError
from handbook_assistant.prompt import NOT_FOUND
from handbook_assistant.settings import Settings
from support import FakeChatModel, FakeChunkStore, FakeEmbeddingModel, filled_store

QUESTION = {"question": "When may dogs come?"}
ANSWERS = "/api/v1/answers"
STREAM = "/api/v1/answers/stream"


def make_service(
    chunks: list[Chunk],
    answer: str | Exception = "On Fridays [1]",
    store: FakeChunkStore | None = None,
    **settings: Any,
) -> QuestionService:
    """A service with fake parts. Only the settings are real."""
    options = Settings(embedding_model_name="test-model", **settings)
    ready = filled_store(chunks) if store is None else store
    return QuestionService(
        options, lambda: nullcontext(ready), FakeEmbeddingModel(), None, FakeChatModel(answer)
    )


def visit(service: QuestionService) -> TestClient:
    """A visitor who gets the reply that a real one would get, also after a mistake in our code."""
    return TestClient(
        create_app(service), base_url="http://127.0.0.1", raise_server_exceptions=False
    )


def read_events(text: str) -> list[tuple[str, Any]]:
    """Return the name and the content of every event in a stream."""
    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_an_answer_comes_with_its_pages(chunks: list[Chunk]) -> None:
    reply = visit(make_service(chunks)).post(ANSWERS, json=QUESTION)
    assert reply.status_code == 200
    answer = reply.json()
    (page,) = answer.pop("pages")
    assert answer == {
        "outcome": "answered",
        "text": "On Fridays [1]",
        "unknown_numbers": [],
        "names_missing_page": False,
    }
    assert page["number"] == 1
    assert page["title"] == "holidays.md > Pets"
    assert "Dogs" in page["text"]


def test_warnings_about_an_answer_are_passed_on(chunks: list[Chunk]) -> None:
    answer = visit(make_service(chunks, "On 99 days [1][9]")).post(ANSWERS, json=QUESTION).json()
    assert answer["unknown_numbers"] == ["99"]
    assert answer["names_missing_page"] is True


@pytest.mark.parametrize("address", [ANSWERS, STREAM])
def test_a_hidden_answer_is_never_sent(chunks: list[Chunk], address: str) -> None:
    text = f"Dogs may come every day [1]. {NOT_FOUND}"
    reply = visit(make_service(chunks, text)).post(address, json=QUESTION)
    assert "unconfirmed" in reply.text
    assert "every day" not in reply.text


def test_the_stream_shows_pages_first_and_then_the_answer(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks))
    reply = client.post(STREAM, json=QUESTION)
    assert reply.headers["content-type"].startswith("text/event-stream")
    (first, pages), (second, answer) = read_events(reply.text)
    assert (first, second) == ("pages", "answer")
    assert [page["number"] for page in pages] == [1, 2, 3]
    assert answer == client.post(ANSWERS, json=QUESTION).json()


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "question"),
        ({"question": "   "}, "question"),
        ({"question": "a" * 1001}, "question"),
        ({"question": "dogs\0"}, "question"),
        ({"question": 5}, "question"),
        ([], "body"),
    ],
)
@pytest.mark.parametrize("address", [ANSWERS, STREAM])
def test_wrong_input_is_explained(chunks: list[Chunk], address: str, body: Any, field: str) -> None:
    reply = visit(make_service(chunks)).post(address, json=body)
    assert reply.status_code == 422
    assert reply.headers["content-type"] == "application/problem+json"
    assert [error["field"] for error in reply.json()["errors"]] == [field]


@pytest.mark.parametrize("body", ['{"question": "secret', '{"question": "secret \\ud800"}'])
def test_broken_text_is_refused_and_not_repeated(chunks: list[Chunk], body: str) -> None:
    headers = {"Content-Type": "application/json"}
    reply = visit(make_service(chunks)).post(ANSWERS, content=body, headers=headers)
    assert reply.status_code == 422
    assert "secret" not in reply.text


FAILURES = [
    (ModelError("Check MODEL_API_KEY"), 503, "cannot write an answer"),
    (ZeroDivisionError("a private detail"), 500, "on our side"),
]


@pytest.mark.parametrize(("error", "status", "detail"), FAILURES)
def test_failures_are_explained_without_details(
    chunks: list[Chunk],
    caplog: pytest.LogCaptureFixture,
    error: Exception,
    status: int,
    detail: str,
) -> None:
    client = visit(make_service(chunks, error))
    reply = client.post(ANSWERS, json=QUESTION)
    problem = reply.json()
    assert (reply.status_code, problem["status"]) == (status, status)
    assert detail in problem["detail"]
    assert str(error) not in reply.text
    # A program can only know from this header that trying again makes sense.
    assert ("retry-after" in reply.headers) == (status == 503)

    # The stream has already started with status 200, so the same problem comes as an event.
    caplog.clear()
    reply = client.post(STREAM, json=QUESTION)
    assert [name for name, _ in read_events(reply.text)] == ["pages", "problem"]
    assert read_events(reply.text)[-1][1] == problem
    assert str(error) in caplog.text  # the people who run the server need the details


def test_the_description_says_what_is_really_sent(chunks: list[Chunk]) -> None:
    description = visit(make_service(chunks)).get("/openapi.json").json()
    shapes = description["components"]["schemas"]
    for address in (ANSWERS, STREAM):
        replies = description["paths"][address]["post"]["responses"]
        for status in ("422", "503"):
            assert list(replies[status]["content"]) == ["application/problem+json"]
    events = replies["200"]["content"]["text/event-stream"]["itemSchema"]["oneOf"]
    assert [event["properties"]["event"]["const"] for event in events] == [
        "pages",
        "answer",
        "problem",
    ]
    # Every shape that the description points to must really be in it.
    assert {"PageOut", "AnswerOut", "ProblemOut", "WrongInput"} <= set(shapes)


def test_unknown_addresses_get_the_same_kind_of_reply(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks))
    assert client.get("/nothing").json()["status"] == 404
    reply = client.get(ANSWERS)
    assert reply.json()["status"] == 405
    assert reply.headers["allow"] == "POST"


def test_other_names_for_this_computer_are_refused(chunks: list[Chunk]) -> None:
    reply = visit(make_service(chunks)).get("/health/live", headers={"Host": "evil.example"})
    assert reply.status_code == 400


def test_health_checks(chunks: list[Chunk], caplog: pytest.LogCaptureFixture) -> None:
    client = visit(make_service(chunks))
    assert client.get("/health/live").json() == {"status": "alive"}
    assert client.get("/health/ready").json() == {"status": "ready"}

    empty = visit(make_service([], store=FakeChunkStore()))
    assert empty.get("/health/live").status_code == 200  # a restart would not help
    reply = empty.get("/health/ready")
    assert reply.status_code == 503
    assert "ingest" not in reply.text
    assert "uv run handbook ingest" in caplog.text


def test_when_all_places_are_taken_others_can_try_again_later(chunks: list[Chunk]) -> None:
    service = make_service(chunks, questions_at_once=1)
    client = visit(service)
    with service.place():
        for address in (ANSWERS, STREAM):
            reply = client.post(address, json=QUESTION)
            assert reply.status_code == 503
            assert reply.headers["retry-after"] == "10"
        assert client.get("/health/ready").status_code == 200  # a busy server is healthy
    assert client.post(STREAM, json=QUESTION).status_code == 200
    assert client.post(ANSWERS, json=QUESTION).status_code == 200


def test_a_failed_question_gives_its_place_back(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks, ModelError("down"), questions_at_once=1))
    details = [client.post(ANSWERS, json=QUESTION).json()["detail"] for _ in range(2)]
    assert details[0] == details[1]  # and not "many people are asking"


def test_no_connection_is_needed_while_the_model_writes(chunks: list[Chunk]) -> None:
    store = filled_store(chunks)
    borrowed = threading.Event()

    @contextmanager
    def borrow_store() -> Iterator[FakeChunkStore]:
        borrowed.set()
        yield store
        borrowed.clear()

    class WatchingModel:
        def reply(self, prompt: str) -> str:
            assert not borrowed.is_set()
            return "On Fridays [1]"

    settings = Settings(embedding_model_name="test-model")
    service = QuestionService(settings, borrow_store, FakeEmbeddingModel(), None, WatchingModel())
    assert visit(service).post(ANSWERS, json=QUESTION).status_code == 200


# --- With a real web server ---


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


def test_pages_arrive_early_and_a_person_who_leaves_frees_the_place(chunks: list[Chunk]) -> None:
    model = SlowModel()
    store = filled_store(chunks)
    service = QuestionService(
        Settings(embedding_model_name="test-model", questions_at_once=1),
        lambda: nullcontext(store),
        FakeEmbeddingModel(),
        None,
        model,
    )
    with running(service) as address, httpx.Client(base_url=address, timeout=20) as client:
        with client.stream("POST", STREAM, json=QUESTION) as reply:
            assert next(reply.iter_lines()) == "event: pages"  # the model has not finished
            assert model.started.wait(20)
            assert client.post(ANSWERS, json=QUESTION).status_code == 503
            assert client.get("/health/live").status_code == 200  # others are not blocked
        # The person has left. The model still finishes this answer, and then the place is free.
        assert client.post(ANSWERS, json=QUESTION).status_code == 503
        model.may_finish.set()
        wait_until(lambda: client.post(ANSWERS, json=QUESTION).status_code == 200)


# --- The command ---


@pytest.mark.parametrize("port", ["0", "99999", "web"])
def test_a_wrong_port_is_explained(port: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["serve", "--port", port])
    assert "from 1 to 65535" in capsys.readouterr().err


@pytest.mark.parametrize("problem", [None, DatabaseError("The database sleeps.")])
def test_serve_starts_on_this_computer_only(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    chunks: list[Chunk],
    problem: DatabaseError | None,
) -> None:
    service = make_service(chunks)

    def check_ready() -> None:
        if problem:
            raise problem

    started: dict[str, Any] = {}
    monkeypatch.setattr(service, "check_ready", check_ready)
    monkeypatch.setattr(server, "open_service", lambda settings: nullcontext(service))
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: started.update(options))
    monkeypatch.setattr(logging, "basicConfig", lambda **options: None)  # keep pytest's own log
    assert cli.main(["serve", "--port", "8123"]) == 0
    assert (started["host"], started["port"]) == ("127.0.0.1", 8123)
    # Without the database, the server starts anyway, and says what is missing.
    assert ("The database sleeps." in caplog.text) == bool(problem)
