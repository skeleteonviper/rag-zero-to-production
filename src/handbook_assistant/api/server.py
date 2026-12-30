"""Run the web API until somebody stops it."""

import logging

import uvicorn

from handbook_assistant.api.application import create_app
from handbook_assistant.api.service import open_service
from handbook_assistant.errors import DatabaseError
from handbook_assistant.logs import log_with_time
from handbook_assistant.settings import Settings

log = logging.getLogger(__name__)

# This computer only. A server for the whole company needs https, and a program in front of this one
# that provides it (lesson 23).
HOST = "127.0.0.1"

# When we stop the server, people who are waiting for an answer still get it, up to this long.
FINISH_SECONDS = 30


class _WithoutQuery(logging.Filter):
    """Keeps what comes after "?" out of the log: after a login, that is a secret code."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Shorten the address in uvicorn's line about a request."""
        if isinstance(record.args, tuple):
            record.args = tuple(
                part.split("?")[0] if isinstance(part, str) else part for part in record.args
            )
        return True


def serve(settings: Settings, port: int) -> None:
    """Open what the requests share, then answer them."""
    log_with_time()
    logging.getLogger("uvicorn.access").addFilter(_WithoutQuery())
    public_url = settings.public_url or f"http://localhost:{port}"
    if not settings.login_editors:
        log.warning("Nobody may change documents on the page, because LOGIN_EDITORS is empty.")
    with open_service(settings) as service:
        try:
            service.check_ready()
        except DatabaseError as error:
            # Start anyway: the server is ready as soon as the database is.
            log.warning("Not ready yet: %s", error)
        log.info("Open the chat page in your browser: %s", public_url)
        uvicorn.run(
            create_app(service, settings, public_url),
            host=HOST,
            port=port,
            log_config=None,  # use our own format
            server_header=False,
            timeout_graceful_shutdown=FINISH_SECONDS,
        )
