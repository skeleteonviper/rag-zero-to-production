"""Count how often people use the assistant, and stop at a limit.

One person, or a program with their login, could otherwise ask thousands of questions. That costs
money with a hosted model, and with an own one, nobody else would get an answer.

The numbers are in the database. So they also count when several servers run, or one starts again.
"""

import math
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol
from uuid import UUID

import psycopg
from psycopg_pool import ConnectionPool

from handbook_assistant.database import borrow_connection, explain_problems
from handbook_assistant.errors import LimitError
from handbook_assistant.settings import Settings

HOUR, DAY = timedelta(hours=1), timedelta(days=1)


@dataclass(frozen=True)
class Limit:
    """How often something may happen in a time."""

    kind: str
    user_id: UUID | None  # None: everybody together
    most: int
    time: timedelta
    reason: str  # what we tell the person who has reached it


class UsageStore(Protocol):
    """Anything that can count. Fast tests use a fake one."""

    def check_ready(self) -> None:
        """Raise an error when nothing can be counted."""
        ...

    def use(self, limits: Sequence[Limit]) -> None:
        """Count one use for each limit. Raise LimitError, and count nothing, if one is reached."""
        ...


class PostgresUsageStore:
    """Counts in PostgreSQL.

    The time starts with the first use, and ends for all uses together. So right around its end, a
    person can do up to twice as much. That is good enough to stop a flood, and needs only one row.
    """

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def check_ready(self) -> None:
        """Raise an error when the table is missing, for example after an update."""
        with explain_problems(), self._connection.transaction():
            self._connection.execute("SELECT FROM usage LIMIT 1")

    def use(self, limits: Sequence[Limit]) -> None:
        """Count one use for each limit, or none at all."""
        # An error ends the transaction, and then the database forgets all changes in it.
        with explain_problems(), self._connection.transaction():
            for limit in limits:
                self._count(limit)

    def _count(self, limit: Limit) -> None:
        what = {
            "user": limit.user_id,
            "kind": limit.kind,
            "most": limit.most,
            "time": limit.time,
        }
        # All in one step. If we first looked and then wrote, ten requests at the same moment would
        # all see that there is still room for one.
        counted = self._connection.execute(
            "INSERT INTO usage AS old (user_id, kind, used) VALUES (%(user)s, %(kind)s, 1)"
            " ON CONFLICT (user_id, kind) DO UPDATE SET"
            "  used = CASE WHEN old.started_at <= now() - %(time)s THEN 1 ELSE old.used + 1 END,"
            "  started_at = CASE WHEN old.started_at <= now() - %(time)s"
            "   THEN now() ELSE old.started_at END"
            " WHERE old.used < %(most)s OR old.started_at <= now() - %(time)s",
            what,
        )
        if counted.rowcount:
            return
        row = self._connection.execute(
            "SELECT extract(epoch FROM started_at + %(time)s - now())::float FROM usage"
            " WHERE user_id IS NOT DISTINCT FROM %(user)s AND kind = %(kind)s",
            what,
        ).fetchone()
        raise LimitError(limit.reason, max(1, math.ceil(row[0])) if row else 1)


@contextmanager
def borrow_usage_store(pool: ConnectionPool, settings: Settings) -> Iterator[UsageStore]:
    """Take a shared connection for a moment."""
    with borrow_connection(pool, settings) as connection:
        yield PostgresUsageStore(connection)
