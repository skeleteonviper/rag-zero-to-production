"""How the programs that run for a long time write their log.

Many people can read a log, and it is often copied to other systems. So nothing about a person
belongs there: no name, no question, no address of a computer. What they did is in the record
(audit_store.py), which has its own rules.

The lines of the worker do name documents, because whoever looks after it must know which one
failed. The server never does. So name a document after its content, and not after a person.
"""

import logging
import re
import traceback
from types import TracebackType

from handbook_assistant.monitoring import RequestNumber

# In an address, these parts can say something about a person: "/documents/warning-anna.pdf".
PRIVATE_PART = re.compile(r"(?<=/)(documents|conversations|tickets|leave|answers(?!/stream$))/.+")


def log_with_time() -> None:
    """Show the time of every event. The server and the worker need it, a short command does not."""
    # "force" replaces the format of the command line.
    logging.basicConfig(level=logging.INFO, force=True)
    form = "%(asctime)s %(levelname)s %(request)s %(name)s: %(message)s"
    for handler in logging.getLogger().handlers:
        handler.addFilter(RequestNumber())
        handler.setFormatter(PrivateFormatter(form))
    for name in ("httpx", "httpx2"):  # they report every request to a model or the login service
        logging.getLogger(name).setLevel(logging.WARNING)


class PrivateFormatter(logging.Formatter):
    """Writes where an unexpected error happened and its kind, but not its text.

    Some errors repeat what they got. That can be the question of a person.
    """

    def formatException(
        self,
        ei: tuple[type[BaseException], BaseException, TracebackType | None]
        | tuple[None, None, None],
    ) -> str:
        """Describe an error, and the ones that led to it."""
        lines = []
        error = ei[1]
        seen: set[int] = set()
        while error is not None and id(error) not in seen:
            seen.add(id(error))
            places = "".join(traceback.format_tb(error.__traceback__))
            lines.append(
                f"{type(error).__name__} (its text is left out, it can be private)\n{places}"
            )
            error = error.__cause__ or error.__context__
        return "caused by ".join(lines).rstrip()


class PrivateRequests(logging.Filter):
    """Shortens the line that uvicorn writes about each request."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Leave out the address of the computer, and what can say something about a person."""
        match record.args:
            case (_, method, str(address), *others):
                address = address.partition("?")[0]  # after a login, "?" starts a secret code
                record.args = ("-", method, PRIVATE_PART.sub(r"\1/...", address), *others)
        return True
