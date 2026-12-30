"""Reading in a process of its own: whatever a document does there, we go on."""

import logging
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from handbook_assistant.documents import ReadingProcess, reading_process
from handbook_assistant.errors import DocumentError, UnreadableFileError
from pdf_file import PdfPage, save_pdf


@pytest.fixture
def reading() -> Iterator[ReadingProcess]:
    with ReadingProcess() as reading:
        yield reading


def nothing() -> None:
    """There is nothing else to do while we wait."""


@pytest.fixture
def endless(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A real PDF that takes much longer to read than these tests wait."""
    monkeypatch.setattr(reading_process, "LOOK_AROUND_SECONDS", 0.05)
    page = PdfPage()
    page.commands = ["BT /F1 11 Tf 60 700 Td (word) Tj ET"] * 200_000
    return save_pdf(tmp_path / "endless.pdf", page)


def test_reads_several_documents_with_their_warnings_and_problems(
    reading: ReadingProcess, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "a.md").write_text("## Dogs\nOn Fridays.<!-- x -->", encoding="utf-8")
    (tmp_path / "b.pdf").write_bytes(b"not a PDF")
    with caplog.at_level(logging.WARNING):
        (chunk,) = reading.read(tmp_path / "a.md", "a.md", 1000, nothing)
    assert (chunk.source, chunk.text) == ("a.md > Dogs", "Dogs\nOn Fridays.")
    assert "a.md: it has hidden comments" in caplog.text
    with pytest.raises(DocumentError, match="not a real PDF"):
        reading.read(tmp_path / "b.pdf", "b.pdf", 1000, nothing)
    with pytest.raises(UnreadableFileError):  # keeps its kind, because then we try again later
        reading.read(tmp_path / "missing.md", "missing.md", 1000, nothing)

    caplog.clear()
    (tmp_path / "c.md").write_text("Tea.", encoding="utf-8")
    assert reading.read(tmp_path / "c.md", "c.md", 1000, nothing)[0].text == "Tea."
    assert caplog.text == ""  # the old warning does not come again


def test_a_document_that_takes_too_long_is_given_up(
    reading: ReadingProcess, endless: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reading_process, "LONGEST_SECONDS", 0.2)
    started = time.monotonic()
    with pytest.raises(DocumentError, match="Reading it took more than"):
        reading.read(endless, endless.name, 1000, nothing)
    assert time.monotonic() - started < 10

    # The next document gets a new process.
    monkeypatch.setattr(reading_process, "LONGEST_SECONDS", 60)
    (endless.parent / "a.md").write_text("Tea.", encoding="utf-8")
    assert reading.read(endless.parent / "a.md", "a.md", 1000, nothing)


def test_we_can_stop_in_the_middle_of_a_document(reading: ReadingProcess, endless: Path) -> None:
    calls = 0

    def somebody_has_deleted_it() -> None:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise RuntimeError("deleted")

    with pytest.raises(RuntimeError, match="deleted"):
        reading.read(endless, endless.name, 1000, somebody_has_deleted_it)
    assert reading._child is None  # it does not go on with the work of nobody


def test_a_document_that_ends_the_process_is_explained(
    reading: ReadingProcess, endless: Path
) -> None:
    def no_memory_left() -> None:
        assert reading._child
        reading._child.kill()

    with pytest.raises(DocumentError, match="needs too much memory or is damaged"):
        reading.read(endless, endless.name, 1000, no_memory_left)


def test_the_next_document_is_not_blamed_for_a_lost_process(
    reading: ReadingProcess, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a.md").write_text("Tea.", encoding="utf-8")
    assert reading.read(tmp_path / "a.md", "a.md", 1000, nothing)
    assert reading._child
    reading._child.kill()
    reading._child.join()
    assert reading.read(tmp_path / "a.md", "a.md", 1000, nothing)

    def no_room(process: object) -> None:
        raise OSError("no memory")

    reading._child.kill()
    reading._child.join()
    monkeypatch.setattr("multiprocessing.context.SpawnProcess.start", no_room)
    with pytest.raises(UnreadableFileError, match="no room"):  # so we try again later
        reading.read(tmp_path / "a.md", "a.md", 1000, nothing)


def test_the_process_ends_when_the_program_is_killed(endless: Path) -> None:
    """Then nobody can tell it to stop. It must not go on for ever, once for each restart."""
    program = (
        "import sys; from pathlib import Path\n"
        "from handbook_assistant.documents import ReadingProcess, reading_process\n"
        "reading_process.LOOK_AROUND_SECONDS = 0.05\n"
        "if __name__ == '__main__':\n"
        "    with ReadingProcess() as reading:\n"
        "        show = lambda: print(reading._child.pid, flush=True)\n"
        "        reading.read(Path(sys.argv[1]), 'endless.pdf', 1000, show)\n"
    )
    command = [sys.executable, "-c", program, str(endless)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as parent:  # noqa: S603
        assert parent.stdout
        assert int(parent.stdout.readline())
        parent.kill()
        # Both processes hold the other end of this line. It is closed when both are gone.
        started = time.monotonic()
        parent.stdout.read()
        assert time.monotonic() - started < 5


def test_nothing_is_left_at_the_end(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("Tea.", encoding="utf-8")
    with ReadingProcess() as reading:
        reading.read(tmp_path / "a.md", "a.md", 1000, nothing)
        child = reading._child
        assert child
        assert child.is_alive()
    assert not child.is_alive()
