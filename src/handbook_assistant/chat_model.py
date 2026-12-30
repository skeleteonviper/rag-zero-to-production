"""Step 4, generate: ask a language model, whoever provides it.

The rest of the application only knows `ChatModel`. To support another kind of provider, add
one class here; nothing else has to change.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from handbook_assistant.errors import ModelError
from handbook_assistant.model_service import key_header, post_json
from handbook_assistant.settings import Settings

# The most text that a model may write per answer, about 1,500 words. Claude's service requires a
# limit. Ollama has none by itself, so somebody could make a model write for hours.
MAX_ANSWER_TOKENS = 2048


@dataclass(frozen=True)
class Tool:
    """Something that a model may choose instead of an answer. It only fills in the fields.

    The model cannot do anything itself: our own code decides what happens with the fields.
    """

    name: str
    description: str
    fields: Mapping[str, str]  # the name of each text, and what belongs into it

    @property
    def schema(self) -> dict[str, Any]:
        """Describe the fields in the way that all services use, called JSON Schema."""
        texts = {
            name: {"type": "string", "description": what} for name, what in self.fields.items()
        }
        return {"type": "object", "properties": texts, "required": list(self.fields)}


class ChatModel(Protocol):
    """Anything that can answer a prompt. Tests use a fake one."""

    def reply(self, prompt: str) -> str:
        """Return the model's answer, or raise ModelError."""
        ...

    def use_tool(self, prompt: str, tool: Tool) -> dict[str, str] | None:
        """Let the model choose the tool. Return its fields, or None when it did not want to."""
        ...


class OpenAIStyleModel:
    """Works with Ollama, OpenAI, Gemini and others that use the "chat completions" format."""

    def __init__(self, settings: Settings, client: httpx.Client) -> None:
        self._url = f"{settings.model_url}/chat/completions"
        self._client = client
        self._headers = key_header(settings.model_api_key.get_secret_value())
        self._options: dict[str, Any] = {"model": settings.model_name}
        if settings.model_provider == "ollama":
            # More repeatable answers, and no long reasoning, to keep a laptop fast enough.
            # Other services get no extras, because not every model accepts them.
            self._options |= {
                "temperature": 0,
                "reasoning_effort": "none",
                "max_tokens": MAX_ANSWER_TOKENS,
            }
        if settings.model_reasoning_effort:
            self._options["reasoning_effort"] = settings.model_reasoning_effort

    def reply(self, prompt: str) -> str:
        """Ask the model and return its answer."""
        body = {**self._options, "messages": [{"role": "user", "content": prompt}]}
        data = post_json(self._client, self._url, self._headers, body, "MODEL")
        try:
            choice = data["choices"][0]
            return _usable(choice["message"]["content"], choice.get("finish_reason") == "length")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ModelError("The model service sent a reply we could not read.") from None

    def use_tool(self, prompt: str, tool: Tool) -> dict[str, str] | None:
        """Offer the tool to the model, and return its fields if it chose it."""
        function = {"name": tool.name, "description": tool.description, "parameters": tool.schema}
        body = {
            **self._options,
            "messages": [{"role": "user", "content": prompt}],
            "tools": [{"type": "function", "function": function}],
        }
        data = post_json(self._client, self._url, self._headers, body, "MODEL")
        try:
            choice = data["choices"][0]
            calls = [call["function"] for call in choice["message"].get("tool_calls") or []]
            chosen = [json.loads(call["arguments"]) for call in calls if call["name"] == tool.name]
            return _fields(chosen, tool, choice.get("finish_reason") == "length")
        except (KeyError, IndexError, TypeError, AttributeError, ValueError):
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
        data = post_json(self._client, self._url, self._headers, body, "MODEL")
        try:
            # The reply is a list of blocks. Only the "text" ones are the answer.
            blocks = [block["text"] for block in data["content"] if block["type"] == "text"]
            return _usable("".join(blocks), data.get("stop_reason") == "max_tokens")
        except (KeyError, TypeError, AttributeError):
            raise ModelError("The model service sent a reply we could not read.") from None

    def use_tool(self, prompt: str, tool: Tool) -> dict[str, str] | None:
        """Offer the tool to the model, and return its fields if it chose it."""
        body = {
            "model": self._name,
            "max_tokens": MAX_ANSWER_TOKENS,
            "messages": [{"role": "user", "content": prompt}],
            "tools": [
                {"name": tool.name, "description": tool.description, "input_schema": tool.schema}
            ],
        }
        data = post_json(self._client, self._url, self._headers, body, "MODEL")
        try:
            chosen = [
                block["input"]
                for block in data["content"]
                if block["type"] == "tool_use" and block["name"] == tool.name
            ]
            return _fields(chosen, tool, data.get("stop_reason") == "max_tokens")
        except (KeyError, TypeError, AttributeError):
            raise ModelError("The model service sent a reply we could not read.") from None


def create_chat_model(settings: Settings, client: httpx.Client) -> ChatModel:
    """Choose the right class for the provider in the settings."""
    if settings.model_provider == "anthropic":
        return AnthropicModel(settings, client)
    return OpenAIStyleModel(settings, client)


def _usable(answer: str, cut_short: bool) -> str:
    """Refuse empty and unfinished answers: half a rule can be worse than none."""
    if cut_short:
        raise ModelError("The answer was cut short. Try a more specific question.")
    if not answer.strip():
        raise ModelError("The model sent an empty answer. Try again.")
    return answer.strip()


def _fields(chosen: list[Any], tool: Tool, cut_short: bool) -> dict[str, str] | None:
    """Return the fields of the first call that are really texts. A model can leave some out."""
    if cut_short:
        raise ModelError("The reply was cut short.")
    if not chosen:
        return None
    return {name: value for name in tool.fields if isinstance(value := chosen[0].get(name), str)}
