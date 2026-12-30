"""Send one request to a model service, and turn every failure into a message that helps.

The answer model, the embedding model and the reranker can run at different services with
different keys. So each message names the settings of the model that failed.
"""

from typing import Any, Literal

import httpx

from handbook_assistant.errors import ModelError, ModelUnavailableError
from handbook_assistant.settings import Settings

CONNECT_TIMEOUT_SECONDS = 10

# How the names of the settings start: MODEL_NAME, EMBEDDING_MODEL_NAME or RERANKER_NAME.
SettingsPrefix = Literal["MODEL", "EMBEDDING_MODEL", "RERANKER"]


def open_client(settings: Settings) -> httpx.Client:
    """Create the connection to the model services. All models share it. The caller closes it."""
    # Writing an answer may take minutes, but a service that is running accepts us at once.
    timeout = httpx.Timeout(settings.model_timeout_seconds, connect=CONNECT_TIMEOUT_SECONDS)
    return httpx.Client(timeout=timeout)


def post_json(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    settings: SettingsPrefix,
) -> Any:
    """Send the request and return the reply, or raise ModelError."""
    try:
        response = client.post(url, headers=headers, json=body)
    except (httpx.ReadTimeout, httpx.WriteTimeout):
        raise ModelUnavailableError(
            "The model took too long to answer. Try again, or raise MODEL_TIMEOUT_SECONDS."
        ) from None
    except httpx.HTTPError as error:  # also when connecting takes too long
        # Name only the kind of error: details could repeat private data.
        raise ModelUnavailableError(
            f"Could not reach the model at {url} ({type(error).__name__}). "
            f"Is it running? If not, check {settings}_URL."
        ) from None

    # We never show the service's own error text, because it can repeat part of the key.
    if response.status_code in (401, 403):
        raise ModelError(f"The model service refused the key. Check {settings}_API_KEY.")
    # Some services answer a wrong key this way. We also saw Ollama do it once, when it was busy.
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
    if response.status_code == 429:
        raise ModelError("The model service is busy or your limit is used up. Try again later.")
    if response.status_code == 501:  # for example, a chat model that cannot make embeddings
        raise ModelError(f"This model cannot do this kind of work. Check {settings}_NAME.")
    if not response.is_success:
        raise ModelError(f"The model service reported an error ({response.status_code}).")

    try:
        return response.json()
    except ValueError:
        raise ModelError("The model service sent a reply we could not read.") from None


def key_header(key: str) -> dict[str, str]:
    """Send the key the way most services expect it. Local models need none."""
    return {"Authorization": f"Bearer {key}"} if key else {}
