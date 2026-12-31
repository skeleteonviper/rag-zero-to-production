"""Ingestion: make the database match the documents in the folder.

Run it as often as you like. It only works on what is new, changed or gone, so a run without
changes takes seconds, also for a large handbook.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from handbook_assistant.chunk_store import ChunkStore, StoredDocument
from handbook_assistant.documents import Chunk, find_documents, read_document
from handbook_assistant.documents.opening import open_document
from handbook_assistant.embedding_model import EmbeddingModel
from handbook_assistant.errors import (
    DatabaseError,
    DocumentError,
    SecretKeyError,
    UnreadableFileError,
)
from handbook_assistant.secret_keys import has_secret_key
from handbook_assistant.settings import Settings

# Raise this number when the readers, the splitting or the stored words change. Then every
# document is prepared again, although the files are the same.
PREPARATION_VERSION = 2

# Losing this many documents at once is more often a mistake than a wish.
FEW_REMOVALS = 3


# Called with what happened ("added", "changed" and so on) and the name of the document, but not
# for failures: those are in the report. So the command can show progress during a long run.
Progress = Callable[[str, str], None]

# Called with how many pieces of a document are prepared, and how many it has.
PieceProgress = Callable[[int, int], None]

# Reads a file and cuts it into pieces. It gets the file, the name, the length of a piece, and
# something to call while it is busy.
ReadDocument = Callable[[Path, str, int, Callable[[], None]], list[Chunk]]


def read_here(path: Path, name: str, limit: int, waiting: Callable[[], None]) -> list[Chunk]:
    """Read in our own process. Good for tests, but nothing can stop a document that never ends."""
    return read_document(path, name, limit)


@dataclass
class IngestReport:
    """What happened to every document."""

    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)  # name and reason


def ingest(
    settings: Settings,
    model: EmbeddingModel,
    store: ChunkStore,
    *,
    everything: bool = False,
    remove_many: bool = False,
    progress: Progress = lambda what, name: None,
    read: ReadDocument = read_here,
) -> IngestReport:
    """Update the stored handbook. Each document changes completely or not at all.

    "everything" prepares all documents again, also unchanged ones.

    If the embedding model fails halfway, the finished documents stay finished. The next run
    continues with the rest.
    """
    report = IngestReport()

    def done(what: str, name: str) -> None:
        getattr(report, what).append(name)
        progress(what, name)

    with store.only_writer():
        files = find_documents(settings.handbook_folder)
        stored = store.documents()
        gone = [name for name in stored if name not in files]
        if not remove_many:
            _refuse_many_removals(len(gone), len(stored))

        # Remove first: if something fails later, a deleted rule must not stay in the answers.
        for name in gone:
            store.remove(name)
            done("removed", name)

        if everything:
            # Forgetting is stored too. So if this run stops halfway, the next one, also
            # without "everything", still knows which documents are left.
            store.forget_fingerprints()
            stored = store.documents()

        for name, path in files.items():
            old = stored.get(name)
            try:
                done(_update(name, path, settings, model, store, old, read), name)
            except DocumentError as error:
                # One broken file must not stop the others. Its old version stays, if there is
                # one, because an old rule is better than no rule.
                report.failed[name] = str(error)
                if old and old.embedding_model != settings.embedding_model_name:
                    # Except here: search cannot compare embeddings of two different models.
                    report.failed[name] += (
                        " Its old version was removed, because it was made with another "
                        "embedding model."
                    )
                    store.remove(name)
                    done("removed", name)
    return report


def update_document(
    settings: Settings,
    model: EmbeddingModel,
    store: ChunkStore,
    name: str,
    *,
    may_remove: bool,
    progress: PieceProgress,
    read: ReadDocument = read_here,
) -> str:
    """Make the stored handbook match one file. Returns what happened.

    The caller must be the only writer. It is safe to do this twice, or later than planned.
    """
    path = settings.handbook_folder / name
    try:
        open_document(path).close()
    except FileNotFoundError:
        # Perhaps a network drive is missing. That must never delete a rule, so we only remove a
        # document when somebody has asked for it.
        if not may_remove:
            raise
        store.remove(name)
        return "removed"

    if store.embedding_models() - {settings.embedding_model_name}:
        # One document with other embeddings would stop the search for everybody.
        raise DatabaseError(
            "The handbook was prepared with another embedding model. First prepare all documents "
            "again with: uv run handbook ingest"
        )
    old = store.documents().get(name)
    return _update(name, path, settings, model, store, old, read, progress)


def _update(
    name: str,
    path: Path,
    settings: Settings,
    model: EmbeddingModel,
    store: ChunkStore,
    old: StoredDocument | None,
    read: ReadDocument,
    progress: PieceProgress = lambda done, total: None,
) -> str:
    """Bring one document up to date, if needed. Returns what happened."""
    try:
        name.encode()
    except UnicodeEncodeError:
        # Linux allows file names that are not text. The database does not.
        raise DocumentError("Its name has unreadable characters. Rename the file.") from None

    # First the fingerprint, then the text. If someone saves the file in between, the
    # fingerprint is too old, and the next run reads the document again.
    new = StoredDocument(_fingerprint(path, settings), settings.embedding_model_name)
    # So the file itself is no link: open_document has looked at that. But its folder could be one.
    if not path.resolve().is_relative_to(settings.handbook_folder.resolve()):
        raise DocumentError("It is not really in the handbook folder. Its folder is only a link.")
    if new == old:
        return "unchanged"
    chunks = read(path, name, settings.chunk_characters, lambda: progress(0, 0))
    try:
        _refuse_secret_keys(chunks)
    except SecretKeyError:
        # The old version may have the key too, from the time when we did not look for keys.
        store.remove(name)
        raise
    progress(0, len(chunks))
    embeddings = model.embed_documents(
        [chunk.text for chunk in chunks], lambda ready: progress(ready, len(chunks))
    )
    store.replace(name, new, chunks, embeddings, settings.handbook_language)
    return "changed" if old else "added"


def _refuse_secret_keys(chunks: list[Chunk]) -> None:
    for chunk in chunks:
        if has_secret_key(chunk.text):
            raise SecretKeyError(
                f"It seems to contain a secret key, in {chunk.source}. So nobody can find this "
                "document now. Remove the key and add the document again. If others could read "
                "it, create a new key too."
            )


def _fingerprint(path: Path, settings: Settings) -> str:
    """Return a short text that changes when the pieces or their embeddings would change.

    We do not trust the date of a file: copying a file changes the date but not the text, and
    some programs change the text but keep the date.
    """
    try:
        with open_document(path) as file:
            content = hashlib.file_digest(file, "sha256").hexdigest()
    except OSError:
        raise UnreadableFileError("The file cannot be opened.") from None
    parts = (
        PREPARATION_VERSION,
        settings.chunk_characters,
        settings.embedding_document_prefix,
        settings.handbook_language,
        content,
    )
    return hashlib.sha256(repr(parts).encode()).hexdigest()


def _refuse_many_removals(removed: int, stored: int) -> None:
    """Stop when most documents are gone, for example because a network drive is missing."""
    if removed > FEW_REMOVALS and removed > stored / 2:
        raise DocumentError(
            f"{removed} of {stored} stored documents are no longer in the handbook folder. "
            "Nothing was changed. Is HANDBOOK_FOLDER right? If you really want to remove them, "
            "run: uv run handbook ingest --remove-many"
        )
