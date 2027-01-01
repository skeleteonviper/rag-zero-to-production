"""The web API, with fake models and a fake store. The last tests use a real web server."""

import logging
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
import uvicorn

from api_support import (
    ANNA,
    BEN,
    OWN_PAGE,
    FakeAuditStore,
    FakeConversationStore,
    FakeLeaveStore,
    FakeSessionStore,
    FakeTicketStore,
    FakeUsageStore,
    SlowModel,
    make_service,
    read_events,
    running,
    visit,
    wait_until,
)
from handbook_assistant import cli
from handbook_assistant.api import server
from handbook_assistant.api.service import QuestionService
from handbook_assistant.chat_model import Tool
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DatabaseError, LimitError
from handbook_assistant.prompt import NOT_FOUND
from handbook_assistant.settings import Settings
from support import (
    FakeChunkStore,
    FakeEmbeddingModel,
    FakeJobStore,
    ModelWithoutTools,
    filled_store,
)

QUESTION = {"question": "When may dogs come?"}
ANSWERS = "/api/v1/answers"
STREAM = "/api/v1/answers/stream"


def test_an_answer_comes_with_its_pages(chunks: list[Chunk]) -> None:
    reply = visit(make_service(chunks)).post(ANSWERS, json=QUESTION)
    assert reply.status_code == 200
    answer = reply.json()
    (page,) = answer.pop("pages")
    assert answer == {
        "id": None,  # it does not belong to a conversation
        "rating": None,
        "understood_as": "When may dogs come?",
        "outcome": "answered",
        "text": "On Fridays [1]",
        "unknown_numbers": [],
        "names_missing_page": False,
        "contacts": [],
        "is_limited": False,
        "proposal": None,
        "leave": None,
    }
    assert page["number"] == 1
    assert page["title"] == "holidays.md > Pets"
    assert "Dogs" in page["text"]


def test_warnings_about_an_answer_are_passed_on(chunks: list[Chunk]) -> None:
    answer = visit(make_service(chunks, "On 99 days [1][9]")).post(ANSWERS, json=QUESTION).json()
    assert answer["unknown_numbers"] == ["99"]
    assert answer["names_missing_page"] is True


def test_signs_that_nobody_sees_are_removed_from_a_question(chunks: list[Chunk]) -> None:
    question = {"question": " When may \u202edogs\U000e0041 come?\0"}
    answer = visit(make_service(chunks)).post(ANSWERS, json=question).json()
    assert answer["understood_as"] == "When may dogs come?"


def test_an_address_in_an_answer_is_named() -> None:
    chunks = [Chunk("dogs.md", "Dogs: see https://dogs.example.com/list")]
    service = make_service(chunks, "See https://dogs.example.com/list [1].")
    answer = visit(service).post(ANSWERS, json=QUESTION).json()
    assert answer["contacts"] == ["https://dogs.example.com/list"]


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
    names, (question, pages, answer) = zip(*read_events(reply.text), strict=True)
    assert names == ("question", "pages", "answer")
    assert question == {"understood_as": "When may dogs come?"}
    assert [page["number"] for page in pages] == [1, 2, 3]
    assert answer == client.post(ANSWERS, json=QUESTION).json()


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "question"),
        ({"question": "   "}, "question"),
        ({"question": "a" * 1001}, "question"),
        ({"question": "\u200b\0 "}, "question"),  # nothing that a person can see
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
    (DatabaseError("Check DATABASE_PASSWORD"), 503, "cannot be used"),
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
    assert [name for name, _ in read_events(reply.text)] == ["question", "pages", "problem"]
    last = read_events(reply.text)[-1][1]
    assert last["request"] == reply.headers["handbook-request"]  # each request has its own number
    assert last == problem | {"request": last["request"]}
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
        "question",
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
    with service.place(BEN):
        for address in (ANSWERS, STREAM):
            reply = client.post(address, json=QUESTION)
            assert reply.status_code == 503
            assert reply.headers["retry-after"] == "10"
        assert client.get("/health/ready").status_code == 200  # a busy server is healthy
    assert client.post(STREAM, json=QUESTION).status_code == 200
    assert client.post(ANSWERS, json=QUESTION).status_code == 200


def test_one_person_cannot_take_all_places(chunks: list[Chunk]) -> None:
    usage = FakeUsageStore()
    service = make_service(chunks, usage=usage, questions_per_person_at_once=1)
    with service.place(ANNA):
        reply = visit(service, "anna").post(STREAM, json=QUESTION)
        assert reply.status_code == 429
        assert reply.headers["retry-after"] == "10"
        assert "earlier questions" in reply.json()["detail"]
        assert visit(service, "ben").post(STREAM, json=QUESTION).status_code == 200
    assert visit(service, "anna").post(STREAM, json=QUESTION).status_code == 200
    # The refused question did not count: one at the start, and one at the end.
    assert usage.used[ANNA.id, "question"] == 2


def test_a_wrong_question_does_not_count(chunks: list[Chunk]) -> None:
    usage = FakeUsageStore()
    client = visit(make_service(chunks, usage=usage))
    assert client.post(ANSWERS, json={"question": " "}).status_code == 422
    assert usage.used.total() == 0


@pytest.mark.parametrize("address", [ANSWERS, STREAM])
def test_nobody_can_ask_without_end(chunks: list[Chunk], address: str) -> None:
    service = make_service(chunks, questions_per_person_per_hour=2)
    anna, ben = visit(service, "anna"), visit(service, "ben")
    assert [anna.post(address, json=QUESTION).status_code for _ in range(3)] == [200, 200, 429]
    reply = anna.post(address, json=QUESTION)
    assert reply.headers["retry-after"] == "700"
    assert reply.headers["content-type"] == "application/problem+json"
    assert "asked 2 questions in an hour" in reply.json()["detail"]
    assert "try again in 12 minutes" in reply.json()["detail"]
    assert ben.post(address, json=QUESTION).status_code == 200  # others are not affected


def test_one_person_cannot_use_up_the_day_of_everybody(chunks: list[Chunk]) -> None:
    service = make_service(chunks, questions_per_person_per_day=1, questions_per_day=2)
    anna, ben = visit(service, "anna"), visit(service, "ben")
    assert [anna.post(ANSWERS, json=QUESTION).status_code for _ in range(2)] == [200, 429]
    assert "1 questions in a day" in anna.post(ANSWERS, json=QUESTION).json()["detail"]
    assert ben.post(ANSWERS, json=QUESTION).status_code == 200


def test_everybody_together_has_a_limit_for_the_bill(chunks: list[Chunk]) -> None:
    usage = FakeUsageStore()
    service = make_service(chunks, usage=usage, questions_per_day=1)
    assert visit(service, "anna").post(ANSWERS, json=QUESTION).status_code == 200
    reply = visit(service, "ben").post(ANSWERS, json=QUESTION)
    assert reply.status_code == 429
    assert "Today" in reply.json()["detail"]
    assert usage.used[BEN.id, "question"] == 0

    free = visit(make_service(chunks, usage=usage, questions_per_day=0), "ben")
    assert free.post(ANSWERS, json=QUESTION).status_code == 200


def test_nobody_can_start_conversations_without_end(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks, questions_per_person_per_hour=2))
    codes = [client.post("/api/v1/conversations").status_code for _ in range(3)]
    assert codes == [201, 201, 429]


@pytest.mark.parametrize(
    ("seconds", "words"),
    [
        (5, "a minute"),
        (60, "a minute"),
        (61, "2 minutes"),
        (7000, "117 minutes"),
        (7201, "3 hours"),
    ],
)
def test_a_limit_says_how_long_to_wait(seconds: int, words: str) -> None:
    assert str(LimitError("Enough.", seconds)) == f"Enough. You can try again in {words}."


@pytest.mark.parametrize("says_size", [True, False])
def test_a_huge_request_is_refused_before_we_read_it(chunks: list[Chunk], says_size: bool) -> None:
    body = b'{"question": "' + b"a" * 70_000 + b'"}'
    parts = (body[start : start + 1000] for start in range(0, len(body), 1000))
    headers = {"Content-Type": "application/json"}
    client = visit(make_service(chunks))
    reply = client.post(ANSWERS, content=body if says_size else parts, headers=headers)
    assert reply.status_code == 413


def test_the_longest_question_in_any_language_fits(chunks: list[Chunk]) -> None:
    question = {"question": "\U0001f436" * 1000}  # as JSON, each dog has 12 letters
    assert visit(make_service(chunks)).post(ANSWERS, json=question).status_code == 200


def test_a_failed_question_gives_its_place_back(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks, ZeroDivisionError("down"), questions_at_once=1))
    details = [client.post(ANSWERS, json=QUESTION).json()["detail"] for _ in range(2)]
    assert details[0] == details[1]  # and not "many people are asking"


def test_no_connection_is_needed_while_the_model_writes(chunks: list[Chunk]) -> None:
    store = filled_store(chunks)
    borrowed = threading.Event()

    @contextmanager
    def lend[Store](own: Store) -> Iterator[Store]:
        assert not borrowed.is_set()  # two at once could wait for each other for ever
        borrowed.set()
        yield own
        borrowed.clear()

    class WatchingModel:
        def reply(self, prompt: str) -> str:
            assert not borrowed.is_set()
            return "On Fridays [1]"

        def use_tool(self, prompt: str, tool: Tool) -> dict[str, str] | None:
            assert not borrowed.is_set()
            return None

    settings = Settings(embedding_model_name="test-model")
    conversations = FakeConversationStore(store)
    service = QuestionService(
        settings,
        lambda: lend(store),
        lambda: lend(conversations),
        lambda: nullcontext(FakeJobStore()),
        lambda: lend(FakeSessionStore()),
        lambda: lend(FakeUsageStore()),
        lambda: lend(FakeAuditStore()),
        lambda: lend(FakeTicketStore()),
        lambda: lend(FakeLeaveStore()),
        lambda: None,
        FakeEmbeddingModel(),
        None,
        WatchingModel(),
    )
    client = visit(service)
    conversation = client.post("/api/v1/conversations").json()["id"]
    for question in (QUESTION["question"], "Please open a ticket for it."):
        body = {"question": question, "conversation_id": conversation}
        assert client.post(ANSWERS, json=body).status_code == 200
    ticket = {"title": "Mouse", "description": "Broken"}
    assert client.put(f"/api/v1/tickets/{uuid4()}", json=ticket).status_code == 200
    assert client.get("/api/v1/tickets").status_code == 200


# --- Conversations ---


class TalkingModel(ModelWithoutTools):
    """Completes a question when it is asked to, and answers all others."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def reply(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return "May dogs come in August?" if "CONVERSATION" in prompt else "On Fridays [1]"


CONVERSATIONS = "/api/v1/conversations"


@pytest.mark.parametrize("address", [ANSWERS, STREAM])
def test_a_follow_up_question_is_completed(chunks: list[Chunk], address: str) -> None:
    model = TalkingModel()
    client = visit(make_service(chunks, model))
    started = client.post(CONVERSATIONS)
    assert started.status_code == 201
    conversation = {"conversation_id": started.json()["id"]}

    client.post(address, json=QUESTION | conversation)
    assert len(model.prompts) == 1  # the first question has nothing before it
    reply = client.post(address, json={"question": "And in August?"} | conversation)
    answer = reply.json() if address == ANSWERS else read_events(reply.text)[-1][1]
    assert answer["understood_as"] == "May dogs come in August?"
    assert "Employee: When may dogs come?\nAssistant: On Fridays\n" in model.prompts[1]
    assert "QUESTION\nMay dogs come in August?" in model.prompts[2]

    # Everything is kept, and the next question builds on the completed one.
    kept = client.get(f"{CONVERSATIONS}/{started.json()['id']}")
    assert kept.headers["cache-control"] == "no-store"
    assert [one["question"] for one in kept.json()["exchanges"]] == [
        "When may dogs come?",
        "And in August?",
    ]
    assert kept.json()["exchanges"][-1]["answer"] == answer
    client.post(address, json={"question": "Why?"} | conversation)
    assert "Employee: May dogs come in August?" in model.prompts[3]


def test_a_number_that_the_model_added_to_the_question_is_not_trusted(
    chunks: list[Chunk],
) -> None:
    class InventingModel(ModelWithoutTools):
        def reply(self, prompt: str) -> str:
            if "CONVERSATION" in prompt:
                return "May 77 dogs come?"
            return "77 dogs may come [1]"

    client = visit(make_service(chunks, InventingModel()))
    conversation = {"conversation_id": client.post(CONVERSATIONS).json()["id"]}
    client.post(ANSWERS, json=QUESTION | conversation)
    for typed, unknown in (("And more?", ["77"]), ("And 77?", [])):
        answer = client.post(ANSWERS, json={"question": typed} | conversation).json()
        assert (answer["understood_as"], answer["unknown_numbers"]) == (
            "May 77 dogs come?",
            unknown,
        )


def test_an_answer_is_shown_even_if_it_cannot_be_kept(
    chunks: list[Chunk], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def fail(*_: object) -> None:
        raise DatabaseError("private address")

    client = visit(make_service(chunks))
    conversation = {"conversation_id": client.post(CONVERSATIONS).json()["id"]}
    monkeypatch.setattr(FakeConversationStore, "add", fail)
    reply = client.post(ANSWERS, json=QUESTION | conversation)
    assert reply.json()["text"] == "On Fridays [1]"
    assert "could not be kept in its conversation: private address" in caplog.text


def test_a_question_without_a_conversation_is_not_kept(chunks: list[Chunk]) -> None:
    service = make_service(chunks)
    visit(service).post(ANSWERS, json=QUESTION)
    with service.conversations() as store:
        assert isinstance(store, FakeConversationStore)
        assert store.conversations == {}


def test_a_failed_question_is_not_kept(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks, ZeroDivisionError("down")))
    address = f"{CONVERSATIONS}/{client.post(CONVERSATIONS).json()['id']}"
    client.post(ANSWERS, json=QUESTION | {"conversation_id": address.split("/")[-1]})
    assert client.get(address).json()["exchanges"] == []


def test_a_deleted_conversation_is_gone(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks))
    conversation_id = client.post(CONVERSATIONS).json()["id"]
    address = f"{CONVERSATIONS}/{conversation_id}"
    assert client.delete(address).status_code == 204
    asked = QUESTION | {"conversation_id": conversation_id}
    for reply in (client.get(address), client.delete(address), client.post(ANSWERS, json=asked)):
        assert reply.status_code == 404
        assert reply.json()["detail"] == "This conversation does not exist any more."
        assert "retry-after" not in reply.headers  # trying again would not help
    ((name, problem),) = read_events(client.post(STREAM, json=asked).text)
    assert (name, problem["status"]) == ("problem", 404)
    assert client.get(f"{CONVERSATIONS}/1").status_code == 422  # not an id at all


def test_deleting_while_the_model_writes_is_no_problem(chunks: list[Chunk]) -> None:
    class DeletingModel(ModelWithoutTools):
        def reply(self, prompt: str) -> str:
            assert client.delete(f"{CONVERSATIONS}/{conversation_id}").status_code == 204
            return "On Fridays [1]"

    client = visit(make_service(chunks, DeletingModel()))
    conversation_id = client.post(CONVERSATIONS).json()["id"]
    asked = QUESTION | {"conversation_id": conversation_id}
    assert client.post(ANSWERS, json=asked).json()["text"] == "On Fridays [1]"


# --- With a real web server ---


def test_pages_arrive_early_and_a_person_who_leaves_frees_the_place(chunks: list[Chunk]) -> None:
    model = SlowModel()
    service = make_service(chunks, model, questions_at_once=1)
    signed_in: Any = {"cookies": {"handbook": "anna"}, "headers": OWN_PAGE}
    with (
        running(service) as address,
        httpx.Client(base_url=address, timeout=20, **signed_in) as client,
    ):
        with client.stream("POST", STREAM, json=QUESTION) as reply:
            lines = reply.iter_lines()
            assert "event: pages" in lines  # the model has not finished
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
    monkeypatch.setenv("METRICS_PORT", "0")  # the real one may be in use by a server that runs
    assert cli.main(["serve", "--port", "8123"]) == 0
    assert (started["host"], started["port"]) == ("127.0.0.1", 8123)
    assert started["forwarded_allow_ips"] == "127.0.0.1"
    # Without the database, the server starts anyway, and says what is missing.
    assert ("The database sleeps." in caplog.text) == bool(problem)


def test_serve_in_a_container_listens_to_the_proxy(
    monkeypatch: pytest.MonkeyPatch, chunks: list[Chunk]
) -> None:
    service = make_service(chunks)
    started: dict[str, Any] = {}
    monkeypatch.setattr(service, "check_ready", lambda: None)
    monkeypatch.setattr(server, "open_service", lambda settings: nullcontext(service))
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: started.update(options))
    monkeypatch.setattr(logging, "basicConfig", lambda **options: None)  # keep pytest's own log
    monkeypatch.setenv("METRICS_PORT", "0")
    monkeypatch.setenv("SERVER_HOST", "0.0.0.0")  # noqa: S104
    monkeypatch.setenv("PROXY_ADDRESSES", "*")
    for name, value in {
        "PUBLIC_URL": "https://handbook.example.com",
        "LOGIN_ISSUER": "https://login.example.com",
        "LOGIN_CLIENT_ID": "us",
        "LOGIN_CLIENT_SECRET": "secret",
    }.items():
        monkeypatch.setenv(name, value)
    assert cli.main(["serve"]) == 0
    assert (started["host"], started["forwarded_allow_ips"]) == ("0.0.0.0", "*")  # noqa: S104
    # The proxy must close an unused connection first. Otherwise a question can get lost on one that
    # we close in the same moment.
    proxy = (Path(__file__).parents[1] / "deploy" / "proxy" / "Caddyfile").read_text("utf-8")
    seconds = re.search(r"^\s*keepalive (\d+)s$", proxy, re.MULTILINE)
    assert seconds
    assert started["timeout_keep_alive"] > int(seconds[1])
