"""Only real files of the handbook folder are read, whatever somebody puts there."""

import os
from pathlib import Path

import pytest

from handbook_assistant.documents import read_document
from handbook_assistant.documents.opening import open_document
from handbook_assistant.errors import DocumentError
from handbook_assistant.ingestion import ingest, update_document
from handbook_assistant.settings import Settings
from support import FakeChunkStore, FakeEmbeddingModel

only_linux = pytest.mark.skipif(os.name != "posix", reason="Windows does not know this")


def link(place: Path, target: Path) -> None:
    try:
        place.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("Windows lets only some accounts create links")


@pytest.fixture
def secrets(tmp_path: Path) -> Path:
    """A folder that is none of the handbook's business."""
    secrets = tmp_path / "secrets"
    secrets.mkdir()
    (secrets / "password.txt").write_text("only for the worker")
    return secrets


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "handbook"
    folder.mkdir()
    (folder / "pets.md").write_text("Dogs only.")
    return folder


def test_a_link_to_a_file_is_not_read(folder: Path, secrets: Path) -> None:
    link(folder / "note.txt", secrets / "password.txt")
    settings, store = Settings(handbook_folder=folder), FakeChunkStore()
    report = ingest(settings, FakeEmbeddingModel(), store)
    assert report.added == ["pets.md"]
    assert "only a link" in report.failed["note.txt"]
    with pytest.raises(DocumentError, match="only a link"):
        read_document(folder / "note.txt", "note.txt", 1000)


def test_a_link_to_itself_does_not_stop_the_others(folder: Path) -> None:
    link(folder / "loop.txt", folder / "loop.txt")
    (folder / "zoo.md").write_text("Cats too.")
    report = ingest(Settings(handbook_folder=folder), FakeEmbeddingModel(), FakeChunkStore())
    assert report.added == ["pets.md", "zoo.md"]
    assert list(report.failed) == ["loop.txt"]


def test_a_link_to_a_folder_is_not_followed(folder: Path, secrets: Path) -> None:
    link(folder / "more", secrets)
    settings, store = Settings(handbook_folder=folder), FakeChunkStore()
    for name in ("more/password.txt", "../secrets/password.txt"):  # this is a job, not a search
        with store.only_writer(), pytest.raises(DocumentError, match="not really in the handbook"):
            update_document(
                settings,
                FakeEmbeddingModel(),
                store,
                name,
                may_remove=False,
                progress=lambda done, total: None,
            )
    assert store.everything() == []


@only_linux
def test_a_link_that_appears_at_the_last_moment(
    folder: Path, secrets: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    link(folder / "note.txt", secrets / "password.txt")
    monkeypatch.setattr(Path, "is_symlink", lambda path: False)  # when we looked, it was a file
    with pytest.raises(OSError, match="symbolic links"):
        open_document(folder / "note.txt")


@only_linux
def test_something_that_never_ends_is_not_read(folder: Path) -> None:
    # The type checker on Windows does not know this function.
    getattr(os, "mkfifo")(folder / "note.txt")  # noqa: B009
    with pytest.raises(DocumentError, match="not a normal file"):
        open_document(folder / "note.txt")
