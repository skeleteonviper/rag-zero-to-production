"""Run the web API until somebody stops it."""

import logging

import uvicorn

from handbook_assistant.api.application import create_app
from handbook_assistant.api.measurements import show_measurements
from handbook_assistant.api.service import open_service
from handbook_assistant.errors import DatabaseError
from handbook_assistant.logs import PrivateRequests, log_with_time
from handbook_assistant.monitoring import send_traces
from handbook_assistant.settings import Settings, split_names

log = logging.getLogger(__name__)

# When we stop the server, people who are waiting for an answer still get it, up to this long.
FINISH_SECONDS = 30

# How long an unused connection stays open. This must be longer than in the proxy (keepalive in
# deploy/proxy/Caddyfile). Otherwise we close one in the same moment in which the proxy sends the
# next question on it, and the person sees an error although everything works.
KEEP_OPEN_SECONDS = 75


def serve(settings: Settings, port: int) -> None:
    """Open what the requests share, then answer them."""
    log_with_time()
    logging.getLogger("uvicorn.access").addFilter(PrivateRequests())
    public_url = settings.public_url or f"http://localhost:{port}"
    if not settings.login_editors:
        log.warning("Nobody may change documents on the page, because LOGIN_EDITORS is empty.")
    if not split_names(settings.login_help_desk):
        log.warning("Nobody can send tickets to the IT desk, because LOGIN_HELP_DESK is empty.")
    if not split_names(settings.login_leave_approvers):
        log.warning("Nobody can ask for leave, because LOGIN_LEAVE_APPROVERS is empty.")
    if settings.traces_url:
        send_traces(settings.traces_url)
    with open_service(settings) as service, show_measurements(service, settings):
        try:
            service.check_ready()
        except DatabaseError as error:
            # Start anyway: the server is ready as soon as the database is.
            log.warning("Not ready yet: %s", error)
        log.info("Open the chat page in your browser: %s", public_url)
        uvicorn.run(
            create_app(service, settings, public_url),
            host=settings.server_host,
            port=port,
            # The program in front of us opens all connections. It says for whom.
            forwarded_allow_ips=settings.proxy_addresses,
            log_config=None,  # use our own format
            server_header=False,
            timeout_graceful_shutdown=FINISH_SECONDS,
            timeout_keep_alive=KEEP_OPEN_SECONDS,
        )
