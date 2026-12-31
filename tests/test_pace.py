"""How many requests each person and each address may send in a minute."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from api_support import OWN_PAGE, make_service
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


def visitor(chunks: list[Chunk], address: str, session: str, app: Any = None) -> TestClient:
    """Somebody at this address, who may send three requests in a minute, or two without a login."""
    limits = Settings(requests_per_person_per_minute=3, requests_per_address_per_minute=2)
    return TestClient(
        app or create_app(make_service(chunks), limits, ADDRESS),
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
    stranger = visitor(chunks, "203.0.113.7", "a guess")
    assert [stranger.get("/api/v1/me").status_code for _ in range(3)] == [401, 401, 429]
    assert stranger.get("/login").status_code == 429
    assert stranger.get("/health/live").status_code == 429
    # The files of the page are for everybody. They cost nothing, and a login page needs them.
    assert stranger.get("/page/style.css").status_code == 200
    # In the same office, a person who is signed in does not notice anything.
    assert visitor(chunks, "203.0.113.7", "anna", stranger.app).get("/").status_code == 200
    other = visitor(chunks, "203.0.113.8", "", stranger.app)
    assert other.get("/login").status_code == 200
