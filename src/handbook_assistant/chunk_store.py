"""Keep the pieces of the handbook and their embeddings, and find the closest ones.

The rest of the application only knows `ChunkStore`. All its SQL, the language of the database, is
in this file.

Whoever wants to read must first say for whom: `store.read_as(reader)`. Only what this returns can
search, so no part of the application can forget who is asking.
"""

import re
import unicodedata
from collections.abc import Iterator
from contextlib import AbstractContextManager, closing, contextmanager, suppress
from dataclasses import dataclass
from typing import Any, Protocol

import psycopg
from psycopg_pool import ConnectionPool

from handbook_assistant.access import Reader, Rules
from handbook_assistant.audit_store import Action, insert_event
from handbook_assistant.database import (
    borrow_connection,
    connect,
    explain_problems,
)
from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding
from handbook_assistant.errors import DatabaseError, OtherWriterError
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

# The database has a second lock for the server, in database_accounts.py. This tells it who reads,
# until the end of the transaction.
TELL_WHO_READS = "SELECT set_config('handbook.names', %s::text[]::text, true)"

# Every command that reads for somebody starts with this. After it, "readable" stands for the pieces
# that they may read. A document in a folder without a rule has no partner in access_rules, so
# nobody finds it. "NOT MATERIALIZED" lets the database still use the index of words.
READABLE = """
    WITH readable AS NOT MATERIALIZED (
        SELECT chunks.id, name, documents.folder, source, text, embedding, words
        FROM chunks
        JOIN documents ON documents.id = document_id
        JOIN access_rules ON access_rules.folder = documents.folder AND readers && %(names)s
    )
"""

# A rare word says more than a common one: "headset" may be in one piece, "error" in many. So each
# word of the question gets a weight, and a piece gets the weights of its words. "@@" means
# "contains", and uses the index of words.
#
# A piece must have a code of the question, or at least half of the weight. Without this rule,
# everyday words such as "time" and "take" brought up wrong pieces, and search became worse
# instead of better (lesson 8). Pieces with a code come first.
#
# When this is the only search, because the embedding model is down, any word is enough. For our
# exam, the right piece is then among the first three for 42 of 51 questions instead of 32.
#
# We only count in the pieces that the reader may read. Otherwise a hidden document would change the
# order of the others, and somebody could notice that. This goes on where READABLE ends.
FIND_WORDS = """
    , asked AS (
        SELECT quote_literal(lexeme)::tsquery AS word
        FROM unnest(to_tsvector(%(language)s::regconfig, %(question)s))
    ),
    weighted AS (
        SELECT word, ln(1 + total::float / greatest(found, 1)) AS weight
        FROM asked
        CROSS JOIN (SELECT count(*) AS total FROM readable)
        CROSS JOIN LATERAL (SELECT count(*) AS found FROM readable WHERE words @@ word)
    )
    SELECT source, text, folder, name FROM readable JOIN weighted ON words @@ word
    GROUP BY id, source, text, folder, name, words
    HAVING words @@ ANY(%(codes)s::tsquery[])
        OR sum(weight) >= %(share)s * (SELECT sum(weight) FROM weighted)
    ORDER BY words @@ ANY(%(codes)s::tsquery[]) DESC, sum(weight) DESC, id
    LIMIT %(limit)s
"""


@dataclass(frozen=True)
class StoredDocument:
    """What we remember about a document, to notice when it needs to be prepared again."""

    fingerprint: str  # changes when the file or the way we prepare it changes
    embedding_model: str  # embeddings of different models cannot be compared


@dataclass(frozen=True)
class Found:
    """A piece that a search has found."""

    chunk: Chunk
    folder: str  # whoever sees something from this piece must be allowed to read this folder
    document: str  # its name, with the folder


class ReadableHandbook(Protocol):
    """The part of the handbook that one reader may read. For them, there is nothing else."""

    def find_closest(self, embedding: Embedding, limit: int) -> list[Found]:
        """Return the pieces with the most similar embeddings, best first."""
        ...

    def find_words(
        self, question: str, language: str, limit: int, *, any_word: bool = False
    ) -> list[Found]:
        """Return the pieces that share the most telling words with the question, best first.

        With "any_word", a single common word is enough.
        """
        ...

    def chunks(self) -> list[Chunk]:
        """Return every piece."""
        ...

    def rules(self) -> Rules:
        """Return the folders that this reader may read, and who else may."""
        ...


class ChunkStore(Protocol):
    """Anything that can keep pieces and compare embeddings. Fast tests use a fake one."""

    def read_as(self, reader: Reader) -> ReadableHandbook:
        """Return what this reader may read. This is the only way to the content."""
        ...

    def rules(self) -> Rules:
        """Return all rules about who may read which folder."""
        ...

    def set_rules(self, rules: Rules) -> None:
        """Use these rules from now on, instead of all earlier ones."""
        ...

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
        """Remove a document and all its pieces. This may happen at any time."""
        ...

    def count_chunks(self) -> int:
        """Return how many pieces are stored."""
        ...


class PostgresChunkStore:
    """Keeps the pieces in PostgreSQL. The pgvector extension compares the embeddings."""

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def read_as(self, reader: Reader) -> ReadableHandbook:
        """Return what this reader may read."""
        return PostgresReadableHandbook(self._connection, reader)

    def rules(self) -> Rules:
        """Return all rules about who may read which folder."""
        with explain_problems(), self._connection.transaction():
            return self._stored_rules()

    def _stored_rules(self) -> Rules:
        rows = self._connection.execute(
            "SELECT folder, readers FROM access_rules ORDER BY folder"
        ).fetchall()
        return {folder: tuple(readers) for folder, readers in rows}

    def set_rules(self, rules: Rules) -> None:
        """Use these rules from now on. They count from the next search."""
        # In one transaction, so that nobody can search while only half of the rules are there.
        with explain_problems(), self._connection.transaction():
            # Two programs may do this at once. Searches do not have to wait for this lock.
            self._connection.execute("LOCK TABLE access_rules IN SHARE ROW EXCLUSIVE MODE")
            old = self._stored_rules()
            changed = [one for one in sorted(old.keys() | rules) if old.get(one) != rules.get(one)]
            if not changed:
                return  # nothing to write down
            self._connection.execute("DELETE FROM access_rules")
            self._connection.cursor().executemany(
                "INSERT INTO access_rules (folder, readers) VALUES (%s, %s)",
                [(folder, list(readers)) for folder, readers in rules.items()],
            )
            # Not who may read them now: with Google, these are the addresses of people.
            insert_event(self._connection, None, Action.CHANGED_RULES, changed)

    @contextmanager
    def only_writer(self) -> Iterator[None]:
        """Make sure that nobody else changes the handbook at the same time."""
        with explain_problems(), self._connection.transaction():
            row = self._connection.execute(
                "SELECT pg_try_advisory_lock(%s)", [WRITER_LOCK]
            ).fetchone()
        if row != (True,):
            raise OtherWriterError(
                "Someone else is updating the handbook right now. Try again later."
            )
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

    def count_chunks(self) -> int:
        """Return how many pieces are stored, without loading them."""
        with explain_problems(), self._connection.transaction():
            (count,) = self._connection.execute("SELECT count(*) FROM chunks").fetchone() or (0,)
        return int(count)


class PostgresReadableHandbook:
    """What one reader may read. Every command here must go through "_read"."""

    def __init__(self, connection: psycopg.Connection, reader: Reader) -> None:
        self._connection = connection
        self._names = reader.names

    def find_closest(self, embedding: Embedding, limit: int) -> list[Found]:
        """Return the pieces with the most similar embeddings, best first."""
        # "<=>" is the cosine distance: 0 means the same direction, so the same meaning.
        # The database compares with every piece, so it never misses the closest one.
        rows = self._read(
            "SELECT source, text, folder, name FROM readable"
            " ORDER BY embedding <=> %(asked)s::vector, id LIMIT %(limit)s",
            asked=str(embedding),
            limit=limit,
        )
        return [Found(Chunk(source, text), folder, name) for source, text, folder, name in rows]

    def find_words(
        self, question: str, language: str, limit: int, *, any_word: bool = False
    ) -> list[Found]:
        """Return the pieces that share the most telling words with the question, best first."""
        words, codes = _words_of_question(question)
        rows = self._read(
            FIND_WORDS,
            question=words,
            codes=codes,
            language=language,
            limit=limit,
            share=0 if any_word else 0.5,
        )
        return [Found(Chunk(source, text), folder, name) for source, text, folder, name in rows]

    def chunks(self) -> list[Chunk]:
        """Return every piece."""
        rows = self._read("SELECT source, text FROM readable ORDER BY name, id")
        return [Chunk(source, text) for source, text in rows]

    def rules(self) -> Rules:
        """Return the folders that this reader may read, and who else may."""
        rows = self._read(
            "SELECT folder, readers FROM access_rules WHERE readers && %(names)s ORDER BY folder"
        )
        return {folder: tuple(readers) for folder, readers in rows}

    def _read(self, command: str, **values: object) -> list[tuple[Any, ...]]:
        """Run a command, with only what this reader may read in the table "readable"."""
        with explain_problems(), self._connection.transaction():
            try:
                self._connection.execute(TELL_WHO_READS, [self._names])
                return self._connection.execute(
                    READABLE + command, {"names": self._names, **values}
                ).fetchall()
            except psycopg.errors.DataException:
                # An embedding with another length. A provider can change a model and keep its name.
                raise DatabaseError(
                    "The embedding model no longer fits the stored handbook. Prepare all "
                    "documents again with: uv run handbook ingest --all\n"
                    "If it names a document that cannot be read, repair that file or take it "
                    "out of the folder, and run it again."
                ) from None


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
def borrow_chunk_store(pool: ConnectionPool, settings: Settings) -> Iterator[ChunkStore]:
    """Take a shared connection for a moment. The web API uses this."""
    with borrow_connection(pool, settings) as connection:
        yield PostgresChunkStore(connection)
