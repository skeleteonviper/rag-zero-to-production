"""A page with all measurements, for a program such as Prometheus that looks at it regularly.

It has a port of its own, which only this computer can reach. So people who use the assistant never
see it, and it needs no login. It shows the counters from monitoring.py, and what we look up at this
moment: is the database there, does a worker run, how much work waits.
"""

import logging
import shutil
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from prometheus_client import REGISTRY, make_wsgi_app
from prometheus_client.core import GaugeMetricFamily, Metric
from prometheus_client.registry import Collector

from handbook_assistant.api.service import QuestionService
from handbook_assistant.errors import (
    DatabaseError,
    HandbookAssistantError,
    NoConnectionError,
    SettingsError,
)
from handbook_assistant.settings import Settings

log = logging.getLogger(__name__)

# How long a look at the state waits until the one before it has finished.
WAIT_SECONDS = 5


class State(Collector):
    """Looks up the state of the assistant each time that somebody opens the page."""

    def __init__(self, service: QuestionService, settings: Settings) -> None:
        self._service = service
        self._folder = settings.handbook_folder
        self._expects_backups = settings.keep_backups_days > 0
        self._turn = threading.Lock()

    def describe(self) -> list[Metric]:
        """Name nothing beforehand. Otherwise the start of the server would wait for a database."""
        return []

    def collect(self) -> Iterator[Metric]:
        """Return what we know. Something that we cannot find out is missing, and never a zero."""
        # Only one look at a time. If the database hangs, the looks would otherwise pile up, until
        # they have taken all the connections that people need.
        if not self._turn.acquire(timeout=WAIT_SECONDS):
            log.warning("The last look at the state of the assistant has not finished yet")
            yield _ready(False)
            return
        try:
            state = list(self._look())
        finally:
            self._turn.release()
        yield from state

    def _look(self) -> Iterator[Metric]:
        # Without a database, each attempt waits some seconds for it. So we stop after the first,
        # or Prometheus would give up and believe that the whole server is down.
        try:
            self._service.check_ready()
        except NoConnectionError as error:
            log.warning("Some measurements are missing: %s", error)
            yield _ready(False)
        except HandbookAssistantError:  # for example, the handbook is still empty
            yield _ready(False)
            yield from self._from_database()
        else:
            yield _ready(True)
            yield from self._from_database()
        yield from self._from_disk()

    def _from_database(self) -> Iterator[Metric]:
        try:
            backlog = self._service.library.backlog()
            ratings = self._service.count_ratings()
            last_backup = self._service.find_last_backup()
        except DatabaseError as error:
            log.warning("Some measurements are missing: %s", error)
            return
        yield GaugeMetricFamily(
            "handbook_worker_running", "1 when a worker runs", backlog.worker_running
        )
        jobs = GaugeMetricFamily("handbook_jobs", "Documents that need work", labels=["status"])
        for status, count in backlog.jobs.items():
            jobs.add_metric([status], count)
        yield jobs
        yield GaugeMetricFamily(
            "handbook_oldest_job_seconds",
            "How long the oldest document has been waiting for a worker, or is with it",
            backlog.oldest_seconds,
        )
        rated = GaugeMetricFamily(
            "handbook_rated_answers", "Answers rated in the last 7 days", labels=["rating"]
        )
        for rating, count in ratings.items():
            rated.add_metric([rating], count)
        yield rated
        if self._expects_backups:
            yield GaugeMetricFamily(
                "handbook_last_backup_timestamp_seconds",
                "When the last backup was made and tested, or 0 when there is none yet",
                last_backup.timestamp() if last_backup else 0,
            )

    def _from_disk(self) -> Iterator[Metric]:
        try:
            disk = shutil.disk_usage(self._folder)
        except OSError:
            return  # a network drive is away. "Ready" and the jobs tell more about that
        yield GaugeMetricFamily("handbook_disk_free_bytes", "Free space for documents", disk.free)
        yield GaugeMetricFamily("handbook_disk_bytes", "The size of that disk", disk.total)


def _ready(yes: bool) -> Metric:
    return GaugeMetricFamily("handbook_ready", "1 when people can ask questions", yes)


class _Server(ThreadingMixIn, WSGIServer):
    """A very small web server. The one in prometheus_client has a problem on Windows.

    There, two servers of the assistant could use the same port without an error, and only one of
    them would be watched.
    """

    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"

    def handle_error(self, request: object, client_address: object) -> None:
        """Somebody left or said nothing. The normal text would name their computer."""
        log.warning("A look at the measurements failed: %s", type(sys.exception()).__name__)


class _Quiet(WSGIRequestHandler):
    """Writes nothing to the log: somebody looks at this page several times a minute."""

    timeout = 10  # seconds. Somebody who connects and says nothing must not stay for ever

    def log_message(self, format: str, *args: object) -> None:
        """Say nothing."""


@contextmanager
def show_measurements(service: QuestionService, settings: Settings) -> Iterator[None]:
    """Offer the page until the server stops. With METRICS_PORT=0, there is none."""
    if not settings.metrics_port:
        yield
        return
    state = State(service, settings)
    REGISTRY.register(state)
    try:
        try:
            server = make_server(
                settings.metrics_host, settings.metrics_port, make_wsgi_app(), _Server, _Quiet
            )
        except OSError:
            # Going on without would be worse: nobody would notice that nobody is watching.
            raise SettingsError(
                f"The page with measurements cannot use {settings.metrics_host}:"
                f"{settings.metrics_port}. Another program, or another server of the assistant, "
                "may use this port. Choose another METRICS_PORT, or 0 for no measurements."
            ) from None
        log.info("Measurements: http://%s:%s", settings.metrics_host, settings.metrics_port)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
    finally:
        REGISTRY.unregister(state)
