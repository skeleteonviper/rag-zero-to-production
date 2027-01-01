"""What people can see and delete about themselves, and what is written down about them."""

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from api_support import ANNA, BEN, FakeAuditStore, make_service, visit
from handbook_assistant.access import MAIN_FOLDER
from handbook_assistant.api.schemas import PrivacyOut
from handbook_assistant.api.service import DOWNLOADS_PER_DAY
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DatabaseError
from handbook_assistant.settings import Settings
from support import filled_store

QUESTION = "When may dogs come?"


def ask_in_conversation(client: TestClient, question: str = QUESTION) -> str:
    conversation: str = client.post("/api/v1/conversations").json()["id"]
    body = {"question": question, "conversation_id": conversation}
    assert client.post("/api/v1/answers", json=body).status_code == 200
    return conversation


@pytest.mark.parametrize("address", ["/api/v1/answers", "/api/v1/answers/stream"])
def test_the_record_names_the_documents_but_not_the_question(
    chunks: list[Chunk], address: str
) -> None:
    audit = FakeAuditStore()
    visit(make_service(chunks, audit=audit), "ben").post(address, json={"question": QUESTION})
    (event,) = audit.events
    assert (event.user_id, event.action) == (BEN.id, "saw pages of")
    assert event.about == ["a.md"]  # the only document of the fake store
    assert "dogs" not in str(event).lower()


@pytest.mark.parametrize("address", ["/api/v1/answers", "/api/v1/answers/stream"])
def test_nobody_sees_pages_when_it_cannot_be_written_down(
    chunks: list[Chunk], address: str
) -> None:
    broken = FakeAuditStore(DatabaseError("down"))
    reply = visit(make_service(chunks, audit=broken)).post(address, json={"question": QUESTION})
    assert chunks[0].text not in reply.text
    assert "cannot be used right now" in reply.text


def test_people_get_their_own_data_and_nobody_elses(chunks: list[Chunk]) -> None:
    service = make_service(chunks)
    anna, ben = visit(service), visit(service, "ben")
    ask_in_conversation(anna, "The question of Anna?")
    ask_in_conversation(ben, "The question of Ben?")

    reply = anna.post("/api/v1/me/data")
    assert reply.headers["content-disposition"] == 'attachment; filename="my-handbook-data.json"'
    assert reply.headers["cache-control"] == "no-store"
    data = reply.json()
    assert data["user"]["name"] == ANNA.name
    assert data["groups"] == ["handbook-managers", "managers"]
    (asked,) = data["questions"]
    assert (asked["question"], asked["answer"]) == ("The question of Anna?", "On Fridays [1]")
    assert asked["pages"]
    assert chunks[0].text not in reply.text  # only the names of the pages
    assert [one["action"] for one in data["record"]] == ["saw pages of", "downloaded their data"]
    assert "Ben" not in json.dumps(data)


def test_a_download_has_no_answers_from_closed_folders(chunks: list[Chunk]) -> None:
    store = filled_store(chunks)
    anna = visit(make_service(chunks, store=store))
    ask_in_conversation(anna)
    store.set_rules({MAIN_FOLDER: ("nobody",)})
    data = anna.post("/api/v1/me/data").json()
    assert (data["questions"], data["questions_left_out"]) == ([], 1)
    assert data["record"][0]["action"] == "saw pages of"
    assert data["record"][0]["about"] == ["a document that you may no longer read"]


def test_another_site_cannot_start_a_download(chunks: list[Chunk]) -> None:
    audit = FakeAuditStore()
    anna = visit(make_service(chunks, audit=audit))
    assert anna.get("/api/v1/me/data").status_code == 405
    elsewhere = {"Sec-Fetch-Site": "cross-site"}
    assert anna.post("/api/v1/me/data", headers=elsewhere).status_code == 403
    assert audit.events == []


def test_the_record_and_the_tickets_must_live_as_long_as_the_conversations() -> None:
    with pytest.raises(ValidationError, match="KEEP_AUDIT_DAYS"):
        Settings(keep_audit_days=30, keep_conversations_days=31)
    with pytest.raises(ValidationError, match="KEEP_TICKETS_DAYS"):
        Settings(keep_tickets_days=30, keep_conversations_days=31)
    with pytest.raises(ValidationError, match="KEEP_LEAVE_DAYS"):
        Settings(keep_leave_days=30, keep_conversations_days=31)


def test_downloads_have_a_limit(chunks: list[Chunk]) -> None:
    anna = visit(make_service(chunks))
    for _ in range(DOWNLOADS_PER_DAY):
        assert anna.post("/api/v1/me/data").status_code == 200
    assert anna.post("/api/v1/me/data").status_code == 429


def test_delete_all_conversations(chunks: list[Chunk]) -> None:
    service = make_service(chunks)
    anna, ben = visit(service), visit(service, "ben")
    first = ask_in_conversation(anna)
    ask_in_conversation(anna)
    of_ben = ask_in_conversation(ben)
    anna.post("/api/v1/conversations")  # without a question, it is nothing to talk about
    assert anna.get("/api/v1/me/privacy").json()["conversations"] == 2

    assert anna.delete("/api/v1/me/conversations").status_code == 204
    assert anna.get("/api/v1/me/privacy").json()["conversations"] == 0
    assert anna.get(f"/api/v1/conversations/{first}").status_code == 404
    assert ben.get(f"/api/v1/conversations/{of_ben}").status_code == 200


def test_the_page_tells_the_real_times_and_places(chunks: list[Chunk]) -> None:
    service = make_service(chunks)
    kept = visit(service).get("/api/v1/me/privacy").json()
    assert kept == {
        "conversations": 0,
        "conversation_days": 90,
        "account_days": 365,
        "record_days": 365,
        "ticket_days": 365,
        "leave_days": 365,
        "backup_days": None,
        "answer_minutes": 60,
        "sent_to": [],
    }


def test_the_page_names_every_other_computer_that_gets_the_question() -> None:
    settings = Settings(
        model_provider="openai",
        model_name="a",
        model_api_key=SecretStr("k"),
        embedding_model_url="http://localhost:1234",
        reranker_provider="hosted",
        reranker_name="b",
        reranker_url="https://rank.example.com/v1",
        keep_conversations_days=7,
        keep_backups_days=30,
    )
    kept = PrivacyOut.from_settings(settings, 0, False, False)
    assert kept.sent_to == ["api.openai.com", "rank.example.com"]
    assert kept.conversation_days == 7
    assert kept.backup_days == 31  # the newest is from today, the oldest is 30 days older


def test_the_computer_around_a_container_is_no_other_computer() -> None:
    address = "http://host.docker.internal:11434/v1"
    settings = Settings(model_url=address, embedding_model_url=address)
    assert PrivacyOut.from_settings(settings, 0, False, False).sent_to == []
