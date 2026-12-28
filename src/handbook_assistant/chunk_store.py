"""Keep the pieces of the handbook and their embeddings, and find the closest ones.

The rest of the application only knows `ChunkStore`. All SQL, the language of the database, is
in this file.
"""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from typing import Protocol

import psycopg

from handbook_assistant.database import connect, explain_problems
from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding
from handbook_assistant.errors import DatabaseError
from handbook_assistant.settings import Settings


@dataclass(frozen=True)
class Match:
    """A piece of the handbook, and how close its meaning is to the question."""

    chunk: Chunk
    score: float  # 1 means the same meaning. Lower means less related.


class ChunkStore(Protocol):
    """Anything that can keep pieces and compare embeddings. Fast tests use a fake one."""

    def replace_all(
        self, chunks: list[Chunk], embeddings: list[Embedding], embedding_model: str
    ) -> None:
        """Store these pieces instead of everything that was there."""
        ...

    def find_closest(self, embedding: Embedding, limit: int) -> list[Match]:
        """Return the pieces with the most similar embeddings, best first."""
        ...

    def chunks(self) -> list[Chunk]:
        """Return every stored piece."""
        ...

    def embedding_model(self) -> str | None:
        """Name the model that made the stored embeddings. None means nothing is stored."""
        ...


class PostgresChunkStore:
    """Keeps the pieces in PostgreSQL. The pgvector extension compares the embeddings."""

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def replace_all(
        self, chunks: list[Chunk], embeddings: list[Embedding], embedding_model: str
    ) -> None:
        """Store these pieces instead of everything that was there."""
        rows = [
            (chunk.source, chunk.text, str(embedding), embedding_model)
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]
        # A transaction: either everything changes or nothing does. Until it is complete,
        # people who search still see the old handbook, never half of the new one.
        with explain_problems(), self._connection.transaction():
            cursor = self._connection.cursor()
            # Two people may do this at the same moment. Then the second one waits here.
            cursor.execute("LOCK TABLE chunks IN SHARE ROW EXCLUSIVE MODE")
            cursor.execute("DELETE FROM chunks")
            # Values travel separately from the command (%s). So a text in the handbook can
            # never be mistaken for a command.
            cursor.executemany(
                "INSERT INTO chunks (source, text, embedding, embedding_model)"
                " VALUES (%s, %s, %s::vector, %s)",
                rows,
            )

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
                    "The embedding model no longer fits the stored handbook. Store it again "
                    "with: uv run handbook ingest"
                ) from None
        return [Match(Chunk(source, text), score) for source, text, score in rows]

    def chunks(self) -> list[Chunk]:
        """Return every stored piece."""
        with explain_problems(), self._connection.transaction():
            rows = self._connection.execute(
                "SELECT source, text FROM chunks ORDER BY id"
            ).fetchall()
        return [Chunk(source, text) for source, text in rows]

    def embedding_model(self) -> str | None:
        """Name the model that made the stored embeddings. None means nothing is stored."""
        with explain_problems(), self._connection.transaction():
            # replace_all stores one model for all pieces, so any piece can tell.
            row = self._connection.execute("SELECT embedding_model FROM chunks LIMIT 1").fetchone()
        return row[0] if row else None


@contextmanager
def open_chunk_store(settings: Settings) -> Iterator[ChunkStore]:
    """Connect to the database, and close the connection when we are done, also after an error."""
    with closing(connect(settings)) as connection:
        yield PostgresChunkStore(connection)
