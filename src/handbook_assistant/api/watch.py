"""The outermost layer around every address: give each request a number, and measure it."""

import logging
import time

from opentelemetry.trace import StatusCode
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from handbook_assistant.api.problems import describe, reply
from handbook_assistant.monitoring import REQUESTS, TRACER, request_number

log = logging.getLogger(__name__)

# The reply names the number of the request here.
NUMBER = "Handbook-Request"

# Somebody can send any word as the method, and each new label takes memory for ever.
METHODS = ("GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS", "PATCH")
OTHER = "other"
BROKEN = "broken"  # instead of a status, when our code failed in the middle of a reply


class Watch:
    """Sees each request first, and each reply last."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass the request on, and write down how it ended."""
        if scope["type"] != "http":  # the start and the end of the server, not a request
            await self._app(scope, receive, send)
            return
        started = time.perf_counter()
        status = 0

        async def send_with_number(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[NUMBER] = request_number()
            await send(message)

        method = scope["method"] if scope["method"] in METHODS else OTHER
        # We do not continue a trace that somebody else has started. Otherwise a stranger could
        # choose the number, and mix their request into the trace of another person.
        # An error can repeat the question, so its text must not get into the trace.
        with TRACER.start_as_current_span(
            method, record_exception=False, set_status_on_exception=False
        ) as span:
            try:
                await self._app(scope, receive, send_with_number)
            except Exception as error:
                # A mistake in our code. If the reply has already started, we can only break it off.
                span.set_status(StatusCode.ERROR, type(error).__name__)
                problem = describe(error)
                if status:
                    status = 0
                    raise
                await reply(problem)(scope, receive, send_with_number)
            finally:
                # The pattern, such as /api/v1/tickets/{ticket_id}, and never the real address: it
                # can hold an id or the name of a document.
                address = getattr(scope.get("route"), "path", OTHER)
                span.update_name(f"{method} {address}")
                span.set_attribute("http.response.status_code", status)
                seconds = time.perf_counter() - started
                REQUESTS.labels(address, method, status or BROKEN).observe(seconds)
