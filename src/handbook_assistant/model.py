"""Step 4, generate: ask a language model, whoever provides it.

The rest of the application only knows `ChatModel`. To support another kind of provider, add
one class here; nothing else has to change.
"""

from typing import Any, Protocol

import httpx

from handbook_assistant.errors import ModelError
from handbook_assistant.settings import Settings

# The most text Claude may write per answer, about 1,500 words. Its service requires a limit.
MAX_ANSWER_TOKENS = 2048


class ChatModel(Protocol):
    """Anything that can answer a prompt. Tests use a fake one."""

    def reply(self, prompt: str) -> str:
        """Return the model's answer, or raise ModelError."""
        ...


class OpenAIStyleModel:
    """Works with Ollama, OpenAI, Gemini and others that use the "chat completions" format."""

    def __init__(self, settings: Settings, client: httpx.Client) -> None:
        self._url = f"{settings.model_url}/chat/completions"
        self._client = client
        key = settings.model_api_key.get_secret_value()
        self._headers = {"Authorization": f"Bearer {key}"} if key else {}
        self._options: dict[str, Any] = {"model": settings.model_name}
        if settings.model_provider == "ollama":
            # More repeatable answers, and no long reasoning, to keep a laptop fast enough.
            # Other services get no extras, because not every model accepts them.
            self._options |= {"temperature": 0, "reasoning_effort": "none"}

    def reply(self, prompt: str) -> str:
        """Ask the model and return its answer."""
        body = {**self._options, "messages": [{"role": "user", "content": prompt}]}
        data = _post(self._client, self._url, self._headers, body)
        try:
            choice = data["choices"][0]
            return _usable(choice["message"]["content"], choice.get("finish_reason") == "length")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ModelError("The model service sent a reply we could not read.") from None


class AnthropicModel:
    """Works with Claude, using Anthropic's own "messages" format."""

    def __init__(self, settings: Settings, client: httpx.Client) -> None:
        self._url = f"{settings.model_url}/v1/messages"
        self._client = client
        self._name = settings.model_name
        self._headers = {
            "x-api-key": settings.model_api_key.get_secret_value(),
            "anthropic-version": "2023-06-01",
        }

    def reply(self, prompt: str) -> str:
        """Ask the model and return its answer."""
        body = {
            "model": self._name,
            "max_tokens": MAX_ANSWER_TOKENS,
            "messages": [{"role": "user", "content": prompt}],
        }
        data = _post(self._client, self._url, self._headers, body)
        try:
            # The reply is a list of blocks. Only the "text" ones are the answer.
            blocks = [block["text"] for block in data["content"] if block["type"] == "text"]
            return _usable("".join(blocks), data.get("stop_reason") == "max_tokens")
        except (KeyError, TypeError, AttributeError):
            raise ModelError("The model service sent a reply we could not read.") from None


def create_model(settings: Settings, client: httpx.Client) -> ChatModel:
    """Choose the right class for the provider in the settings."""
    if settings.model_provider == "anthropic":
        return AnthropicModel(settings, client)
    return OpenAIStyleModel(settings, client)


def _post(client: httpx.Client, url: str, headers: dict[str, str], body: dict[str, Any]) -> Any:
    """Send a request and turn every failure into a message that helps."""
    try:
        response = client.post(url, headers=headers, json=body)
    except httpx.TimeoutException:
        raise ModelError(
            "The model took too long to answer. Try again, or raise MODEL_TIMEOUT_SECONDS."
        ) from None
    except httpx.HTTPError as error:
        # Name only the kind of error: details could repeat private data.
        raise ModelError(
            f"Could not reach the model at {url} ({type(error).__name__}). Is it running?"
        ) from None

    # We never show the service's own error text, because it can repeat part of the key.
    if response.status_code in (401, 403):
        raise ModelError("The model service refused the key. Check MODEL_API_KEY.")
    if response.status_code == 400:  # some services also answer a wrong key this way
        raise ModelError(
            "The model service refused the request. Check MODEL_NAME and MODEL_API_KEY."
        )
    if response.status_code == 404:
        raise ModelError("The model was not found. Check MODEL_NAME and MODEL_URL.")
    if response.status_code == 429:
        raise ModelError("The model service is busy or your limit is used up. Try again later.")
    if not response.is_success:
        raise ModelError(f"The model service reported an error ({response.status_code}).")

    try:
        return response.json()
    except ValueError:
        raise ModelError("The model service sent a reply we could not read.") from None


def _usable(answer: str, cut_short: bool) -> str:
    """Refuse empty and unfinished answers: half a rule can be worse than none."""
    if cut_short:
        raise ModelError("The answer was cut short. Try a more specific question.")
    if not answer.strip():
        raise ModelError("The model sent an empty answer. Try again.")
    return answer.strip()
