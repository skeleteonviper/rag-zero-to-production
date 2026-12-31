"""Change the documents in the handbook folder, and ask the worker to prepare them.

Everything here is quick, whatever the size of the document. The slow part is in worker.py.
"""

import logging
import os
import re
import shutil
import tempfile
import threading
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, suppress
from pathlib import Path
from typing import BinaryIO

from handbook_assistant.access import MAIN_FOLDER, Reader, Rules, folder_of
from handbook_assistant.chunk_store import ChunkStore
from handbook_assistant.documents import READERS
from handbook_assistant.errors import (
    DocumentNameError,
    DocumentTooLargeError,
    SameNameError,
    StorageError,
    UnknownDocumentError,
)
from handbook_assistant.job_store import Backlog, Job, JobStore
from handbook_assistant.settings import Settings

log = logging.getLogger(__name__)

# Most systems allow 255 bytes for the name of a file.
LONGEST_NAME = 200

# How the name of a file starts that is still arriving. The ingestion skips names with a dot.
HIDDEN = ".upload-"

# So many documents may arrive at the same moment, from everybody together. So we know how much
# space they can need at most.
UPLOADS_AT_ONCE = 4

# No upload takes a day, so an older one of these files belongs to nobody.
LEFTOVER_SECONDS = 24 * 60 * 60

# Signs that Windows does not allow, or that are invisible. We refuse them everywhere, so that a
# handbook can move from one system to another. "/" separates folders.
WRONG_SIGNS = re.compile(r'[\x00-\x1f\x7f<>:"\\|?*]')
# Windows reads these names as devices, also with an ending: "con.txt".
DEVICES = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)


class Upload:
    """A document that is still arriving. It is in a hidden file, so nobody reads half of it."""

    def __init__(self, name: str, file: BinaryIO, most_bytes: int) -> None:
        self.name = name
        self.in_search = False  # True when an old version is in the search until we are ready
        self.file = file
        self._most_bytes = most_bytes
        self.size = 0

    def write(self, part: bytes) -> None:
        """Add the next part."""
        self.size += len(part)
        self.check_size(self.size)
        with _explain_storage():
            while part:  # the system may take only a part of it at once
                part = part[self.file.write(part) :]

    def check_size(self, size: int) -> None:
        """Refuse a document that is too large."""
        if size > self._most_bytes:
            raise DocumentTooLargeError(
                f"This document is too large. The limit is {self._most_bytes // 10**6} MB."
            )


# Gets the name of a document when we are sure that we change it now. An error stops the change.
Note = Callable[[str], None]


def _no_note(name: str) -> None:
    """Without the web API, nobody needs a note."""


class DocumentLibrary:
    """The documents of the handbook, and the work that is still to do on them.

    Everything is for one reader. What they may not read looks as if it did not exist.
    """

    def __init__(
        self,
        settings: Settings,
        borrow_store: Callable[[], AbstractContextManager[ChunkStore]],
        borrow_jobs: Callable[[], AbstractContextManager[JobStore]],
    ) -> None:
        self._folder = settings.handbook_folder
        self.most_bytes = settings.upload_megabytes * 10**6
        self._borrow_store = borrow_store
        self._borrow_jobs = borrow_jobs
        self._one_change = threading.Lock()
        self._keep_free = settings.keep_free_megabytes * 10**6
        self._uploads = threading.BoundedSemaphore(UPLOADS_AT_ONCE)

    def documents(self, reader: Reader) -> dict[str, tuple[Job | None, bool]]:
        """Return each name with its open work, if any, and if people can find it in the search."""
        # First the jobs. If the worker finishes one in between, we show it once more as busy.
        # The other way round, a new document would be missing for a moment.
        with self._borrow_jobs() as jobs:
            open_jobs = jobs.jobs()
        with self._borrow_store() as store:
            stored = store.documents()
            readable = store.read_as(reader).rules()
        names = sorted(stored.keys() | open_jobs.keys(), key=str.casefold)
        return {
            name: (open_jobs.get(name), name in stored)
            for name in names
            if folder_of(name) in readable
        }

    def folders(self, reader: Reader) -> Rules:
        """Return the folders for new documents, and who may read each."""
        with self._borrow_store() as store:
            readable = store.read_as(reader).rules()
        with _explain_storage():
            return {
                folder: readers
                for folder, readers in readable.items()
                if (self._folder / folder).is_dir()
            }

    def check_ready(self) -> None:
        """Raise an error when we could not write down new work."""
        with self._borrow_jobs() as jobs:
            jobs.is_due()

    def is_worker_running(self) -> bool:
        """Is somebody there to do the work?"""
        with self._borrow_jobs() as jobs:
            return jobs.is_worker_running()

    def backlog(self) -> Backlog:
        """Return how much work there is, for the people who look after the assistant."""
        with self._borrow_jobs() as jobs:
            statuses = Counter[str](job.status for job in jobs.jobs().values())
            counts = {status: statuses[status] for status in ("waiting", "running", "failed")}
            return Backlog(jobs.is_worker_running(), counts, jobs.oldest_seconds())

    def remove_leftovers(self) -> None:
        """Delete what is left of uploads that ended with a crash or a power cut."""
        with suppress(OSError):  # without the folder, people can still ask questions
            for path in self._folder.rglob(f"{HIDDEN}*"):
                with suppress(OSError):  # one bad file must not end the search
                    if time.time() - path.stat().st_mtime > LEFTOVER_SECONDS:
                        path.unlink()
                        log.info("Deleted what was left of an old upload: %s", path.name)

    @contextmanager
    def receive(self, reader: Reader, name: str, just_before: Note = _no_note) -> Iterator[Upload]:
        """Give a place to write a new document, and add it to the handbook at the end.

        When anything fails, or the person leaves, nothing in the handbook has changed.
        """
        if not self._uploads.acquire(blocking=False):
            raise StorageError("Too many documents are arriving at the same moment.")
        try:
            with self._receive(reader, name, just_before) as upload:
                yield upload
        finally:
            self._uploads.release()

    @contextmanager
    def _receive(self, reader: Reader, name: str, just_before: Note) -> Iterator[Upload]:
        name = _checked_name(name)
        path = self._folder / name
        self._check_folder(reader, name)
        with _explain_storage():
            # All documents that may arrive now must have room. Somebody could send four large ones.
            needed = self._keep_free + UPLOADS_AT_ONCE * self.most_bytes
            if shutil.disk_usage(path.parent).free < needed:
                raise StorageError("The disk of the handbook is almost full.")
            # In the same folder, because only then the last step can happen in one go.
            number, hidden = tempfile.mkstemp(dir=path.parent, prefix=HIDDEN)
        try:
            # Without a buffer, a full disk is noticed in "write", where we explain it.
            with os.fdopen(number, "wb", buffering=0) as file:
                upload = Upload(name, file, self.most_bytes)
                yield upload
                if upload.size == 0:
                    raise DocumentNameError("This document is empty.")
                with _explain_storage():
                    os.fsync(number)  # really on the disk, also when the power fails now
                    # A temporary file is only for us. A worker with its own account may read it.
                    os.chmod(hidden, 0o640)
            self._add(reader, upload, path, Path(hidden), just_before)
        finally:
            Path(hidden).unlink(missing_ok=True)

    def delete(self, reader: Reader, name: str, just_before: Note = _no_note) -> None:
        """Delete a document. New answers no longer use it."""
        with self._one_change:
            # Only exact names of documents that we know. So nobody can delete any other file.
            if name not in self.documents(reader):
                raise UnknownDocumentError(name)
            self._check_home()
            just_before(name)
            # The job comes first. If we crash when the file is gone, the worker does the rest.
            with self._borrow_jobs() as jobs:
                jobs.add(name, is_removal=True)
            with _explain_storage():
                (self._folder / name).unlink(missing_ok=True)
            # And once more: a fast worker may have started the job while the file was still there.
            # Then it is storing the document at this moment, and must come back to remove it.
            with self._borrow_jobs() as jobs:
                jobs.add(name, is_removal=True)
            # Do not let a deleted rule wait for the worker. The job is still needed: the worker
            # may be about to store this document, and then it removes it again.
            with self._borrow_store() as store:
                store.remove(name)

    def _add(
        self, reader: Reader, upload: Upload, path: Path, hidden: Path, just_before: Note
    ) -> None:
        """Put the complete document in its place, and write down that there is work."""
        with self._one_change:
            # Once more: a large document takes a while to arrive, and the rules may have changed.
            self._check_folder(reader, upload.name)
            documents = self.documents(reader)
            with _explain_storage():
                neighbours = {
                    (path.parent / file).relative_to(self._folder).as_posix()
                    for file in os.listdir(path.parent)
                    if not (path.parent / file).is_dir()  # never name a folder, it may be hidden
                }
            names = documents.keys() | neighbours
            for known in names - {upload.name}:
                if _same(known) != _same(upload.name):
                    continue
                if unicodedata.normalize("NFC", known) != upload.name:
                    # For Windows and macOS, "Leave.md" and "leave.md" are the same file.
                    raise SameNameError(
                        f'There is already a document with the name "{known}". '
                        "Use exactly that name to replace it."
                    )
                # They look the same to a person, so replace the one that we have.
                if upload.name not in names:
                    upload.name, path = known, self._folder / known
            just_before(upload.name)
            with _explain_storage():
                # In one go: whoever reads the document gets all of the old or all of the new one.
                hidden.replace(path)
            # If this fails, the person gets an error and tries again, which does no harm. The next
            # "handbook ingest" would find the document too.
            with self._borrow_jobs() as jobs:
                jobs.add(upload.name, is_removal=False)
            _keep_name(path.parent)
            upload.in_search = upload.name in documents and documents[upload.name][1]

    def _check_home(self) -> Path:
        """Stop when the folder is missing, for example because a network drive is not there."""
        home = self._folder.resolve()
        if not home.is_dir():
            raise StorageError(f"The handbook folder cannot be opened: {home}")
        return home

    def _check_folder(self, reader: Reader, name: str) -> None:
        """Only write to folders that exist, and never through a link to somewhere else."""
        folder = self._check_home()
        first = folder_of(name)
        with self._borrow_store() as store:
            may_read = first in store.read_as(reader).rules()
        if not may_read:
            if first == MAIN_FOLDER:
                raise DocumentNameError("Please choose a folder for this document.")
            # The same words as below. So nobody can find out which folders are hidden from them.
            raise DocumentNameError(f'The handbook has no folder "{first}".')
        for part in name.split("/")[:-1]:
            # Compare with the list, because Windows would also open "Rules" as "rules".
            with _explain_storage():
                known = part in os.listdir(folder)
            folder /= part
            if not known or not folder.is_dir() or folder.resolve() != folder:
                raise DocumentNameError(f'The handbook has no folder "{part}".')


def _checked_name(name: str) -> str:
    """Refuse a name that is not safe. Returns the name to use."""
    # An "é" can be one sign or two. macOS sends two, and everybody else types one.
    name = unicodedata.normalize("NFC", name)
    parts = name.split("/")
    if len(name.encode(errors="replace")) > LONGEST_NAME:
        raise DocumentNameError("The name of this document is too long.")
    if (
        WRONG_SIGNS.search(name)
        or not name.isprintable()
        or any(
            part.startswith((".", "~$")) or part != part.strip(" .") or not part for part in parts
        )
        or any(DEVICES.fullmatch(part) for part in parts)
    ):
        raise DocumentNameError("The name of this document has signs that we cannot use.")
    if Path(name).suffix.lower() not in READERS:
        raise DocumentNameError(f"We can only read these kinds of files: {', '.join(READERS)}")
    return name


def _same(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


@contextmanager
def _explain_storage() -> Iterator[None]:
    """The disk is full, we may not write, or somebody has the file open."""
    try:
        yield
    except OSError as error:
        # Not the whole text: it names the document.
        reason = error.strerror or type(error).__name__
        raise StorageError(f"The handbook folder cannot be changed: {reason}") from None


def _keep_name(folder: Path) -> None:
    """Make sure that a new name of a file is really on the disk, also when the power fails."""
    # Windows cannot open a folder like a file, and some network drives do not know this wish. There
    # we rely on the system.
    with suppress(OSError):
        number = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(number)
        finally:
            os.close(number)
