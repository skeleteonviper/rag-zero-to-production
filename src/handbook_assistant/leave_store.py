"""Keep the requests for leave, and the step that each one has reached.

A request goes from one state to the next, and only in these ways:

    waiting  ->  approved   a manager says yes
             ->  declined   a manager says no, with a reason
             ->  withdrawn  the person does not want it any more

The steps can be days apart, and the server may restart in between. So the state is in the database,
and not in a conversation or in the memory of a model. The days of a request never change: a manager
approves exactly what they have seen.

Nobody can cancel an approved leave here: the manager has planned with it, so they need to talk.

A company that already has a system for leave can connect it here, like in ticket_store.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool

from handbook_assistant.audit_store import Action, insert_event
from handbook_assistant.database import borrow_connection, explain_problems
from handbook_assistant.errors import (
    LeaveConflictError,
    OwnRequestError,
    UnknownLeaveError,
    WrongLeaveError,
)
from handbook_assistant.settings import Settings

# The managers decide about the oldest ones first. More than these do not fit on a useful page.
MOST_WAITING = 500

LONGEST_LEAVE = 366  # days, with the weekends
EARLIEST = 730  # days before the leave

CHANGED = "You have already sent this request, with other days. Look at your requests first."
OVERLAP = "You already have a request for some of these days. Withdraw it first."
TAKEN = "Some of these days are already approved. Ask only for the others, or talk to your manager."
DECIDED = "Somebody has already decided about this request, or it was withdrawn."


class LeaveState(StrEnum):
    """The steps of a request."""

    WAITING = "waiting"
    APPROVED = "approved"
    DECLINED = "declined"
    WITHDRAWN = "withdrawn"


@dataclass(frozen=True)
class LeaveRequest:
    """The days that a person wants to take off, and what became of it."""

    id: UUID
    first_day: date
    last_day: date
    state: LeaveState
    created_at: datetime
    decided_at: datetime | None
    decided_by: str  # the name of the manager, or empty
    reason: str  # why not. Empty unless it was declined

    @property
    def working_days(self) -> int:
        """How many days it takes from the person's leave."""
        return count_working_days(self.first_day, self.last_day)


@dataclass(frozen=True)
class WaitingRequest:
    """A request as a manager sees it: with the person, and what they have taken already."""

    request: LeaveRequest
    name: str
    email: str
    # The working days that are approved in the year of the request.
    approved_days: int


def count_working_days(first_day: date, last_day: date) -> int:
    """Count the days from Monday to Friday. We do not know the public holidays of a country."""
    days = (last_day - first_day).days + 1
    weeks, rest = divmod(days, 7)
    return weeks * 5 + sum((first_day.weekday() + day) % 7 < 5 for day in range(rest))


def wrong_dates(first_day: date, last_day: date, today: date) -> str:
    """Return what is wrong with these days, for the person. Empty means nothing."""
    if last_day < first_day:
        return "The last day is before the first day."
    # Not "before today": for somebody in the west, it may still be yesterday.
    if first_day < today - timedelta(days=1):
        return "The first day is in the past. Please talk to your manager."
    if (last_day - first_day).days >= LONGEST_LEAVE:
        return "This is more than a year. Please talk to your manager."
    if (first_day - today).days > EARLIEST:
        return "This is more than two years away."
    if not count_working_days(first_day, last_day):
        return "These days are only a weekend."
    return ""


class LeaveStore(Protocol):
    """Anything that can keep requests for leave. Fast tests use a fake one."""

    def check_ready(self) -> None:
        """Raise an error when requests cannot be kept."""
        ...

    def exists(self, owner: UUID, request_id: UUID) -> bool:
        """Has this user already sent this request?"""
        ...

    def create(self, owner: UUID, request_id: UUID, first_day: date, last_day: date) -> None:
        """Send a request. When there is the same one already, do nothing.

        Raise LeaveConflictError when it was sent with other days, and WrongLeaveError when another
        request of this user, which waits or is approved, has some of the same days. Raise
        UnknownLeaveError when the id belongs to somebody else.
        """
        ...

    def of_user(self, owner: UUID) -> list[LeaveRequest]:
        """Return the requests of this user, newest first."""
        ...

    def waiting(self, manager: UUID) -> list[WaitingRequest]:
        """Return what this manager can decide, oldest first, but not more than 500.

        Their own requests are not among them.
        """
        ...

    def withdraw(self, owner: UUID, request_id: UUID) -> None:
        """Take a request back that is still waiting."""
        ...

    def decide(self, manager: UUID, request_id: UUID, approved: bool, reason: str) -> None:
        """Approve or decline a request that is still waiting.

        Raise OwnRequestError when it is their own one, and LeaveConflictError when somebody else
        was faster.
        """
        ...


class PostgresLeaveStore:
    """Keeps the requests in PostgreSQL."""

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def check_ready(self) -> None:
        """Raise an error when the table is missing, for example after an update."""
        with explain_problems(), self._connection.transaction():
            self._connection.execute("SELECT FROM leave_requests LIMIT 1")

    def exists(self, owner: UUID, request_id: UUID) -> bool:
        """Has this user already sent this request?"""
        with explain_problems(), self._connection.transaction():
            row = self._connection.execute(
                "SELECT 1 FROM leave_requests WHERE id = %s AND user_id = %s", [request_id, owner]
            ).fetchone()
        return row is not None

    def create(self, owner: UUID, request_id: UUID, first_day: date, last_day: date) -> None:
        """Send a request, unless it is there already."""
        with explain_problems(), self._connection.transaction():
            # Two requests of the same person wait for each other here. Otherwise, both could look
            # for the same days at the same moment, and both would find nothing.
            self._connection.execute("SELECT FROM users WHERE id = %s FOR NO KEY UPDATE", [owner])
            sent = self._connection.execute(
                "SELECT user_id, first_day, last_day FROM leave_requests WHERE id = %s",
                [request_id],
            ).fetchone()
            if sent:
                if sent[0] != owner:
                    raise UnknownLeaveError
                if sent[1:] != (first_day, last_day):
                    raise LeaveConflictError(CHANGED)
                return
            others = self._connection.execute(
                "SELECT state FROM leave_requests WHERE user_id = %s"
                " AND state IN ('waiting', 'approved') AND first_day <= %s AND last_day >= %s",
                [owner, last_day, first_day],
            ).fetchall()
            if others:
                # Nobody can withdraw what is approved, so do not tell them to.
                is_approved = (LeaveState.APPROVED.value,) in others
                raise WrongLeaveError(TAKEN if is_approved else OVERLAP)
            self._connection.execute(
                "INSERT INTO leave_requests (id, user_id, first_day, last_day)"
                " VALUES (%s, %s, %s, %s)",
                [request_id, owner, first_day, last_day],
            )
            insert_event(self._connection, owner, Action.REQUESTED_LEAVE, [str(request_id)])

    def of_user(self, owner: UUID) -> list[LeaveRequest]:
        """Return the requests of this user, newest first."""
        with explain_problems(), self._connection.transaction():
            rows = self._connection.execute(
                "SELECT leave_requests.id, first_day, last_day, state, leave_requests.created_at,"
                " decided_at, coalesce(managers.name, ''), reason"
                " FROM leave_requests LEFT JOIN users AS managers ON managers.id = decided_by"
                " WHERE user_id = %s ORDER BY leave_requests.created_at DESC, leave_requests.id",
                [owner],
            ).fetchall()
        return [_request(*row) for row in rows]

    def waiting(self, manager: UUID) -> list[WaitingRequest]:
        """Return what this manager can decide, oldest first."""
        with explain_problems(), self._connection.transaction():
            rows = self._connection.execute(
                "SELECT leave_requests.id, first_day, last_day, state, leave_requests.created_at,"
                " NULL::timestamptz, '', '', name, email, user_id"
                " FROM leave_requests JOIN users ON users.id = user_id"
                " WHERE state = 'waiting' AND user_id <> %s"
                " ORDER BY leave_requests.created_at, leave_requests.id LIMIT %s",
                [manager, MOST_WAITING],
            ).fetchall()
            approved = self._connection.execute(
                "SELECT user_id, first_day, last_day FROM leave_requests"
                " WHERE state = 'approved' AND user_id = ANY(%s)",
                [[row[-1] for row in rows]],
            ).fetchall()
        found = []
        for *parts, name, email, owner in rows:
            request = _request(*parts)
            taken = [(first, last) for whose, first, last in approved if whose == owner]
            days = days_in_year(taken, request.first_day.year)
            found.append(WaitingRequest(request, name, email, days))
        return found

    def withdraw(self, owner: UUID, request_id: UUID) -> None:
        """Take a request back that is still waiting."""
        with explain_problems(), self._connection.transaction():
            changed = self._connection.execute(
                "UPDATE leave_requests SET state = 'withdrawn'"
                " WHERE id = %s AND user_id = %s AND state = 'waiting'",
                [request_id, owner],
            )
            if not changed.rowcount:
                self._explain(request_id, owner)
            insert_event(self._connection, owner, Action.WITHDREW_LEAVE, [str(request_id)])

    def decide(self, manager: UUID, request_id: UUID, approved: bool, reason: str) -> None:
        """Approve or decline a request that is still waiting."""
        state = LeaveState.APPROVED if approved else LeaveState.DECLINED
        with explain_problems(), self._connection.transaction():
            # The state is a part of the condition. So of two managers at the same moment, only one
            # can change it.
            changed = self._connection.execute(
                "UPDATE leave_requests"
                " SET state = %s, reason = %s, decided_by = %s, decided_at = now()"
                " WHERE id = %s AND user_id <> %s AND state = 'waiting'",
                [state.value, reason, manager, request_id, manager],
            )
            if not changed.rowcount:
                self._explain(request_id, None, manager)
            action = Action.APPROVED_LEAVE if approved else Action.DECLINED_LEAVE
            insert_event(self._connection, manager, action, [str(request_id)])

    def _explain(self, request_id: UUID, owner: UUID | None, manager: UUID | None = None) -> None:
        """Raise the error that says why nothing was changed."""
        row = self._connection.execute(
            "SELECT user_id FROM leave_requests WHERE id = %s", [request_id]
        ).fetchone()
        if not row or owner not in (None, row[0]):
            raise UnknownLeaveError
        if row[0] == manager:
            raise OwnRequestError(f"User {manager} wanted to decide about their own request.")
        raise LeaveConflictError(DECIDED)


def days_in_year(taken: list[tuple[date, date]], year: int) -> int:
    """Count the working days of these periods. A leave over New Year counts in both years."""
    start, end = date(year, 1, 1), date(year, 12, 31)
    return sum(
        count_working_days(max(first, start), min(last, end))
        for first, last in taken
        if first <= end and last >= start
    )


def _request(
    request_id: UUID,
    first_day: date,
    last_day: date,
    state: str,
    created_at: datetime,
    decided_at: datetime | None,
    decided_by: str,
    reason: str,
) -> LeaveRequest:
    known = LeaveState(state)
    return LeaveRequest(
        request_id, first_day, last_day, known, created_at, decided_at, decided_by, reason
    )


@contextmanager
def borrow_leave_store(pool: ConnectionPool, settings: Settings) -> Iterator[LeaveStore]:
    """Take a shared connection for a moment."""
    with borrow_connection(pool, settings) as connection:
        yield PostgresLeaveStore(connection)
