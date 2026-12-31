"""Read documents in a process of its own, which we can end.

A damaged document, or one that somebody has made on purpose, can keep a reader busy for hours or
fall over. In our own process, nothing could stop that. Here, we end the child process and go on.
What we cannot stop here is a child that fills the memory of the whole computer. The limits in the
readers make this hard, and in a container, "mem_limit" in deploy/compose.yaml ends it.
"""

import logging
import multiprocessing
import os
import signal
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import TracebackType
from typing import Any, Protocol, Self

from handbook_assistant.documents.loading import read_document
from handbook_assistant.documents.sections import Chunk
from handbook_assistant.errors import DocumentError, UnreadableFileError

logger = logging.getLogger(__name__)

# A PDF with a thousand pages needs a few minutes.
LONGEST_SECONDS = 20 * 60
# How often we do something else while we wait.
LOOK_AROUND_SECONDS = 2


class Connection(Protocol):
    """One end of the line between the two processes. Its real type depends on the system."""

    def send(self, message: Any) -> None:
        """Send any Python object."""
        ...

    def recv(self) -> Any:
        """Wait for the next object. Raise EOFError when the other end is closed."""
        ...

    def poll(self, seconds: float) -> bool:
        """Wait until there is something to receive, but not longer than this."""
        ...

    def close(self) -> None:
        """End the line."""
        ...


class ReadingProcess:
    """Reads one document after the other. Use it with "with", so that the process ends."""

    def __init__(self) -> None:
        # "spawn" starts a fresh Python. It is the same on all systems, and the child gets no copy
        # of our open connections.
        self._start_with = multiprocessing.get_context("spawn")
        self._child: multiprocessing.process.BaseProcess | None = None
        self._connection: Connection | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._end()

    def read(self, path: Path, name: str, limit: int, waiting: Callable[[], None]) -> list[Chunk]:
        """Do the same as read_document. "waiting" is called every few seconds."""
        try:
            return self._read(path, name, limit, waiting)
        except DocumentError:
            raise
        except BaseException:
            self._end()  # it is still busy with a document that nobody wants any more
            raise

    def _read(self, path: Path, name: str, limit: int, waiting: Callable[[], None]) -> list[Chunk]:
        end = time.monotonic() + LONGEST_SECONDS
        connection = self._ready_connection()
        with self._explain_lost_child():
            connection.send((path, name, limit))
            is_ready = connection.poll(LOOK_AROUND_SECONDS)
        while not is_ready:
            waiting()
            if time.monotonic() > end:
                self._end()
                raise DocumentError(
                    f"Reading it took more than {LONGEST_SECONDS // 60} minutes. Cut it into "
                    "smaller documents, or save it again with another program."
                )
            with self._explain_lost_child():
                is_alive = self._child is not None and self._child.is_alive()
                is_ready = connection.poll(LOOK_AROUND_SECONDS)
                # Windows does not close the line when the child dies during its start.
                if not is_alive and not is_ready:
                    raise EOFError
        with self._explain_lost_child():
            result, warnings = connection.recv()
        for warning in warnings:
            logger.warning("%s", warning)
        if isinstance(result, Exception):
            raise result
        chunks: list[Chunk] = result
        return chunks

    @contextmanager
    def _explain_lost_child(self) -> Iterator[None]:
        """The child has died, for example because the system had no memory left.

        Another attempt would end the same way, so we blame the document.
        """
        try:
            yield
        except (EOFError, OSError):
            self._end()
            raise DocumentError(
                "It cannot be read, because it needs too much memory or is damaged."
            ) from None

    def _ready_connection(self) -> Connection:
        """Start the child if there is none. Starting takes a second, so we keep it."""
        if self._connection is not None and self._child is not None and self._child.is_alive():
            return self._connection
        self._end()  # it may have died while it waited, which is not the fault of this document
        connection, other_end = self._start_with.Pipe()
        # "daemon": Python ends it when we end normally. "_leave_with_parent" does the rest.
        child = self._start_with.Process(target=_serve, args=(other_end,), daemon=True)
        try:
            child.start()
        except OSError as error:
            connection.close()
            raise UnreadableFileError(
                "It cannot be read now, because the computer has no room for another program."
            ) from error
        finally:
            other_end.close()  # only the child has it now, so we notice when the child is gone
        self._connection, self._child = connection, child
        return connection

    def _end(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
        if self._child is not None:
            self._child.kill()  # a busy child does not listen to anything softer
            self._child.join()
            self._child = None


def _leave_with_parent() -> None:
    """End this process when the parent is gone, also in the middle of a document."""
    if parent := multiprocessing.parent_process():
        parent.join()
        os._exit(1)


def _serve(connection: Connection) -> None:
    """Work in the child: read what we are asked for, until the other end is closed."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # after Ctrl+C, the parent ends us
    threading.Thread(target=_leave_with_parent, daemon=True).start()
    warnings: list[str] = []

    def collect(record: logging.LogRecord) -> bool:
        warnings.append(record.getMessage())
        return False

    # The parent decides how warnings look, so they travel with the result.
    handler = logging.Handler(logging.WARNING)
    handler.addFilter(collect)
    logging.getLogger().addHandler(handler)
    while True:
        try:
            path, name, limit = connection.recv()
        except EOFError:
            return
        warnings.clear()
        result: list[Chunk] | Exception
        try:
            result = read_document(path, name, limit)
        except Exception as error:
            result = error
        connection.send((result, list(warnings)))
