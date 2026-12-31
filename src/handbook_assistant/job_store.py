"""Remember in the database which documents still need work.

The web API only writes down that there is something to do, which takes a moment. The worker does
it later. Because the list is in the database, nothing is lost when one of them stops.
"""

from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from typing import Literal, Protocol

import psycopg
from psycopg.rows import class_row
from psycopg_pool import ConnectionPool

from handbook_assistant.database import borrow_connection, connect, explain_problems
from handbook_assistant.settings import Settings


@dataclass(frozen=True)
class Job:
    """Make the stored handbook match one document: prepare it, or remove it."""

    document: str
    status: Literal["waiting", "running", "failed"]
    is_removal: bool = False
    attempts: int = 0
    done: int = 0  # how many pieces are prepared
    total: int = 0  # of how many. 0 means that we do not know yet
    problem: str = ""  # for the person who uploaded the document


@dataclass(frozen=True)
class Backlog:
    """How much work there is, for the people who look after the assistant."""

    worker_running: bool
    jobs: dict[str, int]  # how many have each status
    oldest_seconds: float  # since when the oldest could be done. 0 when there is nothing to do


class JobStore(Protocol):
    """Anything that can keep jobs. Fast tests use a fake one.

    Only the worker may use "take" and the functions after it, and only while it is the only writer
    of the handbook (ChunkStore.only_writer).
    """

    def add(self, document: str, *, is_removal: bool) -> None:
        """Ask for work on a document. An older job for it starts from the beginning."""
        ...

    def jobs(self) -> dict[str, Job]:
        """Return all jobs by the name of the document."""
        ...

    def settle(self, documents: Sequence[str]) -> None:
        """Forget the failed jobs of these documents, because they are fine now."""
        ...

    def announce_worker(self) -> None:
        """Let everybody know that a worker is running, until this connection ends."""
        ...

    def is_worker_running(self) -> bool:
        """Is there at least one worker?"""
        ...

    def is_due(self) -> bool:
        """Is there work to do now?"""
        ...

    def oldest_seconds(self) -> float:
        """Return for how long the oldest job could have been done. 0 when there is none."""
        ...

    def take(self) -> Job | None:
        """Start the next job, and count the attempt."""
        ...

    def show_progress(self, document: str, done: int, total: int) -> bool:
        """Remember how far the job is. Returns False when there is a newer job for it."""
        ...

    def finish(self, document: str) -> None:
        """The work is done, so forget the job."""
        ...

    def try_again(self, document: str, seconds: int, problem: str) -> None:
        """Let the job wait before its next attempt."""
        ...

    def fail(self, document: str, problem: str) -> None:
        """Give up, and keep the reason."""
        ...


# Another number than WRITER_LOCK in chunk_store.py.
WORKER_LOCK = 7_302

COLUMNS = "document, status, is_removal, attempts, done, total, problem"

# A job is due when its waiting time is over. A "running" job is due too: only one worker can take
# jobs at a time, so when another one gets the chance, the first has stopped halfway.
DUE = "((status = 'waiting' AND next_attempt <= now()) OR status = 'running')"


class PostgresJobStore:
    """Keeps the jobs in PostgreSQL."""

    def __init__(self, connection: psycopg.Connection) -> None:
        self._connection = connection

    def add(self, document: str, *, is_removal: bool) -> None:
        """Ask for work on a document. An older job for it starts from the beginning."""
        # If the worker is busy with an older version, this changes "running" back to "waiting".
        # The functions below only change running jobs, so the worker cannot end the new job.
        self._change(
            "INSERT INTO jobs (document, status, is_removal) VALUES (%s, 'waiting', %s)"
            " ON CONFLICT (document) DO UPDATE SET status = 'waiting',"
            " is_removal = excluded.is_removal, attempts = 0, next_attempt = now(), done = 0,"
            " total = 0, problem = ''",
            document,
            is_removal,
        )

    def jobs(self) -> dict[str, Job]:
        """Return all jobs by the name of the document."""
        return {job.document: job for job in self._read("SELECT {columns} FROM jobs")}

    def settle(self, documents: Sequence[str]) -> None:
        """Forget the failed jobs of these documents, because they are fine now."""
        self._change(
            "DELETE FROM jobs WHERE status = 'failed' AND document = ANY(%s)", list(documents)
        )

    def announce_worker(self) -> None:
        """Let everybody know that a worker is running, until this connection ends."""
        # Several workers can hold a "shared" lock together. The database releases it when the
        # connection ends, also after a crash. So this can never be out of date for long.
        with explain_problems(), self._connection.transaction():
            self._connection.execute("SELECT pg_advisory_lock_shared(%s)", [WORKER_LOCK])

    def is_worker_running(self) -> bool:
        """Is there at least one worker?"""
        with explain_problems(), self._connection.transaction():
            row = self._connection.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_locks"
                " JOIN pg_database ON pg_database.oid = pg_locks.database"
                " WHERE datname = current_database() AND locktype = 'advisory'"
                " AND classid = 0 AND objid = %s AND objsubid = 1 AND granted)",
                [WORKER_LOCK],
            ).fetchone()
        return row == (True,)

    def is_due(self) -> bool:
        """Is there work to do now?"""
        return bool(self._read("SELECT {columns} FROM jobs WHERE {due} LIMIT 1"))

    def oldest_seconds(self) -> float:
        """Return for how long the oldest job could have been done. 0 when there is none."""
        # A job that waits for its next attempt is not late.
        with explain_problems(), self._connection.transaction():
            row = self._connection.execute(
                "SELECT coalesce(extract(epoch FROM now() - min(next_attempt)), 0)::float8"  # noqa: S608 - only our own texts
                f" FROM jobs WHERE {DUE}"
            ).fetchone()
        return row[0] if row else 0

    def take(self) -> Job | None:
        """Start the next job, and count the attempt."""
        # Removals first: a deleted rule must not stay in the answers. Then the jobs with the
        # fewest attempts, so that a difficult document does not hold up the others.
        jobs = self._read(
            "UPDATE jobs SET status = 'running', attempts = attempts + 1, done = 0, total = 0"
            " WHERE document = (SELECT document FROM jobs WHERE {due}"
            " ORDER BY is_removal DESC, attempts, next_attempt LIMIT 1) RETURNING {columns}"
        )
        return jobs[0] if jobs else None

    def show_progress(self, document: str, done: int, total: int) -> bool:
        """Remember how far the job is. Returns False when there is a newer job for it."""
        return self._change(
            "UPDATE jobs SET done = %s, total = %s WHERE document = %s AND status = 'running'",
            done,
            total,
            document,
        )

    def finish(self, document: str) -> None:
        """The work is done, so forget the job."""
        self._change("DELETE FROM jobs WHERE document = %s AND status = 'running'", document)

    def try_again(self, document: str, seconds: int, problem: str) -> None:
        """Let the job wait before its next attempt."""
        self._change(
            "UPDATE jobs SET status = 'waiting', problem = %s,"
            " next_attempt = now() + make_interval(secs => %s)"
            " WHERE document = %s AND status = 'running'",
            problem,
            seconds,
            document,
        )

    def fail(self, document: str, problem: str) -> None:
        """Give up, and keep the reason."""
        self._change(
            "UPDATE jobs SET status = 'failed', problem = %s"
            " WHERE document = %s AND status = 'running'",
            problem,
            document,
        )

    def _change(self, command: str, *values: object) -> bool:
        """Run a command. Returns False when there was nothing to change."""
        with explain_problems(), self._connection.transaction():
            return self._connection.execute(command, values).rowcount > 0

    def _read(self, command: str) -> list[Job]:
        """Run a command, with our own texts in the places in brackets. Returns jobs."""
        command = command.format(columns=COLUMNS, due=DUE)
        with explain_problems(), self._connection.transaction():
            cursor = self._connection.cursor(row_factory=class_row(Job))
            return cursor.execute(command).fetchall()


@contextmanager
def open_job_store(settings: Settings) -> Iterator[JobStore]:
    """Connect to the database, and close the connection when we are done, also after an error."""
    with closing(connect(settings)) as connection:
        yield PostgresJobStore(connection)


@contextmanager
def borrow_job_store(pool: ConnectionPool, settings: Settings) -> Iterator[JobStore]:
    """Take a shared connection for a moment. The web API uses this."""
    with borrow_connection(pool, settings) as connection:
        yield PostgresJobStore(connection)
