"""People rate an answer, and the team learns from the ones that did not help."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from api_support import make_service, visit
from handbook_assistant.api.service import QuestionService
from handbook_assistant.documents import Chunk

QUESTION = "When may dogs come?"
NOT_HELPFUL = {"is_helpful": False, "reason": "outdated", "comment": "Now it is Monday."}


def ask(client: TestClient) -> tuple[str, dict[str, Any]]:
    """Ask in a new conversation. Returns the addresses of the conversation and the rating."""
    conversation = client.post("/api/v1/conversations").json()["id"]
    body = {"question": QUESTION, "conversation_id": conversation}
    answer = client.post("/api/v1/answers", json=body).json()
    return f"/api/v1/conversations/{conversation}", answer


def rating_of(client: TestClient, conversation: str) -> Any:
    (exchange,) = client.get(conversation).json()["exchanges"]
    return exchange["answer"]["rating"]


def test_a_person_rates_changes_and_takes_back(chunks: list[Chunk]) -> None:
    service: QuestionService = make_service(chunks)
    anna = visit(service)
    conversation, answer = ask(anna)
    assert answer["rating"] is None
    address = f"/api/v1/answers/{answer['id']}/rating"

    assert anna.put(address, json={"is_helpful": True}).status_code == 204
    helpful = {"is_helpful": True, "reason": None, "comment": ""}
    assert rating_of(anna, conversation) == helpful
    assert service.count_ratings() == {"helpful": 1, "unhelpful": 0}

    assert anna.put(address, json=NOT_HELPFUL).status_code == 204
    assert rating_of(anna, conversation) == NOT_HELPFUL
    assert service.count_ratings() == {"helpful": 0, "unhelpful": 1}

    assert anna.delete(address).status_code == 204
    assert rating_of(anna, conversation) is None
    assert service.count_ratings() == {"helpful": 0, "unhelpful": 0}


def test_nobody_rates_the_answer_of_somebody_else(chunks: list[Chunk]) -> None:
    service = make_service(chunks)
    anna, ben = visit(service), visit(service, "ben")
    conversation, answer = ask(anna)
    address = f"/api/v1/answers/{answer['id']}/rating"
    for reply in (ben.put(address, json=NOT_HELPFUL), ben.delete(address)):
        assert reply.status_code == 404
        assert "does not exist" in reply.json()["detail"]
    assert rating_of(anna, conversation) is None


def test_an_answer_without_a_conversation_has_nothing_to_rate(chunks: list[Chunk]) -> None:
    reply = visit(make_service(chunks)).post("/api/v1/answers", json={"question": QUESTION})
    assert reply.json()["id"] is None


@pytest.mark.parametrize(
    "rating",
    [
        {},
        {"is_helpful": False},  # without a reason
        {"is_helpful": False, "reason": "boring"},
        {"is_helpful": True, "reason": "wrong"},
        {"is_helpful": True, "comment": "thanks"},
        {"is_helpful": False, "reason": "other", "comment": "x" * 1001},
    ],
)
def test_a_rating_must_make_sense(chunks: list[Chunk], rating: dict[str, Any]) -> None:
    anna = visit(make_service(chunks))
    conversation, answer = ask(anna)
    reply = anna.put(f"/api/v1/answers/{answer['id']}/rating", json=rating)
    assert reply.status_code == 422
    assert rating_of(anna, conversation) is None


def test_nobody_can_hide_something_in_a_comment(chunks: list[Chunk]) -> None:
    # The team reads comments in a terminal, where some invisible signs are commands.
    anna = visit(make_service(chunks))
    conversation, answer = ask(anna)
    hidden = {"is_helpful": False, "reason": "other", "comment": " a\x1b[2J\u202eb\x00 "}
    assert anna.put(f"/api/v1/answers/{answer['id']}/rating", json=hidden).status_code == 204
    comment = rating_of(anna, conversation)["comment"]
    assert comment.isprintable()
    assert comment.startswith("a")


def test_the_rating_is_in_the_download(chunks: list[Chunk]) -> None:
    anna = visit(make_service(chunks))
    _, answer = ask(anna)
    anna.put(f"/api/v1/answers/{answer['id']}/rating", json=NOT_HELPFUL)
    (question,) = anna.post("/api/v1/me/data").json()["questions"]
    assert question["rating"] == NOT_HELPFUL
