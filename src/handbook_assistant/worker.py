"""Prepare documents in the background, one after the other, and delete what is too old.

This is a program of its own, so a large document never slows down the web server. It may stop at
any moment, also in the middle of a document: the next start begins that one again. You can start
a second worker as a reserve. Only one works at a time, and if one stops, the other goes on.
"""

import logging
import time
from collections.abc import Callable
from contextlib import closing
from functools import partial

from handbook_assistant.access import read_rules
from handbook_assistant.chunk_store import ChunkStore, PostgresChunkStore
from handbook_assistant.database import connect
from handbook_assistant.documents import ReadingProcess
from handbook_assistant.embedding_model import EmbeddingModel
from handbook_assistant.errors import (
    AccessRulesError,
    DatabaseError,
    DocumentError,
    HandbookAssistantError,
    OtherWriterError,
    UnreadableFileError,
)
from handbook_assistant.ingestion import ReadDocument, read_here, update_document
from handbook_assistant.job_store import Job, JobStore, PostgresJobStore
from handbook_assistant.retention import Cleaner
from handbook_assistant.settings import Settings

log = logging.getLogger(__name__)

# How long to wait before we look for new work.
LOOK_AGAIN_SECONDS = 2

# How long to wait when the database is down.
DATABASE_SECONDS = 10

# How long to wait after each failed attempt. A service that is down gets more time each time.
# Together this is more than three hours. After the last attempt, a person must decide.
WAITING_SECONDS = (10, 60, 300, 900, 3600, 3600, 3600)
MOST_ATTEMPTS = len(WAITING_SECONDS) + 1

# The person who uploaded a document sees these. What exactly went wrong is in the log.
NOT_YET = "This did not work yet. We will try again."
GIVEN_UP = "This did not work. Please try again later, or ask the people who run the assistant."


class _NewerJobError(Exception):
    """Somebody has replaced or deleted the document that we are preparing."""


def work(settings: Settings, model: EmbeddingModel) -> None:
    """Work until somebody stops the program."""
    log.info("Waiting for documents. Press Ctrl+C to stop.")
    rules, cleaner = RulesKeeper(settings), Cleaner(settings)
    while True:
        try:
            with closing(connect(settings)) as connection, ReadingProcess() as reading:
                store, jobs = PostgresChunkStore(connection), PostgresJobStore(connection)
                jobs.announce_worker()
                while True:
                    rules.update(store)
                    cleaner.clean_if_due(connection)
                    update = partial(rules.update, store)
                    if not work_once(settings, model, store, jobs, update, reading.read):
                        time.sleep(LOOK_AGAIN_SECONDS)
        except DatabaseError as error:
            log.warning("%s Trying again in %s seconds.", error, DATABASE_SECONDS)
            time.sleep(DATABASE_SECONDS)


class RulesKeeper:
    """Brings changes of access.toml into the database.

    We look every few seconds, and also in the middle of a large document. So nobody can read for
    a long time what they may not read any more.
    """

    def __init__(self, settings: Settings) -> None:
        self._folder = settings.handbook_folder
        self._last_problem = ""

    def update(self, store: ChunkStore) -> None:
        """Use the rules in the file. When they are wrong, the old ones stay."""
        problem = ""
        try:
            rules = read_rules(self._folder)
            if rules != store.rules():
                store.set_rules(rules)
                log.info("Now using the new rules in access.toml.")  # they can name people
        except AccessRulesError as error:
            problem = str(error)
        if problem and problem != self._last_problem:  # say it once, not every two seconds
            log.error("The old rules about who may read what stay in use. %s", problem)
        self._last_problem = problem


def work_once(
    settings: Settings,
    model: EmbeddingModel,
    store: ChunkStore,
    jobs: JobStore,
    in_between: Callable[[], None] = lambda: None,
    read: ReadDocument = read_here,
) -> bool:
    """Do the next job. Returns False when there was nothing to do.

    "in_between" is called again and again during the work.
    """
    # Look first without the lock. Otherwise we would hold it again and again for nothing, and
    # "handbook ingest" could not start.
    if not jobs.is_due():
        return False
    try:
        with store.only_writer():
            job = jobs.take()
            if job:
                _do(job, settings, model, store, jobs, in_between, read)
            return job is not None
    except OtherWriterError:
        return False  # another worker or "handbook ingest" is busy


def _do(
    job: Job,
    settings: Settings,
    model: EmbeddingModel,
    store: ChunkStore,
    jobs: JobStore,
    in_between: Callable[[], None],
    read: ReadDocument,
) -> None:
    """Do one job, and write down how it ended."""
    name = job.document
    if job.attempts > MOST_ATTEMPTS:
        # Normally we give up below. We only get here when the program itself stopped each time,
        # for example because a document needs more memory than we have.
        log.error("%s: given up, because the worker stopped at every attempt", name)
        jobs.fail(name, GIVEN_UP)
        return

    def show_progress(done: int, total: int) -> None:
        in_between()
        if not jobs.show_progress(name, done, total):
            raise _NewerJobError

    log.info("%s: attempt %s", name, job.attempts)
    try:
        what = update_document(
            settings,
            model,
            store,
            name,
            may_remove=job.is_removal,
            progress=show_progress,
            read=read,
        )
    except _NewerJobError:
        # The document was replaced or deleted. Finishing the old one would waste time.
        log.info("%s: stopped, because there is newer work for it", name)
    except UnreadableFileError as error:
        # The file is there, but another program or a network drive is in the way.
        log.warning("%s: attempt %s failed: %s", name, job.attempts, error)
        _wait_or_give_up(job, jobs)
    except DocumentError as error:
        # Something is wrong with the document, so another attempt would not help.
        log.warning("%s: %s", name, error)
        jobs.fail(name, str(error))
    except (HandbookAssistantError, OSError) as error:
        # A model, the database or a network drive is down.
        log.warning("%s: attempt %s failed: %s", name, job.attempts, error)
        _wait_or_give_up(job, jobs)
    except Exception:
        # A mistake in our code. One document must not stop the others.
        log.exception("%s: attempt %s failed", name, job.attempts)
        _wait_or_give_up(job, jobs)
    else:
        log.info("%s: %s", name, what)
        jobs.finish(name)


def _wait_or_give_up(job: Job, jobs: JobStore) -> None:
    if job.attempts < MOST_ATTEMPTS:
        jobs.try_again(job.document, WAITING_SECONDS[job.attempts - 1], NOT_YET)
    else:
        log.error("%s: given up after %s attempts", job.document, job.attempts)
        jobs.fail(job.document, GIVEN_UP)
