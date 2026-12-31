"""Keep a record of who did what: the "audit log".

When a secret document gets out, a company must find out who has seen it. So we write down who got
pages of which documents, and who changed something. We never write down a question, an answer, a
name or an e-mail address: a record that people are afraid of would do harm too.
"""

from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import UUID

import psycopg
from psycopg.rows import class_row
from psycopg_pool import ConnectionPool

from handbook_assistant.database import borrow_connection, connect, explain_problems
from handbook_assistant.settings import Settings


class Action(StrEnum):
    """What we write down. "About" says which documents, or which user."""

    SIGNED_IN = "signed in"
    REFUSED = "was refused"  # a blocked user tried to sign in
    SAW = "saw pages of"
    UPLOADED = "uploaded"
    DELETED = "deleted"
    DOWNLOADED_DATA = "downloaded their data"
    DELETED_CONVERSATION = "deleted a conversation"
    DELETED_CONVERSATIONS = "deleted all their conversations"
    BLOCKED = "blocked"
    UNBLOCKED = "unblocked"
    FORGOT = "deleted everything about"
    CHANGED_RULES = "changed who may read"
    CREATED_TICKET = "created ticket"
    CLOSED_TICKET = "closed ticket"
    REQUESTED_LEAVE = "sent leave request"
    WITHDREW_LEAVE = "withdrew leave request"
    APPROVED_LEAVE = "approved leave request"
    DECLINED_LEAVE = "declined leave request"
    SAW_LEAVE = "saw the waiting leave requests"
    READ_RATINGS = "showed the team the unhelpful answers of"
    # Without the tickets: at any time, the whole IT desk sees the same ones, the oldest open ones.
    SAW_TICKETS = "saw the open tickets"


# "About" holds names of documents. With the others, it is an id, a folder, or empty.
ABOUT_DOCUMENTS = {Action.SAW, Action.UPLOADED, Action.DELETED}

# What a user did, and what a command did to them.
OF_THE_USER = "(user_id = %(user)s OR user_id IS NULL AND about = ARRAY[%(user)s::text])"


@dataclass(frozen=True)
class Event:
    """One line of the record."""

    happened_at: datetime
    user_id: UUID | None  # None: somebody with a command, or the worker
    action: str
    about: list[str]


class AuditStore(Protocol):
    """Anything that can keep the record. Fast tests use a fake one."""

    def check_ready(self) -> None:
        """Raise an error when nothing can be written down."""
        ...

    def write(self, user_id: UUID, action: Action, about: Sequence[str] = ()) -> None:
        """Write down that this user does something. Do this before it happens."""
        ...

    def events_of(self, user_id: UUID) -> list[Event]:
        """Return what we have written down about this user, oldest first."""
        ...


class PostgresAuditStore:
    """Keeps the record in PostgreSQL."""

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def check_ready(self) -> None:
        """Raise an error when the table is missing, for example after an update."""
        with explain_problems(), self._connection.transaction():
            self._connection.execute("SELECT FROM audit_events LIMIT 1")

    def write(self, user_id: UUID, action: Action, about: Sequence[str] = ()) -> None:
        """Write down that this user does something."""
        with explain_problems(), self._connection.transaction():
            insert_event(self._connection, user_id, action, about)

    def events_of(self, user_id: UUID) -> list[Event]:
        """Return what we have written down about this user, oldest first."""
        return self._read(f"WHERE {OF_THE_USER} ORDER BY id", {"user": user_id})

    def latest(self, days: int, user_id: UUID | None, most: int) -> list[Event]:
        """Return the newest events of these days, oldest first: of one user, or of everybody."""
        who = OF_THE_USER if user_id else "true"
        events = self._read(
            f"WHERE happened_at > now() - %(time)s AND {who} ORDER BY id DESC LIMIT %(most)s",
            {"time": timedelta(days=days), "user": user_id, "most": most},
        )
        return events[::-1]

    def _read(self, condition: str, values: dict[str, object]) -> list[Event]:
        command = "SELECT happened_at, user_id, action, about FROM audit_events "
        with explain_problems(), self._connection.transaction():
            cursor = self._connection.cursor(row_factory=class_row(Event))
            return cursor.execute(command + condition, values).fetchall()


def insert_event(
    connection: psycopg.Connection,
    user_id: UUID | None,
    action: Action,
    about: Sequence[str] = (),
) -> None:
    """Write down a change in the same transaction as the change itself.

    So there is never one without the other. Use this for changes inside the database.
    """
    connection.execute(
        "INSERT INTO audit_events (user_id, action, about) VALUES (%s, %s, %s)",
        [user_id, action.value, list(about)],
    )


@contextmanager
def borrow_audit_store(pool: ConnectionPool, settings: Settings) -> Iterator[AuditStore]:
    """Take a shared connection for a moment."""
    with borrow_connection(pool, settings) as connection:
        yield PostgresAuditStore(connection)


@contextmanager
def open_audit_store(settings: Settings) -> Iterator[PostgresAuditStore]:
    """Open a connection of its own, for the command that shows the record."""
    with closing(connect(settings)) as connection:
        yield PostgresAuditStore(connection)
