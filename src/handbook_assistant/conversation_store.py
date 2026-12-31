"""Keep conversations in the database, so that a person can continue and read them again.

Like in chunk_store.py, the rest of the application only knows the interface, and all SQL about
conversations is in this file, except for the clean-up in retention.py.
"""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import UUID, uuid4

import psycopg
from psycopg_pool import ConnectionPool
from pydantic import TypeAdapter

from handbook_assistant.access import Reader
from handbook_assistant.answer_check import Answer
from handbook_assistant.audit_store import Action, insert_event
from handbook_assistant.database import borrow_connection, connect, explain_problems
from handbook_assistant.errors import UnknownAnswerError, UnknownConversationError
from handbook_assistant.settings import Settings

# Turns an answer into JSON, and back again with a check of every field.
ANSWER_FORMAT = TypeAdapter(Answer)

# Older ratings say little about the assistant of today.
RATINGS_COUNT_FOR = timedelta(days=7)

# Parts of our SQL commands: the columns of a rating, and the names of the pages in an answer.
RATING = "is_helpful, rating_reason, rating_comment"
PAGES = "ARRAY(SELECT page->'chunk'->>'source' FROM json_array_elements(answer->'sources') AS page)"


class Reason(StrEnum):
    """Why an answer did not help."""

    WRONG = "wrong"
    INCOMPLETE = "incomplete"
    OUTDATED = "outdated"
    NOT_FOUND = "not_found"  # the handbook has it, but the assistant did not find it
    OTHER = "other"


@dataclass(frozen=True)
class Rating:
    """What a person thinks of an answer. Reason and comment are only for one that did not help."""

    is_helpful: bool
    reason: Reason | None = None
    comment: str = ""


@dataclass(frozen=True)
class StoredExchange:
    """One question of a conversation, and its answer."""

    question: str  # as the person typed it
    understood_as: str  # completed with the help of the conversation
    answer: Answer
    # Every folder from which something may have gone into this answer. Only somebody who may read
    # all of them may still see it.
    folders: frozenset[str]
    # The database gives the answer its id. With it, the person can rate the answer.
    answer_id: UUID | None = None
    rating: Rating | None = None


@dataclass(frozen=True)
class UnhelpfulAnswer:
    """An answer that did not help, for the people who look after the assistant."""

    answer_id: UUID
    rated_at: datetime
    question: str
    understood_as: str
    answer: str
    pages: list[str]
    reason: str
    comment: str


@dataclass(frozen=True)
class DatedExchange:
    """What a person gets of an exchange when they download their data.

    It names the pages, but has not their text. That is about the company, and not about the person,
    and it would make the file of a busy person very large.
    """

    conversation_id: UUID
    asked_at: datetime
    question: str
    understood_as: str
    answer: str
    pages: list[str]
    # A ticket that was only prepared, as it is stored: with an id, a title and a description.
    proposal: dict[str, str] | None = None
    # The same for a request for leave: with an id, and two days that may be empty.
    leave: dict[str, str | None] | None = None
    rating: Rating | None = None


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

    def add(self, owner: UUID, conversation_id: UUID, exchange: StoredExchange) -> UUID:
        """Add an exchange at the end. Returns the id of the answer."""
        ...

    def rate(self, owner: UUID, answer_id: UUID, rating: Rating | None) -> None:
        """Keep what this user thinks of an answer that they got. None takes it back.

        Raises UnknownAnswerError when there is no such answer, or somebody else got it.
        """
        ...

    def count_ratings(self) -> dict[str, int]:
        """Return how many answers were helpful in the last days, and how many were not."""
        ...

    def delete(self, owner: UUID, conversation_id: UUID) -> None:
        """Delete a conversation and all its exchanges for good."""
        ...

    def count(self, owner: UUID) -> int:
        """Return how many conversations with at least one question this user has."""
        ...

    def everything(self, owner: UUID, reader: Reader) -> tuple[list[DatedExchange], int]:
        """Return all exchanges of this user, oldest first.

        The number says how many are left out, because the reader may no longer read a folder.
        """
        ...

    def delete_all(self, owner: UUID) -> int:
        """Delete all conversations of this user for good. Returns how many there were."""
        ...


class PostgresConversationStore:
    """Keeps the conversations in PostgreSQL."""

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def check_ready(self) -> None:
        """Raise an error when the tables are missing, for example after an update."""
        with explain_problems(), self._connection.transaction():
            # The newest column. Without it, no answer could be stored.
            self._connection.execute("SELECT answer_id FROM exchanges LIMIT 1")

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
                "SELECT question, understood_as, answer::text, folders,"  # noqa: S608 - only our own texts
                f" answer_id, {RATING} FROM exchanges"
                " WHERE conversation_id = %s AND folders <@"
                " ARRAY(SELECT folder FROM access_rules WHERE readers && %s)"
                " ORDER BY id DESC LIMIT %s",
                [conversation_id, reader.names, last],
            ).fetchall()
        return [
            StoredExchange(
                question,
                understood_as,
                ANSWER_FORMAT.validate_json(answer),
                frozenset(folders),
                answer_id,
                _read_rating(*rating),
            )
            for question, understood_as, answer, folders, answer_id, *rating in reversed(rows)
        ]

    def add(self, owner: UUID, conversation_id: UUID, exchange: StoredExchange) -> UUID:
        """Add an exchange at the end. Returns the id of the answer."""
        answer_id = uuid4()
        # What the model really wrote did not pass our check, so nobody should find it here.
        answer = ANSWER_FORMAT.dump_json(replace(exchange.answer, model_text="")).decode()
        with explain_problems(), self._connection.transaction():
            # This also makes a delete at the same moment wait for us.
            found = self._connection.execute(
                "UPDATE conversations SET last_used_at = now() WHERE id = %s AND user_id = %s",
                [conversation_id, owner],
            )
            if not found.rowcount:
                raise UnknownConversationError
            self._connection.execute(
                "INSERT INTO exchanges"
                " (conversation_id, question, understood_as, answer, folders, answer_id)"
                " VALUES (%s, %s, %s, %s, %s, %s)",
                [
                    conversation_id,
                    exchange.question,
                    exchange.understood_as,
                    answer,
                    sorted(exchange.folders),
                    answer_id,
                ],
            )
        return answer_id

    def rate(self, owner: UUID, answer_id: UUID, rating: Rating | None) -> None:
        """Keep what this user thinks of an answer that they got. None takes it back."""
        with explain_problems(), self._connection.transaction():
            changed = self._connection.execute(
                "UPDATE exchanges SET is_helpful = %(is_helpful)s, rating_reason = %(reason)s,"
                " rating_comment = %(comment)s,"
                " rated_at = CASE WHEN %(is_helpful)s::boolean IS NOT NULL THEN now() END"
                " FROM conversations WHERE conversations.id = conversation_id"
                " AND answer_id = %(answer)s AND user_id = %(owner)s"
                # A prepared ticket or request is no answer.
                " AND answer->>'outcome' <> 'proposed'",
                {
                    "is_helpful": rating.is_helpful if rating else None,
                    "reason": (rating.reason or "") if rating else "",
                    "comment": rating.comment if rating else "",
                    "answer": answer_id,
                    "owner": owner,
                },
            )
            if not changed.rowcount:
                raise UnknownAnswerError

    def count_ratings(self) -> dict[str, int]:
        """Return how many answers were helpful in the last days, and how many were not."""
        with explain_problems(), self._connection.transaction():
            row = self._connection.execute(
                "SELECT count(*) FILTER (WHERE is_helpful),"
                " count(*) FILTER (WHERE NOT is_helpful)"
                " FROM exchanges WHERE rated_at > now() - %s",
                [RATINGS_COUNT_FOR],
            ).fetchone()
        helpful, unhelpful = row or (0, 0)
        return {"helpful": helpful, "unhelpful": unhelpful}

    def unhelpful(self, days: int, most: int) -> list[UnhelpfulAnswer]:
        """Return the newest answers of these days that did not help, oldest first.

        This shows what people have asked. So each of them finds a line about it in their record.
        """
        with explain_problems(), self._connection.transaction():
            rows = self._connection.execute(
                "SELECT user_id, answer_id, rated_at, question, understood_as, answer->>'text',"  # noqa: S608 - only our own texts
                f" {PAGES}, rating_reason, rating_comment"
                " FROM exchanges JOIN conversations ON conversations.id = conversation_id"
                " WHERE is_helpful IS FALSE AND rated_at > now() - %s"
                " ORDER BY rated_at DESC LIMIT %s",
                [timedelta(days=days), most],
            ).fetchall()
            for user_id in {row[0] for row in rows}:
                insert_event(self._connection, None, Action.READ_RATINGS, [str(user_id)])
        return [UnhelpfulAnswer(*parts) for _, *parts in reversed(rows)]

    def delete(self, owner: UUID, conversation_id: UUID) -> None:
        """Delete a conversation. The database removes its exchanges with it."""
        with explain_problems(), self._connection.transaction():
            deleted = self._connection.execute(
                "DELETE FROM conversations WHERE id = %s AND user_id = %s",
                [conversation_id, owner],
            )
            if not deleted.rowcount:
                raise UnknownConversationError
            insert_event(self._connection, owner, Action.DELETED_CONVERSATION)

    def count(self, owner: UUID) -> int:
        """Return how many conversations with at least one question this user has."""
        with explain_problems(), self._connection.transaction():
            row = self._connection.execute(
                "SELECT count(*) FROM conversations WHERE user_id = %s"
                " AND EXISTS (SELECT 1 FROM exchanges WHERE conversation_id = conversations.id)",
                [owner],
            ).fetchone()
        return row[0] if row else 0

    def everything(self, owner: UUID, reader: Reader) -> tuple[list[DatedExchange], int]:
        """Return all exchanges of this user, and how many are left out."""
        with explain_problems(), self._connection.transaction():
            rows = self._connection.execute(
                "SELECT conversation_id, exchanges.created_at, question, understood_as,"  # noqa: S608 - only our own texts
                # Take only these parts out of the stored answer.
                f" answer->>'text', {PAGES}, answer->'proposal', answer->'leave', {RATING},"
                " folders <@ ARRAY(SELECT folder FROM access_rules WHERE readers && %s)"
                " FROM exchanges JOIN conversations ON conversations.id = conversation_id"
                " WHERE user_id = %s ORDER BY exchanges.id",
                [reader.names, owner],
            ).fetchall()
        found = [
            replace(DatedExchange(*parts), rating=_read_rating(is_helpful, reason, comment))
            for *parts, is_helpful, reason, comment, may_read in rows
            if may_read
        ]
        return found, len(rows) - len(found)

    def delete_all(self, owner: UUID) -> int:
        """Delete all conversations of this user for good."""
        with explain_problems(), self._connection.transaction():
            deleted = self._connection.execute(
                "DELETE FROM conversations WHERE user_id = %s", [owner]
            ).rowcount
            if deleted:
                insert_event(self._connection, owner, Action.DELETED_CONVERSATIONS)
        return deleted


def _read_rating(is_helpful: bool | None, reason: str, comment: str) -> Rating | None:
    """Turn the columns of a rating back into one. None means that the person has not rated."""
    if is_helpful is None:
        return None
    return Rating(is_helpful, Reason(reason) if reason else None, comment)


@contextmanager
def borrow_conversation_store(
    pool: ConnectionPool, settings: Settings
) -> Iterator[ConversationStore]:
    """Take a shared connection for a moment."""
    with borrow_connection(pool, settings) as connection:
        yield PostgresConversationStore(connection)


@contextmanager
def open_conversation_store(settings: Settings) -> Iterator[PostgresConversationStore]:
    """Open a connection of its own, for the command that shows the ratings."""
    with closing(connect(settings)) as connection:
        yield PostgresConversationStore(connection)
