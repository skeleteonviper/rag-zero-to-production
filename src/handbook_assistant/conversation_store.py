"""Keep conversations in the database, so that a person can continue and read them again.

Like in chunk_store.py, the rest of the application only knows the interface, and all SQL about
conversations is in this file.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Protocol
from uuid import UUID, uuid4

import psycopg
from psycopg_pool import ConnectionPool
from pydantic import TypeAdapter

from handbook_assistant.access import Reader
from handbook_assistant.answer_check import Answer
from handbook_assistant.database import borrow_connection, explain_problems
from handbook_assistant.errors import UnknownConversationError
from handbook_assistant.settings import Settings

# Turns an answer into JSON, and back again with a check of every field.
ANSWER_FORMAT = TypeAdapter(Answer)


@dataclass(frozen=True)
class StoredExchange:
    """One question of a conversation, and its answer."""

    question: str  # as the person typed it
    understood_as: str  # completed with the help of the conversation
    answer: Answer
    # Every folder from which something may have gone into this answer. Only somebody who may read
    # all of them may still see it.
    folders: frozenset[str]


class ConversationStore(Protocol):
    """Anything that can keep conversations. Fast tests use a fake one.

    Functions that take an id raise UnknownConversationError when there is no such conversation.
    They do the same when it belongs to somebody else: nobody should find out that it exists.
    """

    def check_ready(self) -> None:
        """Raise an error when conversations cannot be kept."""
        ...

    def create(self, owner: UUID) -> UUID:
        """Start a new conversation of this user, and return its id."""
        ...

    def exchanges(
        self, owner: UUID, reader: Reader, conversation_id: UUID, last: int | None = None
    ) -> list[StoredExchange]:
        """Return the exchanges, oldest first: all of them, or only the last ones.

        The rules may have changed since then. An answer from a folder that the reader may no longer
        read is left out.
        """
        ...

    def add(self, owner: UUID, conversation_id: UUID, exchange: StoredExchange) -> None:
        """Add an exchange at the end."""
        ...

    def delete(self, owner: UUID, conversation_id: UUID) -> None:
        """Delete a conversation and all its exchanges for good."""
        ...


class PostgresConversationStore:
    """Keeps the conversations in PostgreSQL."""

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def check_ready(self) -> None:
        """Raise an error when the tables are missing, for example after an update."""
        with explain_problems(), self._connection.transaction():
            self._connection.execute("SELECT FROM exchanges LIMIT 1")

    def create(self, owner: UUID) -> UUID:
        """Start a new conversation of this user, and return its id."""
        conversation_id = uuid4()
        with explain_problems(), self._connection.transaction():
            self._connection.execute(
                "INSERT INTO conversations (id, user_id) VALUES (%s, %s)", [conversation_id, owner]
            )
        return conversation_id

    def exchanges(
        self, owner: UUID, reader: Reader, conversation_id: UUID, last: int | None = None
    ) -> list[StoredExchange]:
        """Return the exchanges, oldest first: all of them, or only the last ones."""
        with explain_problems(), self._connection.transaction():
            if not self._connection.execute(
                "SELECT 1 FROM conversations WHERE id = %s AND user_id = %s",
                [conversation_id, owner],
            ).fetchone():
                raise UnknownConversationError
            rows = self._connection.execute(
                # "LIMIT NULL" means no limit. "::text" gives us the JSON as it was stored.
                # "<@" means that all folders on the left are also on the right.
                "SELECT question, understood_as, answer::text, folders FROM exchanges"
                " WHERE conversation_id = %s AND folders <@"
                " ARRAY(SELECT folder FROM access_rules WHERE readers && %s)"
                " ORDER BY id DESC LIMIT %s",
                [conversation_id, reader.names, last],
            ).fetchall()
        return [
            StoredExchange(
                question, understood_as, ANSWER_FORMAT.validate_json(answer), frozenset(folders)
            )
            for question, understood_as, answer, folders in reversed(rows)
        ]

    def add(self, owner: UUID, conversation_id: UUID, exchange: StoredExchange) -> None:
        """Add an exchange at the end."""
        # What the model really wrote did not pass our check, so nobody should find it here.
        answer = ANSWER_FORMAT.dump_json(replace(exchange.answer, model_text="")).decode()
        with explain_problems(), self._connection.transaction():
            added = self._connection.execute(
                "INSERT INTO exchanges (conversation_id, question, understood_as, answer, folders)"
                # "FOR KEY SHARE" makes a delete at the same moment wait for us.
                " SELECT id, %s, %s, %s, %s FROM conversations WHERE id = %s AND user_id = %s"
                " FOR KEY SHARE",
                [
                    exchange.question,
                    exchange.understood_as,
                    answer,
                    sorted(exchange.folders),
                    conversation_id,
                    owner,
                ],
            )
            if not added.rowcount:
                raise UnknownConversationError

    def delete(self, owner: UUID, conversation_id: UUID) -> None:
        """Delete a conversation. The database removes its exchanges with it."""
        with explain_problems(), self._connection.transaction():
            deleted = self._connection.execute(
                "DELETE FROM conversations WHERE id = %s AND user_id = %s",
                [conversation_id, owner],
            )
            if not deleted.rowcount:
                raise UnknownConversationError


@contextmanager
def borrow_conversation_store(
    pool: ConnectionPool, settings: Settings
) -> Iterator[ConversationStore]:
    """Take a shared connection for a moment."""
    with borrow_connection(pool, settings) as connection:
        yield PostgresConversationStore(connection)
