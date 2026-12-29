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


class ConversationStore(Protocol):
    """Anything that can keep conversations. Fast tests use a fake one.

    Functions that take an id raise UnknownConversationError when there is no such conversation.
    """

    def check_ready(self) -> None:
        """Raise an error when conversations cannot be kept."""
        ...

    def create(self) -> UUID:
        """Start a new conversation, and return its id."""
        ...

    def exchanges(self, conversation_id: UUID, last: int | None = None) -> list[StoredExchange]:
        """Return the exchanges, oldest first: all of them, or only the last ones."""
        ...

    def add(self, conversation_id: UUID, exchange: StoredExchange) -> None:
        """Add an exchange at the end."""
        ...

    def delete(self, conversation_id: UUID) -> None:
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

    def create(self) -> UUID:
        """Start a new conversation, and return its id."""
        conversation_id = uuid4()  # random, so nobody can guess the id of another person
        with explain_problems(), self._connection.transaction():
            self._connection.execute(
                "INSERT INTO conversations (id) VALUES (%s)", [conversation_id]
            )
        return conversation_id

    def exchanges(self, conversation_id: UUID, last: int | None = None) -> list[StoredExchange]:
        """Return the exchanges, oldest first: all of them, or only the last ones."""
        with explain_problems(), self._connection.transaction():
            if not self._connection.execute(
                "SELECT 1 FROM conversations WHERE id = %s", [conversation_id]
            ).fetchone():
                raise UnknownConversationError
            rows = self._connection.execute(
                # "LIMIT NULL" means no limit. "::text" gives us the JSON as it was stored.
                "SELECT question, understood_as, answer::text FROM exchanges"
                " WHERE conversation_id = %s ORDER BY id DESC LIMIT %s",
                [conversation_id, last],
            ).fetchall()
        return [
            StoredExchange(question, understood_as, ANSWER_FORMAT.validate_json(answer))
            for question, understood_as, answer in reversed(rows)
        ]

    def add(self, conversation_id: UUID, exchange: StoredExchange) -> None:
        """Add an exchange at the end."""
        # What the model really wrote did not pass our check, so nobody should find it here.
        answer = ANSWER_FORMAT.dump_json(replace(exchange.answer, model_text="")).decode()
        with explain_problems(), self._connection.transaction():
            try:
                self._connection.execute(
                    "INSERT INTO exchanges (conversation_id, question, understood_as, answer)"
                    " VALUES (%s, %s, %s, %s)",
                    [conversation_id, exchange.question, exchange.understood_as, answer],
                )
            except psycopg.errors.ForeignKeyViolation:
                raise UnknownConversationError from None

    def delete(self, conversation_id: UUID) -> None:
        """Delete a conversation. The database removes its exchanges with it."""
        with explain_problems(), self._connection.transaction():
            deleted = self._connection.execute(
                "DELETE FROM conversations WHERE id = %s", [conversation_id]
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
