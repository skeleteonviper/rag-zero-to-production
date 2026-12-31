"""How many requests each person and each address may send in a minute."""

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from api_support import OWN_PAGE, FakeSessionStore, make_service
from handbook_assistant.api import pace
from handbook_assistant.api.application import create_app
from handbook_assistant.api.pace import Pace, place_of
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import LimitError
from handbook_assistant.settings import Settings

ADDRESS = "http://127.0.0.1"


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The time that Pace sees. Tests move it forward."""
    now = [1000.0]
    monkeypatch.setattr("handbook_assistant.api.pace.time.monotonic", lambda: now[0])
    return now


def test_the_count_starts_again_every_minute(clock: list[float]) -> None:
    requests = Pace(2)
    for who in ("anna", "anna", "ben"):
        requests.count(who)
    clock[0] += 50
    with pytest.raises(LimitError) as refused:
        requests.count("anna")
    assert refused.value.retry_after == 10
    requests.count("ben")
    clock[0] += 10
    requests.count("anna")


def test_new_addresses_cannot_fill_the_memory(
    monkeypatch: pytest.MonkeyPatch, clock: list[float]
) -> None:
    monkeypatch.setattr(pace, "MOST_PLACES", 2)
    requests = Pace(2)
    for who in ("anna", "ben", "a stranger", "another stranger"):
        requests.count(who)
    with pytest.raises(LimitError):
        requests.count("a third stranger")
    requests.count("anna")  # who has a place already keeps it


@pytest.mark.parametrize(
    ("address", "place"),
    [
        ("203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        ("2001:db8:1:2::9", "2001:db8:1:2::/64"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("testclient", "testclient"),
        ("", ""),
    ],
)
def test_the_long_addresses_of_one_connection_count_together(address: str, place: str) -> None:
    assert place_of(address) == place


def visitor(
    chunks: list[Chunk], address: str, session: str, app: Any = None, **parts: Any
) -> TestClient:
    """Somebody at this address, who may send three requests in a minute, or two without a login."""
    limits = Settings(requests_per_person_per_minute=3, requests_per_address_per_minute=2)
    return TestClient(
        app or create_app(make_service(chunks, **parts), limits, ADDRESS),
        base_url=ADDRESS,
        headers=OWN_PAGE,
        cookies={"handbook": session},
        follow_redirects=False,
        client=(address, 50000),
    )


def test_a_person_with_too_many_requests_must_wait(chunks: list[Chunk]) -> None:
    anna = visitor(chunks, "203.0.113.7", "anna")
    assert [anna.get("/api/v1/me").status_code for _ in range(4)] == [200, 200, 200, 429]
    refused = anna.get("/")
    assert refused.status_code == 429
    assert 1 <= int(refused.headers["retry-after"]) <= 60
    assert "Too many requests" in refused.json()["detail"]
    # From the same address, but somebody else. In an office, they all have the same one.
    ben = visitor(chunks, "203.0.113.7", "ben", anna.app)
    assert ben.get("/api/v1/me").status_code == 200


def test_a_flood_without_a_login_stops_only_its_own_address(chunks: list[Chunk]) -> None:
    stranger = visitor(chunks, "203.0.113.7", "")
    assert [stranger.get("/api/v1/me").status_code for _ in range(3)] == [401, 401, 429]
    assert stranger.get("/login").status_code == 429
    assert stranger.get("/health/live").status_code == 429
    # The files of the page are for everybody. They cost nothing, and a login page needs them.
    assert stranger.get("/page/style.css").status_code == 200
    # In the same office, a person who is signed in does not notice anything.
    assert visitor(chunks, "203.0.113.7", "anna", stranger.app).get("/").status_code == 200
    other = visitor(chunks, "203.0.113.8", "", stranger.app)
    assert other.get("/login").status_code == 200


def test_a_flood_of_invented_cookies_does_not_reach_the_database(
    chunks: list[Chunk], monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions = FakeSessionStore()
    ask = Mock(wraps=sessions.user)
    monkeypatch.setattr(sessions, "user", ask)
    app = visitor(chunks, "", "", sessions=sessions).app
    anna = visitor(chunks, "203.0.113.7", "anna", app)
    assert anna.get("/api/v1/me").status_code == 200
    for number in range(20):
        visitor(chunks, "203.0.113.7", f"guess {number}", app).get("/api/v1/me")
    assert ask.call_count == 3  # Anna, and two guesses
    assert anna.get("/api/v1/me").status_code == 200  # she was here before the flood


def test_a_cookie_of_an_ended_session_is_only_a_guess(
    chunks: list[Chunk], monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions = FakeSessionStore()
    ask = Mock(wraps=sessions.user)
    monkeypatch.setattr(sessions, "user", ask)
    anna = visitor(chunks, "203.0.113.7", "anna", sessions=sessions)
    assert anna.get("/api/v1/me").status_code == 200
    sessions.end("anna")
    for number in range(2):
        visitor(chunks, "203.0.113.7", f"guess {number}", anna.app).get("/api/v1/me")
    ask.reset_mock()
    for _ in range(2):
        anna.get("/api/v1/me")
    assert ask.call_count == 1


def test_a_flood_at_one_moment_does_not_reach_the_database_either(chunks: list[Chunk]) -> None:
    sessions = FakeSessionStore()
    everybody_waits = threading.Barrier(2)
    asked = []

    def slow(token: str, *, is_active: bool) -> None:
        asked.append(token)
        everybody_waits.wait(10)

    sessions.user = slow  # type: ignore[method-assign]
    stranger = visitor(chunks, "203.0.113.7", "a guess", sessions=sessions)
    with ThreadPoolExecutor(6) as pool:
        replies = list(pool.map(lambda _: stranger.get("/api/v1/me").status_code, range(6)))
    assert len(asked) == 2
    assert sorted(replies) == [401, 401, 429, 429, 429, 429]


def test_a_person_who_is_too_fast_does_not_reach_the_database(
    chunks: list[Chunk], monkeypatch: pytest.MonkeyPatch
) -> None:
    sessions = FakeSessionStore()
    ask = Mock(wraps=sessions.user)
    monkeypatch.setattr(sessions, "user", ask)
    anna = visitor(chunks, "203.0.113.7", "anna", sessions=sessions)
    # A page that shows another person counts too.
    wrong = {"handbook-person": "somebody else"}
    statuses = [anna.get("/api/v1/me", headers=wrong).status_code for _ in range(6)]
    allowed = statuses.count(412)
    assert 0 < allowed < 6
    assert statuses == [412] * allowed + [429] * (6 - allowed)
    assert ask.call_count == allowed


def test_a_new_minute_can_start_while_we_wait(clock: list[float]) -> None:
    requests = Pace(1)
    requests.count("anna")
    clock[0] += 61
    requests.count("ben")
    requests.give_back("anna")  # she has none any more, and must not get one more than others
    requests.count("anna")
    with pytest.raises(LimitError):
        requests.count("anna")


def test_known_cookies_cannot_fill_the_memory(
    chunks: list[Chunk], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("handbook_assistant.api.guard.MOST_PLACES", 1)
    anna = visitor(chunks, "203.0.113.7", "anna")
    ben = visitor(chunks, "203.0.113.7", "ben", anna.app)
    assert [one.get("/api/v1/me").status_code for one in (anna, ben)] == [200, 200]
    for _ in range(2):
        visitor(chunks, "203.0.113.7", "a guess", anna.app).get("/api/v1/me")
    # There was only one place, and Ben has it now.
    assert [one.get("/api/v1/me").status_code for one in (anna, ben)] == [429, 200]


def test_requests_from_other_sites_count_too(chunks: list[Chunk]) -> None:
    evil = visitor(chunks, "203.0.113.7", "anna")
    evil.headers["Sec-Fetch-Site"] = "cross-site"
    statuses = [evil.post("/api/v1/conversations").status_code for _ in range(3)]
    assert statuses == [403, 403, 429]
    assert evil.get("/login").status_code == 429
