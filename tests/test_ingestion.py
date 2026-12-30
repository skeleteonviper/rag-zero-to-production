"""Keeping the stored handbook the same as the documents in the folder."""

from pathlib import Path
from typing import Any

import pytest

from handbook_assistant.documents import loading
from handbook_assistant.embedding_model import Embedding, Progress
from handbook_assistant.errors import DocumentError, ModelError
from handbook_assistant.ingestion import IngestReport, ingest
from handbook_assistant.settings import Settings
from support import FakeChunkStore, FakeEmbeddingModel


@pytest.fixture
def store() -> FakeChunkStore:
    return FakeChunkStore()


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A handbook with three documents."""
    folder = tmp_path / "handbook"
    (folder / "rules").mkdir(parents=True)
    (folder / "pets.md").write_text("## Pets\nDogs only.")
    (folder / "coffee.txt").write_text("Coffee is free.")
    (folder / "rules" / "summer.txt").write_text("Closed in August.")
    return folder


def settings_for(folder: Path, **change: Any) -> Settings:
    values: dict[str, Any] = {"handbook_folder": folder, "embedding_model_name": "a-model"}
    return Settings(**(values | change))


def run(folder: Path, store: FakeChunkStore, **change: Any) -> IngestReport:
    return ingest(settings_for(folder, **change), FakeEmbeddingModel(), store)


def test_first_run_adds_everything(folder: Path, store: FakeChunkStore) -> None:
    report = run(folder, store)
    assert report.added == ["coffee.txt", "pets.md", "rules/summer.txt"]
    assert [chunk.text for chunk in store.everything()] == [
        "Coffee is free.",
        "Pets\nDogs only.",
        "Closed in August.",
    ]


def test_second_run_has_nothing_to_do(folder: Path, store: FakeChunkStore) -> None:
    run(folder, store)
    model = FakeEmbeddingModel()
    report = ingest(settings_for(folder), model, store)
    assert len(report.unchanged) == 3
    assert model.document_calls == 0


def test_only_the_changed_document_is_prepared_again(folder: Path, store: FakeChunkStore) -> None:
    run(folder, store)
    (folder / "pets.md").write_text("## Pets\nCats only.")
    report = run(folder, store)
    assert (report.changed, len(report.unchanged)) == (["pets.md"], 2)
    texts = [chunk.text for chunk in store.everything()]
    assert "Pets\nCats only." in texts
    assert "Pets\nDogs only." not in texts


def test_deleted_document_disappears_from_search(folder: Path, store: FakeChunkStore) -> None:
    run(folder, store)
    (folder / "pets.md").unlink()
    assert run(folder, store).removed == ["pets.md"]
    assert not any("Dogs" in chunk.text for chunk in store.everything())


def test_moved_document_is_stored_once(folder: Path, store: FakeChunkStore) -> None:
    run(folder, store)
    (folder / "pets.md").rename(folder / "rules" / "pets.md")
    report = run(folder, store)
    assert (report.removed, report.added) == (["pets.md"], ["rules/pets.md"])
    assert len(store.everything()) == 3


@pytest.mark.parametrize(
    "change",
    [
        {"embedding_model_name": "other-model"},
        {"chunk_characters": 300},
        {"handbook_language": "german"},
    ],
)
def test_new_settings_prepare_everything_again(
    folder: Path, store: FakeChunkStore, change: dict[str, Any]
) -> None:
    run(folder, store)
    assert len(run(folder, store, **change).changed) == 3


def test_broken_document_keeps_its_old_version(folder: Path, store: FakeChunkStore) -> None:
    run(folder, store)
    (folder / "coffee.txt").write_bytes(b"\xff\xfe\xfa")
    (folder / "pets.md").write_text("## Pets\nCats only.")
    report = run(folder, store)
    assert "UTF-8" in report.failed["coffee.txt"]
    assert report.changed == ["pets.md"]  # the others go on
    assert "Coffee is free." in [chunk.text for chunk in store.everything()]


def test_old_version_goes_when_search_can_no_longer_use_it(
    folder: Path, store: FakeChunkStore
) -> None:
    run(folder, store)
    (folder / "coffee.txt").write_bytes(b"\xff\xfe\xfa")
    report = run(folder, store, embedding_model_name="other-model")
    assert store.embedding_models() == {"other-model"}
    assert report.removed == ["coffee.txt"]
    assert "old version was removed" in report.failed["coffee.txt"]


class TiredModel(FakeEmbeddingModel):
    """Prepares two documents, then fails."""

    def embed_documents(
        self, texts: list[str], progress: Progress = lambda ready: None
    ) -> list[Embedding]:
        if self.document_calls == 2:
            raise ModelError("The model is asleep.")
        return super().embed_documents(texts, progress)


def test_next_run_continues_after_the_model_failed(folder: Path, store: FakeChunkStore) -> None:
    settings = settings_for(folder)
    with pytest.raises(ModelError):
        ingest(settings, TiredModel(), store)
    report = ingest(settings, FakeEmbeddingModel(), store)
    assert (len(report.unchanged), len(report.added)) == (2, 1)


def test_next_run_also_continues_when_everything_was_asked(
    folder: Path, store: FakeChunkStore
) -> None:
    run(folder, store)
    with pytest.raises(ModelError):
        ingest(settings_for(folder), TiredModel(), store, everything=True)
    assert len(store.everything()) == 3  # people can still search the old version
    report = run(folder, store)
    assert (len(report.unchanged), len(report.changed)) == (2, 1)


def test_deleted_documents_go_first(folder: Path, store: FakeChunkStore) -> None:
    run(folder, store)
    (folder / "rules" / "summer.txt").unlink()  # the last one
    for number in range(3):
        (folder / f"{number}.txt").write_text("New rule.")
    shown: list[tuple[str, str]] = []
    with pytest.raises(ModelError):
        ingest(
            settings_for(folder),
            TiredModel(),
            store,
            progress=lambda what, name: shown.append((what, name)),
        )
    assert "rules/summer.txt" not in store.documents()
    assert shown == [("removed", "rules/summer.txt"), ("added", "0.txt"), ("added", "1.txt")]


def test_document_that_disappears_during_the_run(
    folder: Path, store: FakeChunkStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {"lost.txt": folder / "lost.txt", "pets.md": folder / "pets.md"}
    monkeypatch.setattr("handbook_assistant.ingestion.find_documents", lambda _: files)
    report = run(folder, store)
    assert report.failed == {"lost.txt": "The file cannot be opened."}
    assert report.added == ["pets.md"]


def test_file_name_that_is_not_text_does_not_stop_the_others(
    folder: Path, store: FakeChunkStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {"Geh\udce4lter.txt": folder / "coffee.txt", "pets.md": folder / "pets.md"}
    monkeypatch.setattr("handbook_assistant.ingestion.find_documents", lambda _: files)
    report = run(folder, store)
    assert "Rename the file" in report.failed["Geh\udce4lter.txt"]
    assert report.added == ["pets.md"]


def test_empty_document_is_not_prepared_every_time(folder: Path, store: FakeChunkStore) -> None:
    (folder / "empty.txt").write_text("")
    run(folder, store)
    assert len(run(folder, store).unchanged) == 4


def test_everything_can_be_prepared_again(folder: Path, store: FakeChunkStore) -> None:
    run(folder, store)
    report = ingest(settings_for(folder), FakeEmbeddingModel(), store, everything=True)
    assert len(report.changed) == 3


def test_empty_folder_does_not_delete_the_handbook(folder: Path, store: FakeChunkStore) -> None:
    run(folder, store)
    for path in folder.rglob("*.*"):
        path.unlink()
    with pytest.raises(DocumentError, match="No documents"):
        run(folder, store)
    assert len(store.everything()) == 3


def test_many_missing_documents_need_a_clear_yes(tmp_path: Path, store: FakeChunkStore) -> None:
    for number in range(6):
        (tmp_path / f"{number}.txt").write_text(f"Rule {number}")
    run(tmp_path, store)
    for number in range(4):
        (tmp_path / f"{number}.txt").unlink()
    with pytest.raises(DocumentError, match="4 of 6 stored documents"):
        run(tmp_path, store)
    assert len(store.everything()) == 6

    settings = settings_for(tmp_path)
    assert len(ingest(settings, FakeEmbeddingModel(), store, remove_many=True).removed) == 4


def test_a_document_that_is_too_long_is_refused(
    folder: Path, store: FakeChunkStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(loading, "MOST_PIECES", 1)
    run(folder, store)
    (folder / "pets.md").write_text("## Pets\nDogs only.\n## Cats\nNever.")
    report = run(folder, store)
    assert "too long: 2 pieces, and the limit is 1" in report.failed["pets.md"]
    assert "Pets\nDogs only." in [chunk.text for chunk in store.everything()]  # the old one stays


def test_a_document_with_a_secret_key_leaves_the_search(
    folder: Path, store: FakeChunkStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = "gh" + "p_" + "a1" * 18
    # The old version is from the time when we did not look for keys, so it must go too.
    monkeypatch.setattr("handbook_assistant.ingestion.has_secret_key", lambda text: False)
    (folder / "pets.md").write_text(f"The key is {key}.")
    run(folder, store)
    monkeypatch.undo()
    (folder / "pets.md").write_text(f"## Pets\nDogs only.\n## Robot\nUse {key}.")
    report = run(folder, store)
    assert "secret key, in pets.md > Robot" in report.failed["pets.md"]
    assert key not in report.failed["pets.md"]
    assert "pets.md" not in store.documents()
    assert len(report.unchanged) == 2
