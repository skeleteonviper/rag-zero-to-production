"""Keep the pieces of the handbook and their embeddings, and find the closest ones.

The rest of the application only knows `ChunkStore`. All SQL, the language of the database, is
in this file.
"""

from collections.abc import Iterator
from contextlib import AbstractContextManager, closing, contextmanager, suppress
from dataclasses import dataclass
from typing import Protocol

import psycopg

from handbook_assistant.database import connect, explain_problems
from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding
from handbook_assistant.errors import DatabaseError
from handbook_assistant.settings import Settings

# Any number will do, as long as every program that changes the handbook uses the same one.
WRITER_LOCK = 7_301


@dataclass(frozen=True)
class StoredDocument:
    """What we remember about a document, to notice when it needs to be prepared again."""

    fingerprint: str  # changes when the file or the way we prepare it changes
    embedding_model: str  # embeddings of different models cannot be compared


@dataclass(frozen=True)
class Match:
    """A piece of the handbook, and how close its meaning is to the question."""

    chunk: Chunk
    score: float  # 1 means the same meaning. Lower means less related.


class ChunkStore(Protocol):
    """Anything that can keep pieces and compare embeddings. Fast tests use a fake one."""

    def only_writer(self) -> AbstractContextManager[None]:
        """Make sure that nobody else changes the handbook at the same time."""
        ...

    def documents(self) -> dict[str, StoredDocument]:
        """Return all stored documents by name."""
        ...

    def embedding_models(self) -> set[str]:
        """Return the names of the models that made the stored embeddings."""
        ...

    def forget_fingerprints(self) -> None:
        """Mark all documents as outdated. They stay, until they are prepared again."""
        ...

    def replace(
        self, name: str, document: StoredDocument, chunks: list[Chunk], embeddings: list[Embedding]
    ) -> None:
        """Store a document instead of its old version, if there is one."""
        ...

    def remove(self, name: str) -> None:
        """Remove a document and all its pieces."""
        ...

    def find_closest(self, embedding: Embedding, limit: int) -> list[Match]:
        """Return the pieces with the most similar embeddings, best first."""
        ...

    def chunks(self) -> list[Chunk]:
        """Return every stored piece."""
        ...

    def count_chunks(self) -> int:
        """Return how many pieces are stored."""
        ...


class PostgresChunkStore:
    """Keeps the pieces in PostgreSQL. The pgvector extension compares the embeddings."""

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    @contextmanager
    def only_writer(self) -> Iterator[None]:
        """Make sure that nobody else changes the handbook at the same time."""
        with explain_problems(), self._connection.transaction():
            row = self._connection.execute(
                "SELECT pg_try_advisory_lock(%s)", [WRITER_LOCK]
            ).fetchone()
        if row != (True,):
            raise DatabaseError("Someone else is updating the handbook right now. Try again later.")
        try:
            yield
        finally:
            # If the connection is lost, the database has already released the lock. Then do not
            # complain, because that would hide the real problem.
            with suppress(psycopg.OperationalError), self._connection.transaction():
                self._connection.execute("SELECT pg_advisory_unlock(%s)", [WRITER_LOCK])

    def documents(self) -> dict[str, StoredDocument]:
        """Return all stored documents by name."""
        with explain_problems(), self._connection.transaction():
            rows = self._connection.execute(
                "SELECT name, fingerprint, embedding_model FROM documents ORDER BY name"
            ).fetchall()
        return {name: StoredDocument(fingerprint, model) for name, fingerprint, model in rows}

    def embedding_models(self) -> set[str]:
        """Return the names of the models that made the stored embeddings."""
        with explain_problems(), self._connection.transaction():
            rows = self._connection.execute(
                "SELECT DISTINCT embedding_model FROM documents"
            ).fetchall()
        return {name for (name,) in rows}

    def forget_fingerprints(self) -> None:
        """Mark all documents as outdated. They stay, until they are prepared again."""
        with explain_problems(), self._connection.transaction():
            self._connection.execute("UPDATE documents SET fingerprint = ''")

    def replace(
        self, name: str, document: StoredDocument, chunks: list[Chunk], embeddings: list[Embedding]
    ) -> None:
        """Store a document instead of its old version, if there is one."""
        # A transaction: either everything changes or nothing does. Until it is complete,
        # people who search still see the old version, never half of the new one.
        with explain_problems(), self._connection.transaction():
            cursor = self._connection.cursor()
            cursor.execute("DELETE FROM documents WHERE name = %s", [name])
            # Values travel separately from the command (%s). So a text in the handbook can
            # never be mistaken for a command.
            cursor.execute(
                "INSERT INTO documents (name, fingerprint, embedding_model) VALUES (%s, %s, %s)"
                " RETURNING id",
                [name, document.fingerprint, document.embedding_model],
            )
            (document_id,) = cursor.fetchone() or (None,)
            cursor.executemany(
                "INSERT INTO chunks (document_id, source, text, embedding)"
                " VALUES (%s, %s, %s, %s::vector)",
                [
                    (document_id, chunk.source, chunk.text, str(embedding))
                    for chunk, embedding in zip(chunks, embeddings, strict=True)
                ],
            )

    def remove(self, name: str) -> None:
        """Remove a document. The database removes its pieces with it."""
        with explain_problems(), self._connection.transaction():
            self._connection.execute("DELETE FROM documents WHERE name = %s", [name])

    def find_closest(self, embedding: Embedding, limit: int) -> list[Match]:
        """Return the pieces with the most similar embeddings, best first."""
        with explain_problems(), self._connection.transaction():
            # "<=>" is the cosine distance: 0 means the same direction, so the same meaning.
            # The database compares with every piece, so it never misses the closest one.
            try:
                rows = self._connection.execute(
                    "SELECT source, text, 1 - (embedding <=> %(asked)s::vector) FROM chunks"
                    " ORDER BY embedding <=> %(asked)s::vector, id LIMIT %(limit)s",
                    {"asked": str(embedding), "limit": limit},
                ).fetchall()
            except psycopg.errors.DataException:
                # A provider can change a model and keep its name.
                raise DatabaseError(
                    "The embedding model no longer fits the stored handbook. Prepare all "
                    "documents again with: uv run handbook ingest --all\n"
                    "If it names a document that cannot be read, repair that file or take it "
                    "out of the folder, and run it again."
                ) from None
        return [Match(Chunk(source, text), score) for source, text, score in rows]

    def chunks(self) -> list[Chunk]:
        """Return every stored piece."""
        with explain_problems(), self._connection.transaction():
            rows = self._connection.execute(
                "SELECT c.source, c.text FROM chunks c JOIN documents d ON d.id = c.document_id"
                " ORDER BY d.name, c.id"
            ).fetchall()
        return [Chunk(source, text) for source, text in rows]

    def count_chunks(self) -> int:
        """Return how many pieces are stored, without loading them."""
        with explain_problems(), self._connection.transaction():
            (count,) = self._connection.execute("SELECT count(*) FROM chunks").fetchone() or (0,)
        return int(count)


@contextmanager
def open_chunk_store(settings: Settings) -> Iterator[ChunkStore]:
    """Connect to the database, and close the connection when we are done, also after an error."""
    with closing(connect(settings)) as connection:
        yield PostgresChunkStore(connection)
