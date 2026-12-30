"""Uploading and deleting documents over the web API."""

import logging
import socket
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from api_support import ANNA, FakeAuditStore, make_service, running, visit, wait_until
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DatabaseError
from support import FakeJobStore

DOCUMENTS = "/api/v1/documents"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "handbook"
    folder.mkdir()
    return folder


@pytest.fixture
def jobs() -> FakeJobStore:
    return FakeJobStore()


@pytest.fixture
def client(chunks: list[Chunk], folder: Path, jobs: FakeJobStore) -> TestClient:
    service = make_service(chunks, jobs=jobs, handbook_folder=folder, upload_megabytes=1)
    return visit(service)


def documents(client: TestClient) -> dict[str, Any]:
    return {one["name"]: one for one in client.get(DOCUMENTS).json()["documents"]}


def test_from_upload_to_delete(client: TestClient, folder: Path, jobs: FakeJobStore) -> None:
    reply = client.put(f"{DOCUMENTS}/caf%C3%A9%20%231.txt", content=b"Coffee is free.")
    assert reply.status_code == 202
    waiting = {
        "name": "café #1.txt",
        "status": "waiting",
        "is_removal": False,
        "in_search": False,
        "pieces_done": 0,
        "pieces_total": 0,
        "problem": "",
    }
    assert reply.json() == waiting
    assert (folder / "café #1.txt").read_bytes() == b"Coffee is free."
    assert documents(client)["café #1.txt"] == waiting

    jobs.take()
    jobs.show_progress("café #1.txt", 16, 40)
    shown = documents(client)["café #1.txt"]
    assert (shown["status"], shown["pieces_done"], shown["pieces_total"]) == ("running", 16, 40)

    assert client.delete(f"{DOCUMENTS}/caf%C3%A9%20%231.txt").status_code == 202
    assert documents(client)["café #1.txt"]["is_removal"] is True
    assert list(folder.iterdir()) == []


def test_list_also_says_what_can_be_uploaded(client: TestClient) -> None:
    reply = client.get(DOCUMENTS)
    assert reply.headers["cache-control"] == "no-store"
    assert reply.json()["most_bytes"] == 1_000_000
    assert ".pdf" in reply.json()["kinds"]
    assert [one["status"] for one in reply.json()["documents"]] == ["ready"]


@pytest.mark.parametrize(
    ("name", "content", "status", "words"),
    [
        ("program.exe", b"x", 422, "kinds of files"),
        ("%2e%2e/secret.txt", b"x", 422, "signs"),
        ("..%2fsecret.txt", b"x", 422, "signs"),
        ("empty.txt", b"", 422, "empty"),
        ("large.txt", b"x" * 1_000_001, 413, "limit is 1 MB"),
        ("huge.txt", b"x" * 9_000_000, 413, "limit is 1 MB"),
        ("A.MD", b"x", 409, '"a.md"'),  # the test store holds "a.md"
    ],
)
def test_refused_documents(
    client: TestClient, folder: Path, name: str, content: bytes, status: int, words: str
) -> None:
    reply = client.put(f"{DOCUMENTS}/{name}", content=content)
    assert reply.status_code == status
    assert reply.headers["content-type"] == "application/problem+json"
    assert words in reply.json()["detail"]
    assert list(folder.parent.rglob("*.*")) == []


def test_size_is_also_checked_without_an_announcement(client: TestClient, folder: Path) -> None:
    parts = (b"x" * 100_000 for _ in range(11))  # then nobody says the size first
    assert client.put(f"{DOCUMENTS}/large.txt", content=parts).status_code == 413
    assert list(folder.iterdir()) == []


def test_nobody_can_upload_without_end(folder: Path) -> None:
    client = visit(make_service([], handbook_folder=folder, uploads_per_person_per_hour=2))
    codes = [client.put(f"{DOCUMENTS}/{name}.txt", content=b"x").status_code for name in "bcd"]
    assert codes == [202, 202, 429]
    assert sorted(path.name for path in folder.iterdir()) == ["b.txt", "c.txt"]


def test_old_version_stays_in_the_search_during_a_replacement(client: TestClient) -> None:
    assert client.put(f"{DOCUMENTS}/a.md", content=b"New").json()["in_search"] is True
    assert documents(client)["a.md"]["in_search"] is True


def test_list_says_when_nobody_does_the_work(client: TestClient, jobs: FakeJobStore) -> None:
    assert client.get(DOCUMENTS).json()["worker_running"] is True
    jobs.worker_running = False
    assert client.get(DOCUMENTS).json()["worker_running"] is False


def test_unknown_document_cannot_be_deleted(client: TestClient) -> None:
    assert client.delete(f"{DOCUMENTS}/other.md").status_code == 404


def test_problem_on_the_server_does_not_tell_secrets(client: TestClient, folder: Path) -> None:
    folder.rmdir()
    reply = client.put(f"{DOCUMENTS}/new.txt", content=b"x")
    assert reply.status_code == 503
    assert reply.headers["retry-after"]
    assert str(folder) not in reply.text


def test_not_ready_when_work_cannot_be_written_down(
    client: TestClient, jobs: FakeJobStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down() -> bool:
        raise DatabaseError("down")

    assert client.get("/health/ready").status_code == 200
    monkeypatch.setattr(jobs, "is_due", down)
    assert client.get("/health/ready").status_code == 503


def test_page_of_another_site_cannot_upload(client: TestClient, folder: Path) -> None:
    # Before a "PUT" to another site, a browser asks for permission. We never give it.
    asking = {"Origin": "https://example.com", "Access-Control-Request-Method": "PUT"}
    reply = client.options(f"{DOCUMENTS}/new.txt", headers=asking)
    assert "access-control-allow-origin" not in reply.headers


def test_upload_that_breaks_off_leaves_nothing(
    chunks: list[Chunk], folder: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    with running(make_service(chunks, handbook_folder=folder)) as address:
        place = urlsplit(address)
        with socket.create_connection((place.hostname, place.port)) as line:
            line.sendall(
                f"PUT {DOCUMENTS}/new.txt HTTP/1.1\r\nHost: 127.0.0.1\r\n"
                "Cookie: handbook=anna\r\nSec-Fetch-Site: same-origin\r\n"
                "Content-Length: 1000\r\n\r\nHalf a rule".encode()
            )
            wait_until(lambda: any(folder.iterdir()))
        wait_until(lambda: "Somebody left" in caplog.text)
        wait_until(lambda: not any(folder.iterdir()))
    assert "Traceback" not in caplog.text


def test_uploads_and_deletes_are_written_down(folder: Path) -> None:
    audit = FakeAuditStore()
    client = visit(make_service([], audit=audit, handbook_folder=folder))
    assert client.put(f"{DOCUMENTS}/leave.txt", content=b"24 days").status_code == 202
    assert client.put(f"{DOCUMENTS}/LEAVE.txt", content=b"24 days").status_code == 409
    assert client.put(f"{DOCUMENTS}/empty.txt", content=b"").status_code == 422
    assert client.delete(f"{DOCUMENTS}/unknown.txt").status_code == 404
    assert client.delete(f"{DOCUMENTS}/leave.txt").status_code == 202
    # Only what really happened.
    assert [(event.user_id, event.action, event.about) for event in audit.events] == [
        (ANNA.id, "uploaded", ["leave.txt"]),
        (ANNA.id, "deleted", ["leave.txt"]),
    ]


def test_nothing_changes_when_it_cannot_be_written_down(folder: Path) -> None:
    audit = FakeAuditStore()
    client = visit(make_service([], audit=audit, handbook_folder=folder))
    assert client.put(f"{DOCUMENTS}/leave.txt", content=b"old").status_code == 202
    audit.problem = DatabaseError("down")
    assert client.put(f"{DOCUMENTS}/leave.txt", content=b"new").status_code == 503
    assert client.delete(f"{DOCUMENTS}/leave.txt").status_code == 503
    assert [path.name for path in folder.iterdir()] == ["leave.txt"]
    assert (folder / "leave.txt").read_bytes() == b"old"


def test_the_log_of_the_server_names_no_document(
    folder: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def in_use(self: Path, target: Path) -> None:
        raise PermissionError(13, "Permission denied", str(target))

    caplog.set_level(logging.INFO)
    client = visit(make_service([], handbook_folder=folder))
    assert client.put(f"{DOCUMENTS}/warning-anna.txt", content=b"1").status_code == 202
    assert client.delete(f"{DOCUMENTS}/warning-anna.txt").status_code == 202
    monkeypatch.setattr(Path, "replace", in_use)
    assert client.put(f"{DOCUMENTS}/warning-anna.txt", content=b"1").status_code == 503
    ours = [line.message for line in caplog.records if line.name.startswith("handbook")]
    assert ours == ["The handbook folder cannot be changed: Permission denied"]
