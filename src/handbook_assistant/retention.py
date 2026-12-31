"""Delete what is older than we need it.

What we do not have, nobody can steal. The worker does this once an hour, so no person has to
remember it. The settings that start with KEEP_ say for how long we keep things.
"""

import logging
import time
from datetime import timedelta

import psycopg

from handbook_assistant.database import explain_problems
from handbook_assistant.errors import DatabaseError
from handbook_assistant.settings import Settings

log = logging.getLogger(__name__)

EVERY_SECONDS = 3600
AGAIN_SECONDS = 300  # after a problem

# Delete in small steps, so that nobody has to wait for us, also after a long time without a worker.
AT_ONCE = 1000

# What goes, and which rows of which table. Each one gets the time that we keep it. The database
# deletes the questions with their conversation, and everything about a user with their account.
OLD_THINGS = {
    "sessions": ("sessions", "token_hash", "created_at <= now() - %s"),
    "conversations": ("conversations", "id", "last_used_at <= now() - %s"),
    "tickets": ("tickets", "id", "closed_at <= now() - %s"),  # an open one stays with its account
    # In any state. So long after the last day, nobody needs the request any more.
    "leave requests": ("leave_requests", "id", "last_day <= now() - %s"),
    # A blocked account stays. Without it, the person could sign in again like a new one.
    "accounts": (
        "users",
        "id",
        "last_login_at <= now() - %s AND NOT is_blocked"
        " AND NOT EXISTS (SELECT 1 FROM sessions WHERE user_id = users.id)",
    ),
    "lines of the record": ("audit_events", "id", "happened_at <= now() - %s"),
}


class Cleaner:
    """Deletes old things from time to time."""

    def __init__(self, settings: Settings) -> None:
        self._times = {
            "sessions": timedelta(hours=settings.session_hours),
            "conversations": timedelta(days=settings.keep_conversations_days),
            "tickets": timedelta(days=settings.keep_tickets_days),
            "leave requests": timedelta(days=settings.keep_leave_days),
            "accounts": timedelta(days=settings.keep_accounts_days),
            "lines of the record": timedelta(days=settings.keep_audit_days),
        }
        self._next = 0.0

    def clean_if_due(self, connection: psycopg.Connection) -> None:
        """Clean up at the start, and then once an hour."""
        if time.monotonic() < self._next:
            return
        pause = EVERY_SECONDS
        for name, kept in self._times.items():
            try:
                if deleted := _delete_old(connection, name, kept):
                    log.info("Deleted because of their age: %s %s", deleted, name)
            except DatabaseError as error:
                # Go on with the others, and with the documents that wait for us.
                log.error("Old %s could not be deleted: %s", name, error)
                pause = AGAIN_SECONDS
        self._next = time.monotonic() + pause


def _delete_old(connection: psycopg.Connection, name: str, kept: timedelta) -> int:
    table, key, is_old = OLD_THINGS[name]
    # Leave out a row that somebody is using at this moment: we come back in an hour. So nobody
    # waits for us, and we wait for nobody. "FOR UPDATE" also looks at the time once more, in case
    # the row has become young again since we started. But nobody ever changes a line of the record,
    # and the worker has no right to do so. There, it must do without.
    lock = "" if table == "audit_events" else "FOR UPDATE SKIP LOCKED"
    total = 0
    while True:
        with explain_problems(), connection.transaction():
            deleted = connection.execute(
                f"DELETE FROM {table} WHERE {key} = ANY(ARRAY("  # noqa: S608 - only our own texts
                f"SELECT {key} FROM {table} WHERE {is_old}"
                f" LIMIT {AT_ONCE} {lock}))",
                [kept],
            ).rowcount
        total += deleted
        if deleted < AT_ONCE:
            return total
