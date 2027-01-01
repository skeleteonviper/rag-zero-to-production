"""Measurements, traces and the number of a request. They never say anything about a person."""

import logging
import re
import socket
import subprocess
import sys
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from itertools import product
from pathlib import Path
from typing import Any, get_args

import httpx
import pytest
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from prometheus_client import REGISTRY, generate_latest

from api_support import BEN, FakeSessionStore, make_service, visit
from handbook_assistant import monitoring
from handbook_assistant.answer_check import Outcome
from handbook_assistant.api import measurements
from handbook_assistant.api.measurements import show_measurements
from handbook_assistant.api.service import QuestionService
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import (
    DatabaseError,
    ModelError,
    ModelUnavailableError,
    NoConnectionError,
    SettingsError,
)
from handbook_assistant.logs import log_with_time
from handbook_assistant.settings import Settings
from support import FakeChunkStore, FakeJobStore

ANSWERS = "/api/v1/answers"
STREAM = "/api/v1/answers/stream"
QUESTION = {"question": "When may the secret dogs come?"}

_exporter = InMemorySpanExporter()


@pytest.fixture(scope="module", autouse=True)
def _keep_traces() -> None:
    monitoring._provider.add_span_processor(SimpleSpanProcessor(_exporter))


@pytest.fixture
def spans() -> InMemorySpanExporter:
    """The steps that this test makes."""
    _exporter.clear()
    return _exporter


@pytest.fixture
def free_port() -> int:
    with socket.socket() as place:
        place.bind(("127.0.0.1", 0))
        return int(place.getsockname()[1])


def value(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0


# --- The number of a request ---


def test_every_request_has_its_own_number(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks))
    # Also when we refuse it before any address, and when somebody wants to choose the number.
    chosen = "4bf92f3577b34da6a3ce929d0e0e4736"
    outside = {"traceparent": f"00-{chosen}-00f067aa0ba902b7-01"}
    replies = [
        client.get("/health/live"),
        client.get("/nothing"),
        client.get("/health/live", headers={"Host": "elsewhere.example"}),
        client.get("/health/live", headers=outside),
        visit(make_service(chunks), "nobody").get("/api/v1/me"),
    ]
    numbers = {reply.headers["handbook-request"] for reply in replies}
    assert len(numbers) == len(replies)
    assert {len(number) for number in numbers} == {32}
    assert chosen not in numbers


@pytest.mark.parametrize("address", [ANSWERS, STREAM])
def test_the_number_leads_from_the_person_to_the_log(
    chunks: list[Chunk], capsys: pytest.CaptureFixture[str], address: str
) -> None:
    log_with_time()
    reply = visit(make_service(chunks, DatabaseError("The database is gone"))).post(
        address, json=QUESTION
    )
    number = reply.headers["handbook-request"]
    assert f'"request":"{number}"' in reply.text.replace('": "', '":"')
    (line,) = [one for one in capsys.readouterr().err.splitlines() if "The database is gone" in one]
    assert f" ERROR {number} " in line


def test_a_line_outside_of_a_request_has_no_number(capsys: pytest.CaptureFixture[str]) -> None:
    log_with_time()
    logging.getLogger("handbook_assistant").info("The worker says something")
    assert " INFO - handbook_assistant: The worker" in capsys.readouterr().err


# --- Measurements ---


def test_requests_are_measured_by_pattern_and_never_by_address(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks))
    pattern = {"address": "/api/v1/conversations/{conversation_id}", "status": "404"}
    name = "handbook_request_seconds_count"
    before = value(name, method="GET", **pattern)
    client.get("/api/v1/conversations/00000000-0000-4000-8000-000000000001")
    assert value(name, method="GET", **pattern) == before + 1

    # What a stranger invents gets one common place. Otherwise they could fill our memory.
    odd = {"address": "other", "method": "other", "status": "405"}
    before = value(name, **odd) + value(name, **odd | {"status": "404"})
    client.request("BREW", "/coffee")
    client.request("STEAM", "/milk")
    assert value(name, **odd) + value(name, **odd | {"status": "404"}) == before + 2
    page = generate_latest().decode()
    for private in ("00000000-0000", "coffee", "BREW", "milk"):
        assert private not in page


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (ModelError("x"), "model"),
        (ModelUnavailableError("x"), "model"),
        (DatabaseError("x"), "storage"),
        (ZeroDivisionError("x"), "mistake"),
    ],
)
@pytest.mark.parametrize("address", [ANSWERS, STREAM])
def test_failures_are_counted_also_inside_a_stream(
    chunks: list[Chunk], address: str, error: Exception, kind: str
) -> None:
    before = value("handbook_problems_total", kind=kind)
    steps_before = value("handbook_failed_steps_total", step="answer")
    visit(make_service(chunks, error)).post(address, json=QUESTION)
    assert value("handbook_problems_total", kind=kind) == before + 1
    assert value("handbook_failed_steps_total", step="answer") == steps_before + 1


def test_limits_and_refusals_are_counted(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks, questions_per_person_per_hour=1))
    before = {kind: value("handbook_problems_total", kind=kind) for kind in ("limit", "refused")}
    for _ in range(2):
        client.post(ANSWERS, json=QUESTION)
    client.post(ANSWERS, json=QUESTION, headers={"Sec-Fetch-Site": "cross-site"})
    assert value("handbook_problems_total", kind="limit") == before["limit"] + 1
    assert value("handbook_problems_total", kind="refused") == before["refused"] + 1


def test_a_full_server_is_counted_as_busy(chunks: list[Chunk]) -> None:
    service = make_service(chunks, questions_at_once=1)
    before = value("handbook_problems_total", kind="busy")
    with service.place(BEN):
        assert visit(service).post(ANSWERS, json=QUESTION).status_code == 503
    assert value("handbook_problems_total", kind="busy") == before + 1


def test_a_reply_that_breaks_off_is_not_a_success(
    chunks: list[Chunk], spans: InMemorySpanExporter, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(error: Exception) -> None:
        raise RuntimeError("no words for it")

    # Even the explanation of a problem fails, in the middle of the stream.
    monkeypatch.setattr("handbook_assistant.api.application.describe", fail)
    labels = {"address": STREAM, "method": "POST"}
    broken, good = (
        value("handbook_request_seconds_count", status=status, **labels)
        for status in ("broken", "200")
    )
    visit(make_service(chunks, DatabaseError("x"))).post(STREAM, json=QUESTION)
    assert value("handbook_request_seconds_count", status="broken", **labels) == broken + 1
    assert value("handbook_request_seconds_count", status="200", **labels) == good
    # The trace knows the kind of the error, but not its text, which could repeat the question.
    (request,) = (one for one in spans.get_finished_spans() if one.name == f"POST {STREAM}")
    assert request.status.status_code is StatusCode.ERROR
    assert (request.status.description or "").isidentifier()  # one word, such as RuntimeError
    assert "no words for it" not in request.to_json()


def test_answers_are_counted_by_how_they_end(chunks: list[Chunk]) -> None:
    before = value("handbook_answers_total", outcome="answered")
    visit(make_service(chunks)).post(ANSWERS, json=QUESTION)
    assert value("handbook_answers_total", outcome="answered") == before + 1


# --- Traces ---


@pytest.mark.parametrize("address", [ANSWERS, STREAM])
def test_a_trace_shows_the_steps_of_a_question(
    chunks: list[Chunk], spans: InMemorySpanExporter, address: str
) -> None:
    reply = visit(make_service(chunks)).post(address, json=QUESTION)
    found = {span.name: span for span in spans.get_finished_spans()}
    request = found.pop(f"POST {address}")
    assert set(found) == {"understand", "search", "embedding", "database", "answer"}
    parents = {name: _parent(span) for name, span in found.items()}
    assert parents["search"] == parents["answer"] == _id(request)
    assert parents["embedding"] == parents["database"] == _id(found["search"])
    assert request.parent is None
    assert f"{_context(request).trace_id:032x}" == reply.headers["handbook-request"]


@pytest.mark.parametrize("error", [None, ValueError("secret dogs of Ben")])
def test_traces_and_measurements_say_nothing_about_a_person(
    chunks: list[Chunk], spans: InMemorySpanExporter, error: Exception | None
) -> None:
    client = visit(make_service(chunks, error or "On Fridays [1]"), "ben")
    conversation = client.post("/api/v1/conversations").json()["id"]
    client.post(ANSWERS, json=QUESTION | {"conversation_id": conversation})
    client.get("/api/v1/documents/secret-dogs.pdf?name=secret")
    everything = generate_latest().decode() + "".join(
        span.to_json() for span in spans.get_finished_spans()
    )
    for private in ("secret", "Fridays", "Ben", str(BEN.id), conversation, "a.md", "127.0.0.1"):
        assert private not in everything


def _context(span: ReadableSpan) -> Any:
    return span.get_span_context()


def _id(span: ReadableSpan) -> int:
    return int(_context(span).span_id)


def _parent(span: ReadableSpan) -> int:
    assert span.parent
    return span.parent.span_id


@pytest.fixture
def collector() -> Iterator[tuple[str, list[bytes]]]:
    """A program that receives traces, like Jaeger."""
    received: list[bytes] = []

    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            received.append(self.rfile.read(int(self.headers["content-length"])))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *arguments: object) -> None:
            """Be quiet."""

    with HTTPServer(("127.0.0.1", 0), Receiver) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        yield f"http://127.0.0.1:{server.server_port}/v1/traces", received
        server.shutdown()
        thread.join()


def test_traces_arrive_at_another_program(
    chunks: list[Chunk],
    collector: tuple[str, list[bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    address, received = collector
    # Its own provider, so that the other tests do not send anything there later.
    provider = TracerProvider()
    monkeypatch.setattr(monitoring, "_provider", provider)
    monkeypatch.setattr("handbook_assistant.api.watch.TRACER", provider.get_tracer("test"))
    monitoring.send_traces(address)
    visit(make_service(chunks)).get("/health/live")
    provider.shutdown()  # sends the rest
    assert any(b"GET /health/live" in one for one in received)


def test_everything_that_can_happen_begins_with_zero() -> None:
    # Prometheus compares two moments. If a counter first appears with 1, nobody sees the first one.
    # In a new process, because the other tests have already counted something here.
    page = subprocess.run(
        [
            sys.executable,
            "-c",
            "import handbook_assistant.monitoring, prometheus_client as p;"
            "print(p.generate_latest().decode())",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    wanted = [f'step_seconds_count{{step="{one}"}}' for one in get_args(monitoring.Step)]
    wanted += [f'failed_steps_total{{step="{one}"}}' for one in get_args(monitoring.Step)]
    wanted += [f'answers_total{{outcome="{one}"}}' for one in Outcome]
    wanted += [f'problems_total{{kind="{one}"}}' for one in ("mistake", "model", "storage")]
    wanted += [f'sign_ins_total{{result="{one}"}}' for one in ("ok", "failed", "unavailable")]
    models = ("model", "embedding_model", "reranker")
    wanted += [f'model_retries_total{{model="{one}"}}' for one in models]
    wanted += [f'model_paused{{model="{one}"}}' for one in models]
    pairs = product(("answer", "embedding"), ("hit", "miss"))
    wanted += [f'cache_total{{cache="{cache}",result="{one}"}}' for cache, one in pairs]
    assert [one for one in wanted if f"handbook_{one} 0.0" not in page] == []


def test_the_web_framework_records_nothing_by_itself(
    chunks: list[Chunk], monkeypatch: pytest.MonkeyPatch
) -> None:
    # FastAPI records whole addresses and errors as soon as the process has a common provider,
    # for example because somebody starts the server with an OpenTelemetry tool.
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr("opentelemetry.trace._TRACER_PROVIDER", provider)
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    visit(make_service(chunks)).get("/api/v1/documents?secret=1")
    assert exporter.get_finished_spans() == ()


@pytest.mark.parametrize("address", ["127.0.0.1:4318", "ftp://127.0.0.1", "http://"])
def test_a_wrong_address_for_traces_is_refused(address: str) -> None:
    with pytest.raises(ValueError, match="traces_url"):
        Settings(traces_url=address)


# --- The page with the measurements ---


def read_page(port: int) -> dict[str, float]:
    """Return what Prometheus would get."""
    lines = httpx.get(f"http://127.0.0.1:{port}/metrics").text.splitlines()
    return {
        line.rpartition(" ")[0]: float(line.rpartition(" ")[2])
        for line in lines
        if line.startswith("handbook_")
    }


def test_the_page_shows_the_state_of_the_assistant(
    chunks: list[Chunk], tmp_path: Path, free_port: int
) -> None:
    jobs = FakeJobStore()
    service = make_service(chunks, jobs=jobs)
    client = visit(service)
    settings = Settings(metrics_port=free_port, handbook_folder=tmp_path)
    with show_measurements(service, settings):
        page = read_page(free_port)
        assert page["handbook_ready"] == page["handbook_worker_running"] == 1
        assert page["handbook_oldest_job_seconds"] == 0
        assert 0 < page["handbook_disk_free_bytes"] < page["handbook_disk_bytes"]

        jobs.worker_running = False
        jobs.add("a.md", is_removal=False)
        conversation = client.post("/api/v1/conversations").json()["id"]
        answer = client.post(ANSWERS, json=QUESTION | {"conversation_id": conversation}).json()
        client.put(f"{ANSWERS}/{answer['id']}/rating", json={"is_helpful": True})
        page = read_page(free_port)
        assert page["handbook_worker_running"] == 0
        assert page['handbook_jobs{status="waiting"}'] == 1
        assert page['handbook_jobs{status="failed"}'] == 0
        assert page["handbook_oldest_job_seconds"] == 5
        assert page['handbook_rated_answers{rating="helpful"}'] == 1
        assert page['handbook_rated_answers{rating="unhelpful"}'] == 0

    # It ends with the server.
    with pytest.raises(httpx.ConnectError):
        read_page(free_port)
    assert "handbook_ready" not in generate_latest().decode()


@pytest.mark.parametrize(
    ("days", "last", "shown"),
    [
        (30, datetime(2027, 1, 1, tzinfo=UTC), 1798761600),
        (30, None, 0),  # there should be one, so this is a reason for an alert
        (0, None, None),  # nobody expects one
    ],
)
def test_the_page_shows_the_last_backup(
    chunks: list[Chunk], free_port: int, days: int, last: datetime | None, shown: float | None
) -> None:
    service = make_service(chunks, last_backup=last)
    with show_measurements(service, Settings(metrics_port=free_port, keep_backups_days=days)):
        page = read_page(free_port)
    assert page.get("handbook_last_backup_timestamp_seconds") == shown


def test_without_a_database_the_page_still_works(
    chunks: list[Chunk], tmp_path: Path, free_port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = make_service(chunks)

    def down(*arguments: object) -> None:
        raise NoConnectionError("down")

    def never() -> None:
        pytest.fail("waits for the database a second time")

    monkeypatch.setattr(service, "check_ready", down)
    monkeypatch.setattr(service.library, "backlog", never)
    missing = Settings(metrics_port=free_port, handbook_folder=tmp_path / "gone")
    with show_measurements(service, missing):
        page = read_page(free_port)
    assert page["handbook_ready"] == 0
    # A zero would look like "everything is done". Something unknown must be missing.
    assert not [name for name in page if name.startswith(("handbook_jobs", "handbook_disk"))]
    assert 'handbook_problems_total{kind="storage"}' in page


def test_a_database_that_goes_away_in_between(
    chunks: list[Chunk], free_port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = make_service(chunks)

    def down() -> None:
        raise DatabaseError("down")

    monkeypatch.setattr(service, "count_ratings", down)
    with show_measurements(service, Settings(metrics_port=free_port)):
        page = read_page(free_port)
    assert page["handbook_ready"] == 1
    assert "handbook_worker_running" not in page


def test_an_empty_handbook_does_not_hide_the_worker(free_port: int) -> None:
    service = make_service([], store=FakeChunkStore())
    with pytest.raises(DatabaseError, match="not in the database yet"):
        service.check_ready()
    with show_measurements(service, Settings(metrics_port=free_port)):
        page = read_page(free_port)
    assert (page["handbook_ready"], page["handbook_worker_running"]) == (0, 1)


def test_a_database_that_hangs_does_not_collect_more_and_more_looks(
    chunks: list[Chunk], free_port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = make_service(chunks)
    looks: list[int] = []
    asked, answered = threading.Event(), threading.Event()

    def hang() -> None:
        looks.append(1)
        asked.set()
        answered.wait(10)

    monkeypatch.setattr(service, "check_ready", hang)
    monkeypatch.setattr("handbook_assistant.api.measurements.WAIT_SECONDS", 0.1)
    with show_measurements(service, Settings(metrics_port=free_port)):
        first = threading.Thread(target=read_page, args=[free_port])
        first.start()
        assert asked.wait(5)
        assert read_page(free_port)["handbook_ready"] == 0
        answered.set()
        first.join()
        assert len(looks) == 1
        assert read_page(free_port)["handbook_ready"] == 1  # it is over


def test_the_start_does_not_wait_for_the_database(
    chunks: list[Chunk], free_port: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = make_service(chunks)
    asked: list[bool] = []
    monkeypatch.setattr(service, "check_ready", lambda: asked.append(True))
    with show_measurements(service, Settings(metrics_port=free_port)):
        assert not asked


def test_somebody_who_says_nothing_is_sent_away(
    chunks: list[Chunk],
    free_port: int,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    assert measurements._Quiet.timeout <= 10
    monkeypatch.setattr("handbook_assistant.api.measurements._Quiet.timeout", 0.2)
    with (
        show_measurements(make_service(chunks), Settings(metrics_port=free_port)),
        socket.create_connection(("127.0.0.1", free_port), timeout=5) as silent,
    ):
        assert silent.recv(1) == b""  # the server has closed the connection
    assert "A look at the measurements failed: TimeoutError" in caplog.text
    assert "127.0.0.1" not in caplog.text + capfd.readouterr().err


def test_a_port_that_is_taken_is_explained(chunks: list[Chunk], free_port: int) -> None:
    service = make_service(chunks)
    settings = Settings(metrics_port=free_port)
    with (
        show_measurements(service, settings),
        pytest.raises(SettingsError, match="METRICS_PORT"),
        show_measurements(service, settings),
    ):
        pass
    assert "handbook_ready" not in generate_latest().decode()  # nothing is left behind


def test_the_page_can_be_turned_off(chunks: list[Chunk]) -> None:
    service: QuestionService = make_service(chunks)
    with show_measurements(service, Settings(metrics_port=0)):
        assert "handbook_ready" not in generate_latest().decode()


def test_people_cannot_reach_the_measurements(chunks: list[Chunk]) -> None:
    assert visit(make_service(chunks)).get("/metrics").status_code == 404
    nobody = visit(make_service(chunks, sessions=FakeSessionStore()), "nobody")
    assert nobody.get("/metrics").status_code == 401


# --- The files in the folder "monitoring" ---


def test_every_alert_leads_to_its_steps() -> None:
    """Somebody opens this link at night. It must not end at the top of a long page."""
    root = Path(__file__).parents[1]
    rules = (root / "monitoring" / "alerts.yml").read_text(encoding="utf-8")
    guide = (root / "docs" / "INCIDENTS.md").read_text(encoding="utf-8")
    alerts = re.findall(r"- alert: (\w+)", rules)
    links = re.findall(r"runbook_url: \S+/docs/INCIDENTS\.md#(\S+)", rules)
    assert len(alerts) > 10
    assert links == [alert.lower() for alert in alerts]
    part = guide.partition("## The alerts")[2].partition("\n## ")[0]
    assert sorted(re.findall(r"^### (\w+)$", part, re.MULTILINE)) == sorted(alerts)


@pytest.mark.parametrize("name", ["alerts.yml", "grafana/handbook.json"])
def test_rules_and_dashboard_only_use_measurements_that_exist(
    chunks: list[Chunk], tmp_path: Path, free_port: int, name: str
) -> None:
    """A wrong name gives no error in Prometheus. The alert would just never come."""
    service = make_service(chunks)
    visit(service).post(ANSWERS, json=QUESTION)
    settings = Settings(metrics_port=free_port, handbook_folder=tmp_path, keep_backups_days=30)
    with show_measurements(service, settings):
        existing = {measurement.partition("{")[0] for measurement in read_page(free_port)}
    text = (Path(__file__).parents[1] / "monitoring" / name).read_text(encoding="utf-8")
    used = set(re.findall(r"\bhandbook_\w+", text))
    assert len(used) >= 8
    assert used <= existing
