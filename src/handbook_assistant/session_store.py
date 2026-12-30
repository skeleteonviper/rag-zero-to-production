"""Keep who may use the assistant, and who is signed in at the moment.

A person proves who they are at the login service of the company. After that, the browser only
gets a long random text, the token of a session. Whoever has it is signed in, so the database keeps
only its fingerprint. A stolen copy of the database is then of no use to sign in.
"""

import hashlib
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID, uuid4

import psycopg
from psycopg_pool import ConnectionPool

from handbook_assistant.access import Reader
from handbook_assistant.audit_store import Action, insert_event
from handbook_assistant.database import borrow_connection, connect, explain_problems
from handbook_assistant.errors import BlockedUserError, UnknownUserError
from handbook_assistant.settings import Settings


@dataclass(frozen=True)
class Person:
    """What the login service tells us about somebody who has just signed in."""

    # Only these two together say who it is. An e-mail address can change, and a company can give
    # it to somebody else later.
    issuer: str  # the address of the login service
    subject: str  # its own number for this person
    name: str
    email: str
    may_edit: bool  # may this person change the documents?
    groups: frozenset[str]  # they decide which documents this person may read


@dataclass(frozen=True)
class User:
    """The person behind a request."""

    id: UUID
    name: str
    email: str
    may_edit: bool
    reader: Reader  # what this person may read


@dataclass(frozen=True)
class Account:
    """What the people who run the assistant see about a user."""

    id: UUID
    name: str
    email: str
    is_blocked: bool
    last_login_at: datetime


class SessionStore(Protocol):
    """Anything that can keep users and their sessions. Fast tests use a fake one."""

    def check_ready(self) -> None:
        """Raise an error when nobody could sign in."""
        ...

    def start(self, person: Person) -> str:
        """Sign a person in, and return the token. Raise BlockedUserError if they may not."""
        ...

    def user(self, token: str, *, is_active: bool) -> User | None:
        """Return who has this token, or None when the session has ended.

        A request of an active person keeps the session alive.
        """
        ...

    def end(self, token: str) -> None:
        """Sign out. A session that has already ended is fine."""
        ...


class PostgresSessionStore:
    """Keeps users and sessions in PostgreSQL."""

    def __init__(self, connection: psycopg.Connection, settings: Settings) -> None:
        self._connection = connection
        self._idle = timedelta(minutes=settings.session_idle_minutes)
        self._longest = timedelta(hours=settings.session_hours)
        # We write down that somebody is active only from time to time, not at every request.
        self._write_again = min(timedelta(minutes=1), self._idle / 10)

    def check_ready(self) -> None:
        """Raise an error when the tables are missing, for example after an update."""
        with explain_problems(), self._connection.transaction():
            self._connection.execute("SELECT FROM sessions, users LIMIT 1")

    def start(self, person: Person) -> str:
        """Sign a person in, and return the token."""
        token = secrets.token_urlsafe(32)  # 256 random bits: nobody can guess it
        with explain_problems(), self._connection.transaction():
            # The first time, this creates the user. Later it only brings the name up to date.
            row = self._connection.execute(
                "INSERT INTO users (id, issuer, subject, name, email)"
                " VALUES (%s, %s, %s, %s, %s)"
                " ON CONFLICT (issuer, subject) DO UPDATE"
                " SET name = excluded.name, email = excluded.email, last_login_at ="
                "  CASE WHEN users.is_blocked THEN users.last_login_at ELSE now() END"
                " RETURNING id, is_blocked",
                [uuid4(), person.issuer, person.subject, person.name, person.email],
            ).fetchone()
            assert row  # noqa: S101 - "RETURNING" always gives one
            user_id, is_blocked = row
            if is_blocked:
                insert_event(self._connection, user_id, Action.REFUSED)
            else:
                self._add_session(user_id, person, token)
        # Only now, because an error inside a transaction would undo the line in the record.
        if is_blocked:
            raise BlockedUserError(f"User {user_id} is blocked.")
        return token

    def user(self, token: str, *, is_active: bool) -> User | None:
        """Return who has this token, or None when the session has ended."""
        fingerprint = _fingerprint(token)
        with explain_problems(), self._connection.transaction():
            row = self._connection.execute(
                "SELECT users.id, name, email, may_edit, groups,"
                " last_used_at < now() - %s"
                " FROM sessions JOIN users ON users.id = user_id"
                " WHERE token_hash = %s AND NOT is_blocked"
                " AND sessions.created_at > now() - %s AND last_used_at > now() - %s",
                [self._write_again, fingerprint, self._longest, self._idle],
            ).fetchone()
            if not row:
                return None
            user_id, name, email, may_edit, groups, is_old = row
            if is_active and is_old:
                self._connection.execute(
                    "UPDATE sessions SET last_used_at = now() WHERE token_hash = %s", [fingerprint]
                )
        return User(user_id, name, email, may_edit, Reader(frozenset(groups)))

    def end(self, token: str) -> None:
        """Sign out."""
        with explain_problems(), self._connection.transaction():
            self._connection.execute(
                "DELETE FROM sessions WHERE token_hash = %s", [_fingerprint(token)]
            )

    def accounts(self) -> list[Account]:
        """Return everybody who has ever signed in."""
        with explain_problems(), self._connection.transaction():
            rows = self._connection.execute(
                "SELECT id, name, email, is_blocked, last_login_at FROM users"
                " ORDER BY name, email, id"
            ).fetchall()
        return [Account(*row) for row in rows]

    def block(self, user_id: UUID, *, blocked: bool) -> None:
        """Shut somebody out at once, or let them in again."""
        with explain_problems(), self._connection.transaction():
            changed = self._connection.execute(
                "UPDATE users SET is_blocked = %s WHERE id = %s", [blocked, user_id]
            )
            if not changed.rowcount:
                raise UnknownUserError(f"There is no user {user_id}. See: handbook users")
            self._connection.execute("DELETE FROM sessions WHERE user_id = %s", [user_id])
            action = Action.BLOCKED if blocked else Action.UNBLOCKED
            insert_event(self._connection, None, action, [str(user_id)])

    def forget(self, user_id: UUID) -> None:
        """Delete everything about somebody, for example after they have left the company.

        The record keeps what this id did. Without the account, nobody can find out who that was.
        """
        with explain_problems(), self._connection.transaction():
            # The database deletes their sessions, conversations and counters with it.
            deleted = self._connection.execute("DELETE FROM users WHERE id = %s", [user_id])
            if not deleted.rowcount:
                raise UnknownUserError(f"There is no user {user_id}. See: handbook users")
            insert_event(self._connection, None, Action.FORGOT, [str(user_id)])

    def _add_session(self, user_id: UUID, person: Person, token: str) -> None:
        # A good moment to tidy up: nobody can use these any more.
        self._connection.execute(
            "DELETE FROM sessions WHERE created_at <= now() - %s OR last_used_at <= now() - %s",
            [self._longest, self._idle],
        )
        self._connection.execute(
            "INSERT INTO sessions (token_hash, user_id, may_edit, groups) VALUES (%s, %s, %s, %s)",
            [_fingerprint(token), user_id, person.may_edit, sorted(person.groups)],
        )
        insert_event(self._connection, user_id, Action.SIGNED_IN)


def _fingerprint(token: str) -> bytes:
    """A password would need a slow function here. A long random text cannot be tried out."""
    return hashlib.sha256(token.encode()).digest()


@contextmanager
def borrow_session_store(pool: ConnectionPool, settings: Settings) -> Iterator[SessionStore]:
    """Take a shared connection for a moment."""
    with borrow_connection(pool, settings) as connection:
        yield PostgresSessionStore(connection, settings)


@contextmanager
def open_session_store(settings: Settings) -> Iterator[PostgresSessionStore]:
    """Open a connection of its own, for the commands about users."""
    with connect(settings) as connection:
        yield PostgresSessionStore(connection, settings)
