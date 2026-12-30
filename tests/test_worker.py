"""Preparing documents in the background, and what happens when something goes wrong."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from handbook_assistant import worker
from handbook_assistant.documents import READERS, Chunk
from handbook_assistant.embedding_model import Embedding, Progress
from handbook_assistant.errors import DatabaseError, ModelError, OtherWriterError
from handbook_assistant.settings import Settings
from handbook_assistant.worker import MOST_ATTEMPTS, WAITING_SECONDS, work, work_once
from support import FakeChunkStore, FakeEmbeddingModel, FakeJobStore


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "handbook"
    folder.mkdir()
    (folder / "pets.md").write_text("## Pets\nDogs only.")
    return folder


@pytest.fixture
def settings(folder: Path) -> Settings:
    return Settings(handbook_folder=folder, embedding_model_name="a-model")


@pytest.fixture
def store() -> FakeChunkStore:
    return FakeChunkStore()


@pytest.fixture
def jobs() -> FakeJobStore:
    jobs = FakeJobStore()
    jobs.add("pets.md", is_removal=False)
    return jobs


class BrokenModel(FakeEmbeddingModel):
    """Fails as often as the test wants."""

    def __init__(self, error: Exception) -> None:
        super().__init__()
        self._error = error

    def embed_documents(
        self, texts: list[str], progress: Progress = lambda ready: None
    ) -> list[Embedding]:
        raise self._error


def texts(store: FakeChunkStore) -> list[str]:
    return [chunk.text for chunk in store.everything()]


def test_document_is_prepared_and_the_job_goes(
    settings: Settings, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    assert work_once(settings, FakeEmbeddingModel(), store, jobs)
    assert texts(store) == ["Pets\nDogs only."]
    assert jobs.jobs() == {}
    assert jobs.shown == [("pets.md", 0, 1), ("pets.md", 1, 1)]
    assert not work_once(settings, FakeEmbeddingModel(), store, jobs)


def test_doing_a_job_twice_does_no_harm(
    settings: Settings, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    model = FakeEmbeddingModel()
    work_once(settings, model, store, jobs)
    jobs.add("pets.md", is_removal=False)
    work_once(settings, model, store, jobs)
    assert model.document_calls == 1  # the same file is not prepared again
    assert len(texts(store)) == 1


def test_deleted_document_leaves_the_search(
    folder: Path, settings: Settings, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    work_once(settings, FakeEmbeddingModel(), store, jobs)
    (folder / "pets.md").unlink()
    for _ in range(2):  # a second time does no harm either
        jobs.add("pets.md", is_removal=True)
        work_once(settings, FakeEmbeddingModel(), store, jobs)
        assert (texts(store), jobs.jobs()) == ([], {})


def test_missing_network_drive_never_deletes_a_document(
    folder: Path, settings: Settings, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    work_once(settings, FakeEmbeddingModel(), store, jobs)
    jobs.add("pets.md", is_removal=False)
    (folder / "pets.md").unlink()
    work_once(settings, FakeEmbeddingModel(), store, jobs)
    assert texts(store) == ["Pets\nDogs only."]
    assert jobs.jobs()["pets.md"].status == "waiting"


def test_damaged_document_is_not_tried_again(
    folder: Path, settings: Settings, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    work_once(settings, FakeEmbeddingModel(), store, jobs)
    jobs.add("pets.md", is_removal=False)
    (folder / "pets.md").write_bytes(b"\xff\xfe\xfa")
    work_once(settings, FakeEmbeddingModel(), store, jobs)
    job = jobs.jobs()["pets.md"]
    assert (job.status, job.attempts) == ("failed", 1)
    assert "UTF-8" in job.problem
    assert texts(store) == ["Pets\nDogs only."]  # an old rule is better than no rule
    assert not work_once(settings, FakeEmbeddingModel(), store, jobs)


@pytest.mark.parametrize("error", [ModelError("Secret address"), RuntimeError("A mistake")])
def test_failure_is_tried_again_with_longer_and_longer_pauses(
    settings: Settings, store: FakeChunkStore, jobs: FakeJobStore, error: Exception
) -> None:
    model = BrokenModel(error)
    for attempt, seconds in enumerate(WAITING_SECONDS, 1):
        assert work_once(settings, model, store, jobs)
        job = jobs.jobs()["pets.md"]
        assert (job.status, job.attempts, jobs.pauses["pets.md"]) == ("waiting", attempt, seconds)
        assert job.problem == worker.NOT_YET  # the details are only in the log
        assert not work_once(settings, model, store, jobs)  # not before the pause is over
        jobs.pauses.clear()
    work_once(settings, model, store, jobs)
    job = jobs.jobs()["pets.md"]
    assert (job.status, job.attempts, job.problem) == ("failed", MOST_ATTEMPTS, worker.GIVEN_UP)


def test_other_documents_go_on(
    folder: Path, settings: Settings, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    work_once(settings, BrokenModel(ModelError("Down")), store, jobs)
    (folder / "coffee.txt").write_text("Coffee is free.")
    jobs.add("coffee.txt", is_removal=False)
    work_once(settings, FakeEmbeddingModel(), store, jobs)
    assert texts(store) == ["Coffee is free."]


def test_document_that_stops_the_worker_every_time_is_given_up(
    settings: Settings, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    for _ in range(MOST_ATTEMPTS):
        assert jobs.take()  # it starts, and then the program disappears
    model = FakeEmbeddingModel()
    work_once(settings, model, store, jobs)
    assert jobs.jobs()["pets.md"].status == "failed"
    assert model.document_calls == 0


def test_file_that_is_in_use_is_tried_again(
    settings: Settings,
    store: FakeChunkStore,
    jobs: FakeJobStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def in_use(path: Path) -> None:
        raise PermissionError("Another program uses this file")

    monkeypatch.setitem(READERS, ".md", in_use)
    work_once(settings, FakeEmbeddingModel(), store, jobs)
    assert jobs.jobs()["pets.md"].status == "waiting"


def test_new_version_during_the_work_is_prepared_too(
    folder: Path, settings: Settings, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    class Interrupted(FakeEmbeddingModel):
        def embed_documents(
            self, texts: list[str], progress: Progress = lambda ready: None
        ) -> list[Embedding]:
            if not self.document_calls:
                (folder / "pets.md").write_text("## Pets\nCats only.")
                jobs.add("pets.md", is_removal=False)
            return super().embed_documents(texts, progress)

    model = Interrupted()
    work_once(settings, model, store, jobs)
    assert texts(store) == []  # the worker stops with the old version at once
    assert jobs.jobs()["pets.md"].status == "waiting"
    work_once(settings, model, store, jobs)
    assert (texts(store), jobs.jobs()) == (["Pets\nCats only."], {})


def test_other_embedding_model_never_mixes_with_the_stored_one(
    settings: Settings, store: FakeChunkStore, jobs: FakeJobStore, folder: Path
) -> None:
    work_once(settings, FakeEmbeddingModel(), store, jobs)
    other = settings.model_copy(update={"embedding_model_name": "other-model"})
    jobs.add("pets.md", is_removal=False)
    work_once(other, FakeEmbeddingModel(), store, jobs)
    assert store.embedding_models() == {"a-model"}
    assert jobs.jobs()["pets.md"].status == "waiting"
    # But a deleted rule goes in any case.
    (folder / "pets.md").unlink()
    jobs.add("pets.md", is_removal=True)
    work_once(other, FakeEmbeddingModel(), store, jobs)
    assert texts(store) == []


def test_only_one_program_changes_the_handbook(settings: Settings, jobs: FakeJobStore) -> None:
    class BusyStore(FakeChunkStore):
        @contextmanager
        def only_writer(self) -> Iterator[None]:
            raise OtherWriterError
            yield

    assert not work_once(settings, FakeEmbeddingModel(), BusyStore(), jobs)
    assert jobs.jobs()["pets.md"].attempts == 0


def test_worker_waits_for_the_database(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def no_database(_: Settings) -> None:
        raise DatabaseError("The database is down.")

    monkeypatch.setattr(worker, "connect", no_database)
    pauses = stop_after(2, monkeypatch)
    with pytest.raises(KeyboardInterrupt):
        work(settings, FakeEmbeddingModel())
    assert pauses == [worker.DATABASE_SECONDS] * 2
    assert "The database is down. Trying again in 10 seconds." in caplog.text


def stop_after(times: int, monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Do not really wait, and press Ctrl+C at the last pause. Returns the pauses."""
    pauses: list[float] = []

    def sleep(seconds: float) -> None:
        pauses.append(seconds)
        if len(pauses) == times:
            raise KeyboardInterrupt

    monkeypatch.setattr("handbook_assistant.worker.time.sleep", sleep)
    return pauses


def test_rules_and_newer_work_are_noticed_while_a_document_is_read(
    settings: Settings, store: FakeChunkStore, jobs: FakeJobStore
) -> None:
    looked: list[bool] = []

    def slow_reader(path: Path, name: str, limit: int, waiting: Callable[[], None]) -> list[Chunk]:
        waiting()
        jobs.add("pets.md", is_removal=False)  # somebody uploads it again
        waiting()
        raise AssertionError("This went on with a document that nobody needs.")

    assert work_once(
        settings, FakeEmbeddingModel(), store, jobs, lambda: looked.append(True), slow_reader
    )
    assert looked == [True, True]
    assert jobs.jobs()["pets.md"].status == "waiting"
