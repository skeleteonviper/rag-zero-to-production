"""Keep the tickets for the IT desk.

A company that already has a system for tickets can connect it here: write one class with the
functions of TicketStore. That class must also write the lines in the record. And the company must
delete old tickets there, because retention.py and "handbook forget" only know our own table.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool

from handbook_assistant.audit_store import Action, insert_event
from handbook_assistant.database import borrow_connection, explain_problems
from handbook_assistant.errors import TicketAlreadySentError, UnknownTicketError
from handbook_assistant.settings import Settings

# The IT desk works on the oldest ones first. More than these do not fit on a useful page.
MOST_OPEN_TICKETS = 500


@dataclass(frozen=True)
class Ticket:
    """Something that the IT desk should do."""

    id: UUID
    number: int  # short, so that people can say it on the phone
    title: str
    description: str
    created_at: datetime
    closed_at: datetime | None


@dataclass(frozen=True)
class OpenTicket:
    """A ticket as the IT desk sees it: with the person who needs help."""

    ticket: Ticket
    name: str
    email: str


class TicketStore(Protocol):
    """Anything that can keep tickets. Fast tests use a fake one."""

    def check_ready(self) -> None:
        """Raise an error when tickets cannot be kept."""
        ...

    def exists(self, owner: UUID, ticket_id: UUID) -> bool:
        """Has this user already created this ticket?"""
        ...

    def create(self, owner: UUID, ticket_id: UUID, title: str, description: str) -> Ticket:
        """Create a ticket. When there is the same one already, only return it.

        So a second click, or a program that sends again after a lost reply, makes no second one.
        Raise TicketAlreadySentError when the text is another one now: else the person would
        believe that their change has arrived. Raise UnknownTicketError when the id belongs to
        somebody else.
        """
        ...

    def of_user(self, owner: UUID) -> list[Ticket]:
        """Return the tickets of this user, newest first."""
        ...

    def open_tickets(self) -> list[OpenTicket]:
        """Return the open tickets of everybody, oldest first, but not more than 500."""
        ...

    def close(self, ticket_id: UUID, closed_by: UUID) -> None:
        """Mark a ticket as done. Raise UnknownTicketError when there is no open one."""
        ...


class PostgresTicketStore:
    """Keeps the tickets in PostgreSQL."""

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def check_ready(self) -> None:
        """Raise an error when the table is missing, for example after an update."""
        with explain_problems(), self._connection.transaction():
            self._connection.execute("SELECT FROM tickets LIMIT 1")

    def exists(self, owner: UUID, ticket_id: UUID) -> bool:
        """Has this user already created this ticket?"""
        with explain_problems(), self._connection.transaction():
            return bool(self._read("WHERE tickets.id = %s AND user_id = %s", [ticket_id, owner]))

    def create(self, owner: UUID, ticket_id: UUID, title: str, description: str) -> Ticket:
        """Create a ticket, or return the one that this user has already created with this id."""
        with explain_problems(), self._connection.transaction():
            created = self._connection.execute(
                "INSERT INTO tickets (id, user_id, title, description) VALUES (%s, %s, %s, %s)"
                " ON CONFLICT (id) DO NOTHING",
                [ticket_id, owner, title, description],
            )
            if created.rowcount:
                insert_event(self._connection, owner, Action.CREATED_TICKET, [str(ticket_id)])
            found = self._read("WHERE tickets.id = %s AND user_id = %s", [ticket_id, owner])
        if not found:
            raise UnknownTicketError
        ticket = found[0].ticket
        if (ticket.title, ticket.description) != (title, description):
            raise TicketAlreadySentError
        return ticket

    def of_user(self, owner: UUID) -> list[Ticket]:
        """Return the tickets of this user, newest first."""
        with explain_problems(), self._connection.transaction():
            found = self._read("WHERE user_id = %s ORDER BY number DESC", [owner])
        return [one.ticket for one in found]

    def open_tickets(self) -> list[OpenTicket]:
        """Return the open tickets of everybody, oldest first."""
        with explain_problems(), self._connection.transaction():
            return self._read(
                "WHERE closed_at IS NULL ORDER BY number LIMIT %s", [MOST_OPEN_TICKETS]
            )

    def close(self, ticket_id: UUID, closed_by: UUID) -> None:
        """Mark a ticket as done."""
        with explain_problems(), self._connection.transaction():
            closed = self._connection.execute(
                "UPDATE tickets SET closed_at = now() WHERE id = %s AND closed_at IS NULL",
                [ticket_id],
            )
            if not closed.rowcount:
                raise UnknownTicketError
            insert_event(self._connection, closed_by, Action.CLOSED_TICKET, [str(ticket_id)])

    def _read(self, condition: str, values: list[object]) -> list[OpenTicket]:
        command = (
            "SELECT name, email, tickets.id, number, title, description, tickets.created_at,"
            " closed_at FROM tickets JOIN users ON users.id = user_id "
        )
        rows = self._connection.execute(command + condition, values).fetchall()
        return [OpenTicket(Ticket(*fields), name, email) for name, email, *fields in rows]


@contextmanager
def borrow_ticket_store(pool: ConnectionPool, settings: Settings) -> Iterator[TicketStore]:
    """Take a shared connection for a moment."""
    with borrow_connection(pool, settings) as connection:
        yield PostgresTicketStore(connection)
