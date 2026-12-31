"""Who may read what: the file with the rules, and that nobody finds out about a hidden document."""

import json
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from api_support import make_service, visit
from handbook_assistant.access import EVERYONE, MAIN_FOLDER, Reader, folder_of, read_rules
from handbook_assistant.chunk_store import StoredDocument
from handbook_assistant.documents import Chunk, find_documents
from handbook_assistant.errors import AccessRulesError, DatabaseError
from handbook_assistant.job_store import Job
from handbook_assistant.search import check_searchable
from handbook_assistant.settings import Settings
from handbook_assistant.worker import RulesKeeper
from support import FakeChatModel, FakeChunkStore, FakeEmbeddingModel, FakeJobStore

# This text is only in the documents of the managers. Whoever sees it has found a leak.
SECRET = "CANARY-731"
RULES = {MAIN_FOLDER: (EVERYONE,), "managers": ("managers",)}


def write_rules(folder: Path, text: str) -> None:
    (folder / "access.toml").write_text(text, encoding="utf-8")


def test_rules_come_from_the_file(tmp_path: Path) -> None:
    write_rules(tmp_path, '[readers]\n"." = ["everyone"]\nmanagers = ["bosses", "People Team"]')
    assert read_rules(tmp_path) == {".": ("everyone",), "managers": ("bosses", "People Team")}


@pytest.mark.parametrize(
    "text",
    [
        "readers = 1",
        "",
        "[reader]\n",
        '[readers]\nmanagers = "bosses"',  # not a list
        '[readers]\nmanagers = [""]',
        '[readers]\n"managers/north" = ["bosses"]',  # a rule is for a whole folder
        '[readers]\nmanagers = ["\\u0000"]',
        '[readers]\nmanagers = ["bosses"]\nmanagers = ["everyone"]',
        '[readers]\nmanagers = ["bosses"',
    ],
)
def test_wrong_rules_are_refused(tmp_path: Path, text: str) -> None:
    write_rules(tmp_path, text)
    with pytest.raises(AccessRulesError, match=r"access\.toml"):
        read_rules(tmp_path)


def test_a_missing_file_says_what_to_write(tmp_path: Path) -> None:
    with pytest.raises(AccessRulesError, match=r"Create .*access\.toml") as caught:
        read_rules(tmp_path)
    write_rules(tmp_path, str(caught.value).partition("in no folder:\n")[2])
    assert read_rules(tmp_path) == {".": ("everyone",)}


def test_a_missing_folder_is_not_a_missing_rule(tmp_path: Path) -> None:
    with pytest.raises(AccessRulesError, match="folder does not exist"):
        read_rules(tmp_path / "network-drive")


def test_a_folder_that_denies_access_does_not_stop_the_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def denied(path: Path) -> bool:
        raise PermissionError("access denied")

    monkeypatch.setattr(Path, "is_dir", denied)
    with pytest.raises(AccessRulesError, match="access denied"):
        read_rules(tmp_path)


def test_rules_written_by_an_old_windows_program(tmp_path: Path) -> None:
    (tmp_path / "access.toml").write_text("[readers]\na = ['b']", encoding="utf-8-sig")
    assert read_rules(tmp_path) == {"a": ("b",)}


def test_the_file_with_the_rules_is_not_a_document(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    write_rules(tmp_path, "")
    (tmp_path / "pets.md").write_text("Dogs only.")
    assert list(find_documents(tmp_path)) == ["pets.md"]
    assert caplog.text == ""


@pytest.mark.parametrize(
    ("document", "folder"),
    [("leave.md", "."), ("managers/a.md", "managers"), ("managers/north/a.md", "managers")],
)
def test_the_first_folder_counts(document: str, folder: str) -> None:
    assert folder_of(document) == folder


def test_everybody_is_everyone() -> None:
    assert Reader(frozenset()).names == ["everyone"]
    assert Reader(frozenset({"bosses"})).names == ["bosses", "everyone"]


def test_worker_uses_new_rules_and_keeps_them_when_the_file_breaks(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store = FakeChunkStore()
    keeper = RulesKeeper(Settings(handbook_folder=tmp_path))
    write_rules(tmp_path, "[readers]\nmanagers = ['bosses']")
    keeper.update(store)
    assert store.rules() == {"managers": ("bosses",)}
    write_rules(tmp_path, "[readers")
    keeper.update(store)
    keeper.update(store)
    assert store.rules() == {"managers": ("bosses",)}

    def errors() -> int:
        return len([one for one in caplog.records if one.levelname == "ERROR"])

    assert errors() == 1  # said only once
    (tmp_path / "access.toml").unlink()
    keeper.update(store)
    assert store.rules() == {"managers": ("bosses",)}
    assert errors() == 2  # another problem
    write_rules(tmp_path, "[readers]\nmanagers = []")
    keeper.update(store)
    assert store.rules() == {"managers": ()}
    write_rules(tmp_path, "[readers")
    keeper.update(store)
    assert errors() == 3  # after a good time, the same problem is news again


@pytest.fixture
def store() -> FakeChunkStore:
    """One document for everyone, and one for managers about the same topic."""
    store = FakeChunkStore()
    store.set_rules(RULES)
    embeddings = FakeEmbeddingModel()
    with store.only_writer():
        for name, text in (
            ("pets.md", "Dogs may come."),
            ("managers/pets.md", f"Dogs {SECRET} may come."),
        ):
            store.replace(
                name,
                StoredDocument("fingerprint", "test-model"),
                [Chunk(f"{name} > Pets", text)],
                embeddings.embed_documents([text]),
                "english",
            )
    return store


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "handbook"
    (folder / "managers").mkdir(parents=True)
    for name in ("pets.md", "managers/pets.md"):
        (folder / name).write_text("Dogs may come.")
    return folder


@pytest.fixture
def model() -> FakeChatModel:
    return FakeChatModel("Yes [1]")


@pytest.fixture
def jobs() -> FakeJobStore:
    return FakeJobStore()


Visitors = tuple[TestClient, TestClient]


@pytest.fixture
def visitors(
    store: FakeChunkStore, folder: Path, model: FakeChatModel, jobs: FakeJobStore
) -> Visitors:
    """Anna, a manager, and Ben, who is in no group. Both use the same server."""
    service = make_service([], model, store=store, jobs=jobs, handbook_folder=folder)
    return visit(service, "anna"), visit(service, "ben")


def test_the_same_question_finds_only_what_each_may_read(
    visitors: Visitors, model: FakeChatModel
) -> None:
    anna, ben = visitors
    body = {"question": f"Dogs {SECRET}?"}
    for address in ("/api/v1/answers", "/api/v1/answers/stream"):
        assert "managers/pets.md" in anna.post(address, json=body).text
        assert SECRET in model.prompts[-1]
        assert "managers" not in ben.post(address, json=body).text
        assert SECRET not in model.prompts[-1].partition("QUESTION")[0]  # he typed it himself


def test_the_list_shows_only_what_each_may_read(visitors: Visitors, jobs: FakeJobStore) -> None:
    jobs.add("managers/new.md", is_removal=False)
    anna, ben = (one.get("/api/v1/documents").json() for one in visitors)
    assert [one["name"] for one in anna["documents"]] == [
        "managers/new.md",
        "managers/pets.md",
        "pets.md",
    ]
    assert anna["folders"] == [
        {"name": ".", "readers": ["everyone"]},
        {"name": "managers", "readers": ["managers"]},
    ]
    assert [one["name"] for one in ben["documents"]] == ["pets.md"]
    assert ben["folders"] == []
    assert "managers" not in json.dumps(ben)


def shown(reply: httpx2.Response, *names: str) -> tuple[int, str]:
    """The reply, without the names that the person has typed, and the number of the request."""
    text = reply.text
    for name in (*names, reply.headers["handbook-request"]):
        text = text.replace(name, "*")
    return reply.status_code, text


def test_a_hidden_folder_looks_as_if_it_did_not_exist(
    visitors: Visitors, store: FakeChunkStore, folder: Path, jobs: FakeJobStore
) -> None:
    anna, _ = visitors
    (folder / "people").mkdir()
    (folder / "people" / "plan.md").write_text(SECRET)
    store.set_rules({**RULES, "people": ("people",)})
    jobs.add("people/plan.md", is_removal=False)
    address = "/api/v1/documents"

    before = sorted(folder.rglob("*"))
    hidden, missing = (
        shown(anna.put(f"{address}/{name}/plan.md", content=b"x"), name)
        for name in ("people", "nothing")
    )
    assert hidden == missing == (422, missing[1])
    hidden, missing = (
        shown(anna.delete(f"{address}/{name}/plan.md"), name) for name in ("people", "nothing")
    )
    assert hidden == missing == (404, missing[1])
    assert sorted(folder.rglob("*")) == before
    assert (folder / "people" / "plan.md").read_text() == SECRET


def test_an_editor_adds_to_a_folder_that_they_may_read(
    visitors: Visitors, folder: Path, jobs: FakeJobStore
) -> None:
    anna, _ = visitors
    assert anna.put("/api/v1/documents/managers/new.md", content=b"x").status_code == 202
    assert (folder / "managers" / "new.md").read_bytes() == b"x"
    assert jobs.jobs() == {"managers/new.md": Job("managers/new.md", "waiting")}


def test_nobody_adds_to_a_main_folder_that_is_closed_for_them(
    visitors: Visitors, store: FakeChunkStore, folder: Path
) -> None:
    store.set_rules({"managers": ("managers",)})
    anna, _ = visitors
    reply = anna.put("/api/v1/documents/new.md", content=b"x")
    assert (reply.status_code, reply.json()["detail"]) == (
        422,
        "Please choose a folder for this document.",
    )
    assert not (folder / "new.md").exists()


def test_old_answers_disappear_with_the_right_to_read(
    visitors: Visitors, store: FakeChunkStore, model: FakeChatModel
) -> None:
    anna, _ = visitors
    conversation = anna.post("/api/v1/conversations").json()["id"]

    def ask(question: str) -> None:
        body = {"question": question, "conversation_id": conversation}
        assert anna.post("/api/v1/answers", json=body).status_code == 200

    def questions() -> list[str]:
        reply = anna.get(f"/api/v1/conversations/{conversation}").json()
        return [one["question"] for one in reply["exchanges"]]

    ask("Dogs?")  # the answer names only one piece, but the model got both
    # The rule changes. The old answer disappears, and the next question cannot use it either.
    store.set_rules({**RULES, "managers": ("nobody",)})
    assert questions() == []
    ask("And now?")
    assert "CONVERSATION" not in "".join(model.prompts[1:])  # nothing left to refer to
    assert questions() == ["And now?"]
    store.set_rules(RULES)
    assert questions() == ["Dogs?", "And now?"]

    # An answer that used an earlier one keeps its folders, also when its own pieces are public.
    ask("And then?")
    assert "CONVERSATION" in model.prompts[-2]
    with store.only_writer():
        store.remove("managers/pets.md")
    ask("And after that?")
    store.set_rules({**RULES, "managers": ("nobody",)})
    assert questions() == ["And now?"]


def test_without_rules_nobody_reads_and_the_server_is_not_ready(
    visitors: Visitors, store: FakeChunkStore
) -> None:
    store.set_rules({})
    for visitor in visitors:
        assert visitor.get("/api/v1/documents").json()["documents"] == []
        assert visitor.post("/api/v1/answers", json={"question": "Dogs?"}).status_code == 503
    assert visitors[0].get("/health/ready").status_code == 503


def test_missing_rules_say_what_to_do(store: FakeChunkStore) -> None:
    store.set_rules({})
    with pytest.raises(DatabaseError, match="handbook access"):
        check_searchable(store, Settings(embedding_model_name="test-model"))
