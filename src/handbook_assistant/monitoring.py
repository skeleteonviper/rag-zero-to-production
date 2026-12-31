"""See how long each step takes and how often something fails.

There are three views of the same work, and they belong together:

- Measurements count and add up. They answer "is something wrong?"
- A trace shows the steps of one request, and how long each took. It answers "where?"
- The log says what happened, in words. It answers "why?"

Every request has a number. It is in each line of the log and in the trace, and a person sees it
when something fails.

Other programs keep all of this, and many people may look at it. So nothing about a person belongs
here: no question, no answer, no name, no id of a user and no name of a document. Labels come only
from short, fixed lists. A label with free text would also fill the memory of the server.
"""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal, get_args

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import StatusCode
from prometheus_client import Counter, Gauge, Histogram

from handbook_assistant.answer_check import Outcome

Step = Literal["understand", "search", "embedding", "database", "reranker", "answer"]

# In seconds. The first ones are for a page, the last ones for a slow model.
TIMES = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 30, 60, 120, 300, 600)

REQUESTS = Histogram(
    "handbook_request_seconds",
    "How long requests took, until the last part of the reply",
    ["address", "method", "status"],
    buckets=TIMES,
)
STEPS = Histogram("handbook_step_seconds", "How long each step took", ["step"], buckets=TIMES)
FAILED_STEPS = Counter("handbook_failed_steps", "Steps that ended with an error", ["step"])
PROBLEMS = Counter("handbook_problems", "Requests that did not work, by the reason", ["kind"])
ANSWERS = Counter("handbook_answers", "Answers by how they ended", ["outcome"])
RETRIES = Counter("handbook_model_retries", "Requests to a model that we sent again", ["model"])
PAUSED = Gauge("handbook_model_paused", "1 while we leave a failing model alone", ["model"])
CACHE = Counter("handbook_cache", "Did we remember the result?", ["cache", "result"])
SIGN_INS = Counter("handbook_sign_ins", "Attempts to sign in, by the result", ["result"])

# Begin with a zero for each. Otherwise, Prometheus would not see the first one as a change.
for _step in get_args(Step):
    STEPS.labels(_step)
    FAILED_STEPS.labels(_step)
for _outcome in Outcome:
    ANSWERS.labels(_outcome.value)
for _kind in ("busy", "limit", "mistake", "model", "refused", "storage"):
    PROBLEMS.labels(_kind)
for _model in ("model", "embedding_model", "reranker"):
    RETRIES.labels(_model)
    PAUSED.labels(_model)
for _cache in ("answer", "embedding"):
    CACHE.labels(_cache, "hit")
    CACHE.labels(_cache, "miss")
for _result in ("ok", "blocked", "failed", "unavailable"):
    SIGN_INS.labels(_result)

# Traces go nowhere until somebody asks for them, but each request already gets its number here.
_provider = TracerProvider(resource=Resource.create({"service.name": "handbook-assistant"}))
TRACER = _provider.get_tracer("handbook_assistant")


def send_traces(url: str) -> None:
    """Send every trace to a program that understands OpenTelemetry, such as Jaeger."""
    # It collects them and sends them in the background, so nobody waits for this program. The last
    # ones follow when our own program ends.
    _provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=url)))


@contextmanager
def step(name: Step) -> Iterator[None]:
    """Measure a part of the work, and show it in the trace."""
    started = time.perf_counter()
    # An error can repeat the question. So we only keep what kind of error it is.
    with TRACER.start_as_current_span(
        name, record_exception=False, set_status_on_exception=False
    ) as span:
        try:
            yield
        except Exception as error:
            kind = type(error).__name__
            span.set_status(StatusCode.ERROR, kind)
            FAILED_STEPS.labels(name).inc()
            raise
        finally:
            STEPS.labels(name).observe(time.perf_counter() - started)


def request_number() -> str:
    """Return the number of the request that we are working on, or nothing outside of one."""
    context = trace.get_current_span().get_span_context()
    return trace.format_trace_id(context.trace_id) if context.is_valid else ""


class RequestNumber(logging.Filter):
    """Adds the number of the request to each line of the log."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Change the line, and keep it."""
        record.request = request_number() or "-"
        return True
