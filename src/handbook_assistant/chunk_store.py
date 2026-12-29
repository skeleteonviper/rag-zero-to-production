"""Keep the pieces of the handbook and their embeddings, and find the closest ones.

The rest of the application only knows `ChunkStore`. All SQL, the language of the database, is
in this file.
"""

import re
import unicodedata
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, closing, contextmanager, suppress
from dataclasses import dataclass
from typing import Protocol

import psycopg

from handbook_assistant.database import (
    borrow_connection,
    connect,
    explain_problems,
    open_pool,
)
from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding
from handbook_assistant.errors import DatabaseError
from handbook_assistant.settings import Settings

# Any number will do, as long as every program that changes the handbook uses the same one.
WRITER_LOCK = 7_301

# --- Search by words ---
#
# People write the same code in many ways: "VPN-821", "VPN 821", "vpn: 821". So we store every
# code as one word, "vpn821". A question with a code then always finds the pieces with that code.
#
# A code is letters, then a number, perhaps with more numbers: "INV-2026-0042". One of these signs
# may stand between them. But "VPN-821/812" means two codes, and we use the first. The limits
# keep out long texts that are not codes.
SIGNS = r"[-\u2010-\u2015\u2212/\\_.:#]"
LETTERS = r"(?<![^\W_])([^\W\d_]{1,30})"
NUMBERS = r"(\d{1,30})((?:[-\u2010-\u2015\u2212_.]\d{1,30}){0,5})(?![^\W_])"

# In documents, a space is only allowed after capital letters: "VPN 821" is a code, but "after 5"
# is not. In questions it always is, because many people type everything in small letters.
CODE_IN_DOCUMENT = re.compile(rf"(?:{LETTERS}{SIGNS}?|\b([A-Z]{{1,30}}) ){NUMBERS}")
CODE_IN_QUESTION = re.compile(rf"{LETTERS}\s{{0,2}}{SIGNS}?\s{{0,2}}{NUMBERS}")

# Nobody asks about more codes at once, and each one makes the search slower.
MOST_CODES = 20

# Besides, every text is split at these signs, and between letters and digits. So a code is also
# found by its parts.
SPLIT = re.compile(rf"{SIGNS}|(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])")

# A rare word says more than a common one: "headset" may be in one piece, "error" in many. So each
# word of the question gets a weight, and a piece gets the weights of its words. "@@" means
# "contains", and uses the index of words.
#
# A piece must have a code of the question, or at least half of the weight. Without this rule,
# everyday words such as "time" and "take" brought up wrong pieces, and search became worse
# instead of better (lesson 8). Pieces with a code come first.
FIND_WORDS = """
    WITH asked AS (
        SELECT quote_literal(lexeme)::tsquery AS word
        FROM unnest(to_tsvector(%(language)s::regconfig, %(question)s))
    ),
    weighted AS (
        SELECT word, ln(1 + total::float / greatest(found, 1)) AS weight
        FROM asked
        CROSS JOIN (SELECT count(*) AS total FROM chunks)
        CROSS JOIN LATERAL (SELECT count(*) AS found FROM chunks WHERE words @@ word)
    )
    SELECT source, text FROM chunks JOIN weighted ON words @@ word
    GROUP BY id
    HAVING words @@ ANY(%(codes)s::tsquery[])
        OR sum(weight) >= 0.5 * (SELECT sum(weight) FROM weighted)
    ORDER BY words @@ ANY(%(codes)s::tsquery[]) DESC, sum(weight) DESC, id
    LIMIT %(limit)s
"""


@dataclass(frozen=True)
class StoredDocument:
    """What we remember about a document, to notice when it needs to be prepared again."""

    fingerprint: str  # changes when the file or the way we prepare it changes
    embedding_model: str  # embeddings of different models cannot be compared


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
        self,
        name: str,
        document: StoredDocument,
        chunks: list[Chunk],
        embeddings: list[Embedding],
        language: str,
    ) -> None:
        """Store a document instead of its old version, if there is one."""
        ...

    def remove(self, name: str) -> None:
        """Remove a document and all its pieces."""
        ...

    def find_closest(self, embedding: Embedding, limit: int) -> list[Chunk]:
        """Return the pieces with the most similar embeddings, best first."""
        ...

    def find_words(self, question: str, language: str, limit: int) -> list[Chunk]:
        """Return the pieces that share the most telling words with the question, best first."""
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
        self,
        name: str,
        document: StoredDocument,
        chunks: list[Chunk],
        embeddings: list[Embedding],
        language: str,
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
                "INSERT INTO chunks (document_id, source, text, embedding, words)"
                " VALUES (%s, %s, %s, %s::vector, to_tsvector(%s::regconfig, %s))",
                [
                    (
                        document_id,
                        chunk.source,
                        chunk.text,
                        str(embedding),
                        language,
                        _words_of_document(chunk.text),
                    )
                    for chunk, embedding in zip(chunks, embeddings, strict=True)
                ],
            )

    def remove(self, name: str) -> None:
        """Remove a document. The database removes its pieces with it."""
        with explain_problems(), self._connection.transaction():
            self._connection.execute("DELETE FROM documents WHERE name = %s", [name])

    def find_closest(self, embedding: Embedding, limit: int) -> list[Chunk]:
        """Return the pieces with the most similar embeddings, best first."""
        with explain_problems(), self._connection.transaction():
            # "<=>" is the cosine distance: 0 means the same direction, so the same meaning.
            # The database compares with every piece, so it never misses the closest one.
            try:
                rows = self._connection.execute(
                    "SELECT source, text FROM chunks"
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
        return [Chunk(source, text) for source, text in rows]

    def find_words(self, question: str, language: str, limit: int) -> list[Chunk]:
        """Return the pieces that share the most telling words with the question, best first."""
        words, codes = _words_of_question(question)
        with explain_problems(), self._connection.transaction():
            rows = self._connection.execute(
                FIND_WORDS,
                {"question": words, "codes": codes, "language": language, "limit": limit},
            ).fetchall()
        return [Chunk(source, text) for source, text in rows]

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


# After a change in the functions below, raise PREPARATION_VERSION in ingestion.py. Otherwise the
# questions are prepared in the new way, and the stored pieces in the old way.


def _same_signs(text: str) -> str:
    """Replace special forms by the normal ones, such as the no-break space that Word uses."""
    # The "soft hyphen" is invisible. It says where a word may be broken at the end of a line.
    return unicodedata.normalize("NFKC", text).replace("\u00ad", "")


def _words_of_document(text: str) -> str:
    """Return the words to store for a piece: the split text, and every code as one word."""
    text = _same_signs(text)
    codes = []
    for *letters, number, more in CODE_IN_DOCUMENT.findall(text):
        code = "".join(letters) + number
        codes += [code, code + SPLIT.sub("", more)]  # "INV-2026" also finds "INV-2026-0042"
    return " ".join([SPLIT.sub(" ", text), *codes])


def _words_of_question(text: str) -> tuple[str, list[str]]:
    """Return the split text of a question, and its codes, each as one word."""
    text = _same_signs(text)
    codes = [
        (letters + number + SPLIT.sub("", more)).lower()
        for letters, number, more in CODE_IN_QUESTION.findall(text)
    ]
    return SPLIT.sub(" ", text), list(dict.fromkeys(codes))[:MOST_CODES]


@contextmanager
def open_chunk_store(settings: Settings) -> Iterator[ChunkStore]:
    """Connect to the database, and close the connection when we are done, also after an error."""
    with closing(connect(settings)) as connection:
        yield PostgresChunkStore(connection)


@contextmanager
def open_chunk_store_pool(
    settings: Settings, connections: int
) -> Iterator[Callable[[], AbstractContextManager[ChunkStore]]]:
    """Share a few connections between many requests. Returns a function that borrows one."""
    with open_pool(settings, connections) as pool:

        @contextmanager
        def borrow_store() -> Iterator[ChunkStore]:
            with borrow_connection(pool, settings) as connection:
                yield PostgresChunkStore(connection)

        yield borrow_store
