"""Adding, replacing and deleting files in the handbook folder."""

import os
from contextlib import ExitStack, nullcontext
from pathlib import Path
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from handbook_assistant.access import EVERYONE, MAIN_FOLDER, Reader
from handbook_assistant.chunk_store import StoredDocument
from handbook_assistant.document_library import UPLOADS_AT_ONCE, DocumentLibrary
from handbook_assistant.embedding_model import Embedding, Progress
from handbook_assistant.errors import (
    DatabaseError,
    DocumentNameError,
    DocumentTooLargeError,
    SameNameError,
    StorageError,
    UnknownDocumentError,
)
from handbook_assistant.settings import Settings
from handbook_assistant.worker import work_once
from support import FakeChunkStore, FakeEmbeddingModel, FakeJobStore

GUEST = Reader(frozenset())  # may read what everyone may


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "handbook"
    (folder / "rules").mkdir(parents=True)
    (folder / "pets.md").write_text("Dogs only.")
    return folder


@pytest.fixture
def store() -> FakeChunkStore:
    store = FakeChunkStore()
    store.set_rules({MAIN_FOLDER: (EVERYONE,), "rules": (EVERYONE,), "missing": (EVERYONE,)})
    with store.only_writer():
        store.replace("pets.md", StoredDocument("fingerprint", "a-model"), [], [], "english")
    return store


@pytest.fixture
def jobs() -> FakeJobStore:
    return FakeJobStore()


@pytest.fixture
def library(folder: Path, store: FakeChunkStore, jobs: FakeJobStore) -> DocumentLibrary:
    settings = Settings(handbook_folder=folder, upload_megabytes=1)
    return DocumentLibrary(settings, lambda: nullcontext(store), lambda: nullcontext(jobs))


def test_only_folders_that_exist_are_offered(library: DocumentLibrary) -> None:
    assert library.folders(GUEST) == {MAIN_FOLDER: (EVERYONE,), "rules": (EVERYONE,)}


def test_the_rules_count_again_when_a_document_has_arrived(
    library: DocumentLibrary, store: FakeChunkStore, folder: Path, jobs: FakeJobStore
) -> None:
    (folder / "rules" / "bands.md").write_text("Old")
    for name in ("rules/bands.md", "rules/Bands.md"):  # the second would name the first
        store.set_rules({"rules": (EVERYONE,)})
        with (
            pytest.raises(DocumentNameError, match='has no folder "rules"'),
            library.receive(GUEST, name) as upload,
        ):
            upload.write(b"New")
            store.set_rules({"rules": ("bosses",)})
    assert (folder / "rules" / "bands.md").read_text() == "Old"
    assert jobs.jobs() == {}


def send(library: DocumentLibrary, name: str, content: bytes = b"New rule.") -> None:
    with library.receive(GUEST, name) as upload:
        for start in range(0, len(content), 400_000):
            upload.write(content[start : start + 400_000])


def files(folder: Path) -> list[str]:
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*.*"))


@pytest.mark.parametrize("name", ["new.txt", "pets.md", "rules/Été 2026 (v2).PDF"])
def test_new_document_is_in_the_folder_and_on_the_list(
    library: DocumentLibrary, folder: Path, jobs: FakeJobStore, name: str
) -> None:
    send(library, name)
    assert (folder / name).read_bytes() == b"New rule."
    assert files(folder) == sorted({"pets.md", name})  # no hidden file is left
    assert [(job.document, job.is_removal) for job in jobs.jobs().values()] == [(name, False)]


@pytest.mark.parametrize(
    "name",
    [
        "",
        "../secret.txt",
        "/secret.txt",
        "rules/../../secret.txt",
        "rules//new.txt",
        "..\\secret.txt",
        "C:\\secret.txt",
        "C:secret.txt",
        "new.txt:hidden.txt",
        ".hidden.txt",
        "rules/.upload-1.txt",
        "~$open.docx",
        "new\n.txt",
        "new\0.txt",
        "new\u202etxt.pdf",  # turns the direction of the text around, to hide the real ending
        "new\udce4.txt",
        "new.txt.",
        "new .txt/a.txt ",
        "con.txt",
        "rules/LPT1.md",
        "program.exe",
        "txt",
        "missing/new.txt",
        "Rules/new.txt",  # the folder is "rules", and Windows would accept both
        "pets.md/new.txt",
        "é" * 100 + ".txt",
    ],
)
def test_unsafe_names_are_refused(library: DocumentLibrary, folder: Path, name: str) -> None:
    before = sorted(folder.parent.rglob("*"))
    with pytest.raises(DocumentNameError):
        send(library, name)
    assert sorted(folder.parent.rglob("*")) == before


def test_link_to_another_folder_is_refused(
    library: DocumentLibrary, folder: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        (folder / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Windows only allows links to some people.")
    with pytest.raises(DocumentNameError):
        send(library, "link/new.txt")
    assert list(outside.iterdir()) == []


def test_two_spellings_of_a_name_are_not_two_documents(
    library: DocumentLibrary, folder: Path
) -> None:
    with pytest.raises(SameNameError, match=r'"pets\.md"'):
        send(library, "Pets.MD")
    assert files(folder) == ["pets.md"]
    assert (folder / "pets.md").read_text() == "Dogs only."
    # macOS writes "é" with two signs.
    send(library, "cafe\u0301.txt")
    assert files(folder) == ["caf\u00e9.txt", "pets.md"]


def test_file_that_was_copied_from_a_mac_can_be_replaced(
    library: DocumentLibrary, folder: Path, jobs: FakeJobStore
) -> None:
    (folder / "cafe\u0301.txt").write_text("Old")
    send(library, "caf\u00e9.txt")
    assert (folder / "cafe\u0301.txt").read_text() == "New rule."
    assert list(jobs.jobs()) == ["cafe\u0301.txt"]
    # If both are there, the exact name wins.
    (folder / "caf\u00e9.txt").write_text("Old")
    send(library, "caf\u00e9.txt", b"Newest rule.")
    assert (folder / "caf\u00e9.txt").read_text() == "Newest rule."
    assert (folder / "cafe\u0301.txt").read_text() == "New rule."


@pytest.mark.parametrize(
    ("content", "error"),
    [(b"", DocumentNameError), (b"x" * 1_000_001, DocumentTooLargeError)],
)
def test_refused_content_changes_nothing(
    library: DocumentLibrary,
    folder: Path,
    jobs: FakeJobStore,
    content: bytes,
    error: type[Exception],
) -> None:
    with pytest.raises(error):
        send(library, "pets.md", content)
    assert (folder / "pets.md").read_text() == "Dogs only."
    assert (files(folder), jobs.jobs()) == (["pets.md"], {})


def test_largest_allowed_document(library: DocumentLibrary, folder: Path) -> None:
    send(library, "large.txt", b"x" * 1_000_000)
    assert (folder / "large.txt").stat().st_size == 1_000_000


def test_person_who_leaves_changes_nothing(library: DocumentLibrary, folder: Path) -> None:
    with pytest.raises(ConnectionError), library.receive(GUEST, "pets.md") as upload:
        upload.write(b"Half a ru")
        assert (folder / "pets.md").read_text() == "Dogs only."
        raise ConnectionError
    assert (files(folder), (folder / "pets.md").read_text()) == (["pets.md"], "Dogs only.")


def test_full_disk_is_explained(
    library: DocumentLibrary, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (
        pytest.raises(StorageError, match="No space left"),
        library.receive(GUEST, "pets.md") as upload,
    ):
        disk = SimpleNamespace(write=Mock(side_effect=[2, OSError(28, "No space left on device")]))
        monkeypatch.setattr(upload, "file", disk)
        upload.write(b"New rule.")
    assert disk.write.call_args_list == [call(b"New rule."), call(b"w rule.")]
    assert (files(folder), (folder / "pets.md").read_text()) == (["pets.md"], "Dogs only.")


def test_the_last_space_on_the_disk_is_for_the_database(
    library: DocumentLibrary, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    free = 1000 * 10**6 + UPLOADS_AT_ONCE * 10**6  # what we keep, and four of the largest documents
    for missing, expected in ((0, ["new.txt", "pets.md"]), (1, ["new.txt", "pets.md"])):
        disk = SimpleNamespace(free=free - missing)
        monkeypatch.setattr("shutil.disk_usage", lambda path, disk=disk: disk)
        if missing:
            with pytest.raises(StorageError, match="almost full"):
                send(library, "another.txt")
        else:
            send(library, "new.txt")
        assert files(folder) == expected


def test_only_some_documents_arrive_at_the_same_moment(library: DocumentLibrary) -> None:
    with ExitStack() as together:
        for number in range(UPLOADS_AT_ONCE):
            together.enter_context(library.receive(GUEST, f"{number}.txt")).write(b"New")
        with pytest.raises(StorageError, match="same moment"):
            send(library, "one-more.txt")
    for number in range(UPLOADS_AT_ONCE + 1):  # a place is free again, also after a mistake
        with pytest.raises(DocumentNameError):
            send(library, f"{number}.exe")
    send(library, "one-more.txt")


def test_problem_at_the_end_is_explained(
    library: DocumentLibrary, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("os.fsync", full)
    with pytest.raises(StorageError, match="No space left"):
        send(library, "pets.md")
    assert (files(folder), (folder / "pets.md").read_text()) == (["pets.md"], "Dogs only.")


def test_missing_handbook_folder(
    library: DocumentLibrary, folder: Path, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    folder.rename(folder.parent / "elsewhere")
    with pytest.raises(StorageError, match="cannot be opened"):
        send(library, "new.txt")
    # Otherwise the file, and with it the deleted rule, would come back with the network drive.
    with pytest.raises(StorageError, match="cannot be opened"):
        library.delete(GUEST, "pets.md")
    assert jobs.jobs() == {}
    assert list(store.documents()) == ["pets.md"]


def test_folder_that_disappears_during_an_upload(library: DocumentLibrary, folder: Path) -> None:
    with pytest.raises(StorageError), library.receive(GUEST, "rules/new.txt") as upload:
        upload.write(b"New rule.")
        upload.file.close()  # Windows does not move a folder with an open file
        os.unlink(next((folder / "rules").iterdir()))
        (folder / "rules").rmdir()


def test_server_starts_without_the_folder(
    library: DocumentLibrary, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "rglob", Mock(side_effect=OSError("Host is down")))
    library.remove_leftovers()


def test_old_leftovers_are_deleted(library: DocumentLibrary, folder: Path) -> None:
    old, new = folder / "rules" / ".upload-old", folder / ".upload-new"
    for path in (old, new):
        path.write_text("Half a rule")
    os.utime(old, (0, 0))
    library.remove_leftovers()
    assert (old.exists(), new.exists()) == (False, True)  # the new one may still be arriving


def test_delete_removes_the_file_and_asks_the_worker(
    library: DocumentLibrary, folder: Path, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    library.delete(GUEST, "pets.md")
    library.delete(GUEST, "pets.md")  # for example because the first reply was lost
    assert files(folder) == []
    assert store.documents() == {}  # at once, without waiting for the worker
    assert jobs.jobs()["pets.md"].is_removal


def test_fast_worker_does_not_bring_a_deleted_document_back(
    library: DocumentLibrary, folder: Path, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    settings = Settings(handbook_folder=folder, embedding_model_name="a-model")

    class Model(FakeEmbeddingModel):
        """While the worker prepares the document, the rest of the delete happens."""

        def embed_documents(
            self, texts: list[str], progress: Progress = lambda ready: None
        ) -> list[Embedding]:
            embeddings = super().embed_documents(texts, progress)
            rest_of_delete()
            return embeddings

    add = jobs.add

    def add_and_start(document: str, *, is_removal: bool) -> None:
        add(document, is_removal=is_removal)
        jobs.add = add  # type: ignore[method-assign]
        thread.start()  # the worker takes the job before the file is gone
        assert prepared.wait(20)

    prepared, deleted = Event(), Event()

    def rest_of_delete() -> None:
        prepared.set()
        assert deleted.wait(20)

    thread = Thread(target=work_once, args=(settings, Model(), store, jobs))
    jobs.add = add_and_start  # type: ignore[method-assign]
    library.delete(GUEST, "pets.md")
    deleted.set()
    thread.join(20)
    assert list(store.documents()) == ["pets.md"]  # it came back for a moment
    assert work_once(settings, FakeEmbeddingModel(), store, jobs)
    assert (store.documents(), jobs.jobs()) == ({}, {})


def test_delete_works_when_the_file_is_already_gone(
    library: DocumentLibrary, folder: Path, jobs: FakeJobStore
) -> None:
    (folder / "pets.md").unlink()
    library.delete(GUEST, "pets.md")
    assert jobs.jobs()["pets.md"].is_removal


@pytest.mark.parametrize("name", ["other.md", "PETS.md", "../notes.txt", "rules/../pets.md", ""])
def test_only_known_documents_can_be_deleted(
    library: DocumentLibrary, folder: Path, name: str
) -> None:
    (folder.parent / "notes.txt").write_text("Private")
    with pytest.raises(UnknownDocumentError):
        library.delete(GUEST, name)
    assert (folder / "pets.md").exists()
    assert (folder.parent / "notes.txt").exists()


def test_failed_job_store_is_an_error_for_the_person(
    library: DocumentLibrary, jobs: FakeJobStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(*_: object, **__: object) -> None:
        raise DatabaseError("down")

    monkeypatch.setattr(jobs, "add", down)
    with pytest.raises(DatabaseError):
        send(library, "new.txt")


def test_list_shows_stored_documents_and_open_work(
    library: DocumentLibrary, jobs: FakeJobStore
) -> None:
    send(library, "Arrival.txt")
    jobs.add("pets.md", is_removal=False)
    shown = library.documents(GUEST)
    assert list(shown) == ["Arrival.txt", "pets.md"]
    assert [(job and job.status, in_search) for job, in_search in shown.values()] == [
        ("waiting", False),
        ("waiting", True),
    ]
