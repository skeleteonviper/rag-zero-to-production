"""Run the web API until somebody stops it."""

import logging

import uvicorn

from handbook_assistant.api.application import create_app
from handbook_assistant.api.service import open_service
from handbook_assistant.errors import DatabaseError
from handbook_assistant.settings import Settings

log = logging.getLogger(__name__)

# This computer only. Other computers must wait for the login (lesson 15).
HOST = "127.0.0.1"

# When we stop the server, people who are waiting for an answer still get it, up to this long.
FINISH_SECONDS = 30


def serve(settings: Settings, port: int) -> None:
    """Open what the requests share, then answer them."""
    # A server needs the time of every event. "force" replaces the format of the command.
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO, force=True
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)  # it reports every request to a model

    with open_service(settings) as service:
        try:
            service.check_ready()
        except DatabaseError as error:
            # Start anyway: the server is ready as soon as the database is.
            log.warning("Not ready yet: %s", error)
        log.info("Open the chat page in your browser: http://%s:%s", HOST, port)
        uvicorn.run(
            create_app(service),
            host=HOST,
            port=port,
            log_config=None,  # use our format above
            server_header=False,
            timeout_graceful_shutdown=FINISH_SECONDS,
        )
