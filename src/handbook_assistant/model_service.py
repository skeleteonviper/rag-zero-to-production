"""Send requests to a model service, and turn every failure into a message that helps.

The answer model, the embedding model and the reranker can run at different services with
different keys. So each message names the settings of the model that failed.

Services fail now and then, and most of the time only for a moment. Two things help:

- Try again, but only when the service has refused us quickly. The person hardly notices.
- When a service fails again and again, leave it alone for a while. Otherwise each person waits for
  a reply that never comes, and a service that wants to start again is flooded with requests.
"""

import logging
import random
import threading
import time
from typing import Any, Literal

import httpx

from handbook_assistant.errors import ModelError, ModelUnavailableError
from handbook_assistant.monitoring import PAUSED, RETRIES
from handbook_assistant.settings import Settings

log = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 10

# How often we send one request at most, and how long we wait in between.
ATTEMPTS = 3
FIRST_WAIT_SECONDS = 1
# A service can say how long to wait. For more than this, no person should sit and wait.
LONGEST_WAIT_SECONDS = 10

# So many requests in a row must fail before we leave a service alone, and for how long we do.
FAILURES_BEFORE_PAUSE = 3
PAUSE_SECONDS = 30

# The service is busy, or something in front of it cannot reach it. 529 is Anthropic's "overloaded".
FOR_A_MOMENT = {408, 429, 500, 502, 503, 504, 529}

# How the names of the settings start: MODEL_NAME, EMBEDDING_MODEL_NAME or RERANKER_NAME.
SettingsPrefix = Literal["MODEL", "EMBEDDING_MODEL", "RERANKER"]


def open_client(settings: Settings) -> httpx.Client:
    """Create the connection to the model services. All models share it. The caller closes it."""
    # Writing an answer may take minutes, but a service that is running accepts us at once.
    timeout = httpx.Timeout(settings.model_timeout_seconds, connect=CONNECT_TIMEOUT_SECONDS)
    return httpx.Client(timeout=timeout)


class Pause:
    """Remembers if a service works, and says when to leave it alone.

    Many requests use it at the same time, so each change needs the lock. This idea is often called
    a "circuit breaker", like the fuse in a house.
    """

    def __init__(self, name: str) -> None:
        self._name = name
        self._lock = threading.Lock()
        self._failures = 0  # in a row
        self._until = 0.0  # on the clock of time.monotonic, which nobody can set back
        self._measurement = PAUSED.labels(name.lower())

    def check(self) -> None:
        """Raise an error at once if we should leave the service alone now."""
        with self._lock:
            if self._failures < FAILURES_BEFORE_PAUSE:
                return
            now = time.monotonic()
            if now >= self._until:
                # Let this one request find out if the service is back. The others keep waiting.
                self._until = now + PAUSE_SECONDS
                return
        raise ModelUnavailableError(
            f"The service of {self._name}_NAME has failed {FAILURES_BEFORE_PAUSE} times in a row. "
            f"So we ask it only every {PAUSE_SECONDS} seconds until it works again."
        )

    def note(self, worked: bool) -> None:
        """Remember how a request ended."""
        with self._lock:
            was_paused = self._failures >= FAILURES_BEFORE_PAUSE
            self._failures = 0 if worked else self._failures + 1
            is_paused = self._failures >= FAILURES_BEFORE_PAUSE
            if is_paused:
                self._until = time.monotonic() + PAUSE_SECONDS
            self._measurement.set(is_paused)
        if is_paused and not was_paused:
            log.error("The service of %s_NAME keeps failing. We leave it alone.", self._name)
        elif was_paused and not is_paused:
            log.warning("The service of %s_NAME works again", self._name)


class ModelService:
    """The connection of one model to its service."""

    def __init__(self, client: httpx.Client, settings: SettingsPrefix) -> None:
        self._client = client
        self._settings: SettingsPrefix = settings
        self._pause = Pause(settings)

    def post(self, url: str, headers: dict[str, str], body: dict[str, Any]) -> Any:
        """Send the request and return the reply, or raise ModelError.

        Asking a model changes nothing, so it is safe to send the same request twice.
        """
        self._pause.check()
        try:
            response = self._send(url, headers, body)
        except ModelUnavailableError:
            self._pause.note(worked=False)
            raise
        # Also when it refuses our key: the service itself is there, and it answers quickly.
        self._pause.note(worked=True)
        self._explain(response, body)
        try:
            return response.json()
        except ValueError:
            raise ModelError("The model service sent a reply we could not read.") from None

    def _send(self, url: str, headers: dict[str, str], body: dict[str, Any]) -> httpx.Response:
        """Send the request, and send it again if the service fails only for a moment."""
        for attempt in range(1, ATTEMPTS + 1):
            wait = FIRST_WAIT_SECONDS * 2 ** (attempt - 1)
            try:
                response = self._client.post(url, headers=headers, json=body)
            except httpx.TimeoutException as error:
                # We have already waited long. A second time would only make it worse.
                raise self._took_too_long(url, error) from None
            except httpx.HTTPError as error:
                # Name only the kind of error: details could repeat private data.
                problem = (
                    f"Could not reach the model at {url} ({type(error).__name__}). "
                    f"Is it running? If not, check {self._settings}_URL."
                )
            else:
                if response.status_code not in FOR_A_MOMENT:
                    return response
                problem = _busy_or_broken(response.status_code)
                wait = max(wait, _asked_to_wait(response))
            if attempt == ATTEMPTS or wait > LONGEST_WAIT_SECONDS:
                raise ModelUnavailableError(problem)
            RETRIES.labels(self._settings.lower()).inc()
            # A bit of chance, so that all who have failed together do not come back together.
            time.sleep(wait * random.uniform(0.75, 1.25))  # noqa: S311 - this is no secret
        raise AssertionError  # the loop always returns or raises

    def _took_too_long(self, url: str, error: httpx.TimeoutException) -> ModelUnavailableError:
        if isinstance(error, httpx.ConnectTimeout):
            return ModelUnavailableError(
                f"Could not reach the model at {url} (ConnectTimeout). "
                f"Is it running? If not, check {self._settings}_URL."
            )
        return ModelUnavailableError(
            "The model took too long to answer. Try again, or raise MODEL_TIMEOUT_SECONDS."
        )

    def _explain(self, response: httpx.Response, body: dict[str, Any]) -> None:
        """Raise an error that says what to do, if this is no success."""
        settings = self._settings
        # We never show the service's own error text, because it can repeat part of the key.
        if response.status_code in (401, 403):
            raise ModelError(f"The model service refused the key. Check {settings}_API_KEY.")
        # Some services answer a wrong key this way. We also saw Ollama do it once, when it was
        # busy.
        if response.status_code == 400:
            raise ModelError(
                f"The model service refused the request. Check {settings}_NAME and "
                f"{settings}_API_KEY. If they are right, try again."
            )
        if response.status_code == 404:
            name = body["model"]
            problem = f'The model "{name}" was not found. Check {settings}_NAME and {settings}_URL.'
            if settings != "RERANKER":  # Ollama has no rerankers
                problem += f" With Ollama, download it first: ollama pull {name}"
            raise ModelError(problem)
        if response.status_code == 501:  # for example, a chat model that cannot make embeddings
            raise ModelError(f"This model cannot do this kind of work. Check {settings}_NAME.")
        if not response.is_success:
            raise ModelError(f"The model service reported an error ({response.status_code}).")


def key_header(key: str) -> dict[str, str]:
    """Send the key the way most services expect it. Local models need none."""
    return {"Authorization": f"Bearer {key}"} if key else {}


def _busy_or_broken(status: int) -> str:
    if status == 429:
        return "The model service is busy or your limit is used up. Try again later."
    return f"The model service reported an error ({status})."


def _asked_to_wait(response: httpx.Response) -> float:
    """Return the seconds that the service asks for. Some send a date instead: then we choose."""
    try:
        return max(0.0, float(response.headers.get("retry-after", 0)))
    except ValueError:
        return 0.0
