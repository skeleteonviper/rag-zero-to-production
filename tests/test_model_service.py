"""Tests for the requests to model services: try again, and leave a broken service alone."""

import json
import logging
import threading
from collections.abc import Iterator

import httpx
import pytest
from prometheus_client import REGISTRY

from handbook_assistant import model_service
from handbook_assistant.errors import ModelError, ModelUnavailableError
from handbook_assistant.model_service import (
    ATTEMPTS,
    FAILURES_BEFORE_PAUSE,
    PAUSE_SECONDS,
    ModelService,
    Pause,
)
from handbook_assistant.monitoring import PAUSED

GOOD = httpx.Response(200, json={"fine": True})
BUSY = httpx.Response(503)
GONE = httpx.ConnectError("secret-key")


class Provider:
    """A service that behaves differently each time. The last reply stays."""

    def __init__(self, *replies: httpx.Response | Exception) -> None:
        self.replies = list(replies)
        self.requests: list[httpx.Request] = []
        self.seconds = 0.0  # how long each attempt takes
        self.clock: Clock | None = None
        client = httpx.Client(transport=httpx.MockTransport(self._handle))
        self.service = ModelService(client, "MODEL")

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.clock:
            self.clock.now += self.seconds
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply

    def ask(self) -> object:
        return self.service.post("http://model/chat", {"x-key": "1"}, {"model": "small"})


class Clock:
    """Time that only passes when a test, or our own waiting, says so."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.waits: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(model_service, "time", clock)
    monkeypatch.setattr(model_service, "FIRST_WAIT_SECONDS", 1)
    return clock


@pytest.fixture(autouse=True)
def nothing_paused() -> Iterator[None]:
    yield
    PAUSED.labels("model").set(0)


def value(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0


# --- Try again ---


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504, 529])
def test_a_short_failure_is_not_noticed(clock: Clock, status: int) -> None:
    before = value("handbook_model_retries_total", model="model")
    provider = Provider(httpx.Response(status), GONE, GOOD)
    assert provider.ask() == {"fine": True}
    assert len(provider.requests) == 3
    assert {json.loads(one.content)["model"] for one in provider.requests} == {"small"}
    # The second wait is longer. Chance moves both a little.
    first, second = clock.waits
    assert 0.75 <= first <= 1.25
    assert 1.5 <= second <= 2.5
    assert value("handbook_model_retries_total", model="model") == before + 2


def test_waits_differ_so_that_not_all_come_back_together(clock: Clock) -> None:
    for _ in range(5):
        Provider(BUSY, GOOD).ask()
    assert len(set(clock.waits)) == 5


def test_we_give_up_after_some_attempts(clock: Clock) -> None:
    provider = Provider(BUSY)
    with pytest.raises(ModelUnavailableError, match="503"):
        provider.ask()
    assert len(provider.requests) == ATTEMPTS
    assert len(clock.waits) == ATTEMPTS - 1  # after the last one, waiting has no use


@pytest.mark.parametrize("error", [httpx.ReadTimeout("x"), httpx.ConnectTimeout("x")])
def test_nobody_waits_for_a_slow_service_twice(clock: Clock, error: Exception) -> None:
    provider = Provider(error)
    with pytest.raises(ModelUnavailableError):
        provider.ask()
    assert (len(provider.requests), clock.waits) == (1, [])


@pytest.mark.parametrize("failure", [httpx.ReadError("x"), httpx.Response(504), BUSY])
def test_a_slow_failure_is_not_repeated(clock: Clock, failure: httpx.Response | Exception) -> None:
    """A connection can break after minutes. Three times that would be far too long."""
    provider = Provider(failure)
    provider.seconds, provider.clock = 60, clock
    with pytest.raises(ModelUnavailableError):
        provider.ask()
    assert (len(provider.requests), clock.waits) == (1, [])


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422, 501])
def test_a_mistake_in_our_settings_is_not_repeated(clock: Clock, status: int) -> None:
    provider = Provider(httpx.Response(status))
    for _ in range(FAILURES_BEFORE_PAUSE + 1):
        with pytest.raises(ModelError) as caught:
            provider.ask()
        assert not isinstance(caught.value, ModelUnavailableError)
    # Each was sent once. And the service works, so there is no reason for a pause.
    assert len(provider.requests) == FAILURES_BEFORE_PAUSE + 1


def test_the_service_can_say_how_long_to_wait(clock: Clock) -> None:
    Provider(httpx.Response(429, headers={"Retry-After": "7"}), GOOD).ask()
    assert clock.waits == [7]  # and never earlier


@pytest.mark.parametrize("long", ["60", "inf", "1e9"])
def test_nobody_sits_through_a_long_wait(clock: Clock, long: str) -> None:
    provider = Provider(httpx.Response(429, headers={"Retry-After": long}), GOOD)
    with pytest.raises(ModelUnavailableError, match="limit is used up"):
        provider.ask()
    assert clock.waits == []


@pytest.mark.parametrize("odd", ["Fri, 01 Jan 2027 10:00:00 GMT", "-5", "nan", ""])
def test_a_strange_wish_is_ignored(clock: Clock, odd: str) -> None:
    Provider(httpx.Response(503, headers={"Retry-After": odd}), GOOD).ask()
    assert 0.75 <= clock.waits[0] <= 1.25


# --- Leave it alone ---


def fail(provider: Provider, times: int) -> None:
    for _ in range(times):
        with pytest.raises(ModelUnavailableError):
            provider.ask()


def test_a_broken_service_is_left_alone_and_found_again(
    clock: Clock, caplog: pytest.LogCaptureFixture
) -> None:
    provider = Provider(httpx.ReadTimeout("x"))
    fail(provider, FAILURES_BEFORE_PAUSE)
    assert value("handbook_model_paused", model="model") == 1
    assert "We leave it alone" in caplog.text

    # Nobody waits now, and the service gets no request at all.
    with pytest.raises(ModelUnavailableError, match="MODEL_URL has failed 3 times"):
        provider.ask()
    assert len(provider.requests) == FAILURES_BEFORE_PAUSE

    # Later, one request finds out that it still does not work. So the pause begins again.
    clock.now += PAUSE_SECONDS
    fail(provider, 2)
    assert len(provider.requests) == FAILURES_BEFORE_PAUSE + 1

    clock.now += PAUSE_SECONDS
    provider.replies = [GOOD]
    for _ in range(3):
        provider.ask()
    assert value("handbook_model_paused", model="model") == 0
    assert "answers again" in caplog.text


def test_one_difficult_request_does_not_stop_everybody(clock: Clock) -> None:
    """Some services answer 500 when they cannot do what one request wants."""
    provider = Provider(httpx.Response(500))
    for _ in range(FAILURES_BEFORE_PAUSE + 1):
        with pytest.raises(ModelError, match="500") as caught:
            provider.ask()
        assert not isinstance(caught.value, ModelUnavailableError)
    assert len(provider.requests) == ATTEMPTS * (FAILURES_BEFORE_PAUSE + 1)
    provider.replies = [GOOD]
    provider.ask()


def test_a_reply_that_is_an_error_also_ends_the_pause(clock: Clock) -> None:
    provider = Provider(GONE)
    fail(provider, FAILURES_BEFORE_PAUSE)
    clock.now += PAUSE_SECONDS
    provider.replies = [httpx.Response(500)]
    with pytest.raises(ModelError, match="500"):
        provider.ask()
    provider.replies = [GOOD]
    provider.ask()


def test_an_older_failure_does_not_let_a_second_one_try(clock: Clock) -> None:
    """A slow request from before the pause can end while another one finds out."""
    pause = Pause("MODEL")
    older = pause.check()
    for _ in range(FAILURES_BEFORE_PAUSE):
        pause.note(worked=False, was_trial=False)
    clock.now += PAUSE_SECONDS
    assert pause.check()
    pause.note(worked=False, was_trial=older)
    clock.now += PAUSE_SECONDS
    with pytest.raises(ModelUnavailableError):
        pause.check()


def test_an_unexpected_error_does_not_block_the_service_for_ever(clock: Clock) -> None:
    provider = Provider(GONE)
    fail(provider, FAILURES_BEFORE_PAUSE)
    clock.now += PAUSE_SECONDS
    provider.replies = [ZeroDivisionError("a mistake of ours")]
    with pytest.raises(ZeroDivisionError):
        provider.ask()
    clock.now += PAUSE_SECONDS
    provider.replies = [GOOD]
    provider.ask()
    provider.ask()


def test_failures_count_only_in_a_row(clock: Clock) -> None:
    provider = Provider(GONE)
    for _ in range(3):
        provider.replies = [GONE]
        fail(provider, FAILURES_BEFORE_PAUSE - 1)
        provider.replies = [GOOD]
        provider.ask()
    assert value("handbook_model_paused", model="model") == 0


def test_after_a_pause_only_one_request_tries(clock: Clock) -> None:
    provider = Provider(GONE)
    fail(provider, FAILURES_BEFORE_PAUSE)
    clock.now += PAUSE_SECONDS
    asked, answered = threading.Event(), threading.Event()

    def slow(request: httpx.Request) -> httpx.Response:
        asked.set()
        assert answered.wait(10)
        return GOOD

    provider.service._client = httpx.Client(transport=httpx.MockTransport(slow))
    first = threading.Thread(target=provider.ask)
    first.start()
    assert asked.wait(5)
    clock.now += 10 * PAUSE_SECONDS  # the service hangs, and the first one is still waiting
    fail(provider, 5)
    answered.set()
    first.join()
    assert provider.ask() == {"fine": True}


def test_each_model_has_its_own_pause(clock: Clock) -> None:
    provider = Provider(GONE)
    fail(provider, FAILURES_BEFORE_PAUSE)
    other = ModelService(
        httpx.Client(transport=httpx.MockTransport(lambda request: GOOD)), "RERANKER"
    )
    assert other.post("http://model/rerank", {}, {}) == {"fine": True}


def test_the_pause_is_written_down_once(clock: Clock, caplog: pytest.LogCaptureFixture) -> None:
    provider = Provider(GONE)
    fail(provider, FAILURES_BEFORE_PAUSE + 3)
    clock.now += PAUSE_SECONDS
    fail(provider, 1)
    lines = [one for one in caplog.records if one.levelno >= logging.WARNING]
    assert len(lines) == 1
