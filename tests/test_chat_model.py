"""Step 4: talking to model providers, using a fake service instead of the internet."""

from collections.abc import Callable
from typing import Any

import httpx
import pytest

from handbook_assistant.chat_model import Tool, create_chat_model
from handbook_assistant.errors import ModelError
from handbook_assistant.settings import Settings
from support import FakeService

MakeService = Callable[[httpx.Response | Exception], FakeService]


def make_settings(provider: str) -> Settings:
    """Settings as they would arrive from the environment: plain text, checked by Settings."""
    return Settings.model_validate(
        {"model_provider": provider, "model_name": "big", "model_api_key": "secret-key"}
    )


def openai_reply(content: str | None, finish_reason: str = "stop") -> httpx.Response:
    choice = {"message": {"content": content}, "finish_reason": finish_reason}
    return httpx.Response(200, json={"choices": [choice]})


def anthropic_reply(*blocks: dict[str, str], stop_reason: str = "end_turn") -> httpx.Response:
    return httpx.Response(200, json={"content": blocks, "stop_reason": stop_reason})


def test_openai_request_and_answer(fake_service: MakeService) -> None:
    service = fake_service(openai_reply(" Fridays [1] "))
    model = create_chat_model(make_settings("openai"), service.client)

    assert model.reply("When?") == "Fridays [1]"
    assert str(service.requests[0].url) == "https://api.openai.com/v1/chat/completions"
    assert service.requests[0].headers["Authorization"] == "Bearer secret-key"
    assert service.body == {"model": "big", "messages": [{"role": "user", "content": "When?"}]}


def test_ollama_needs_no_key(fake_service: MakeService) -> None:
    service = fake_service(openai_reply("ok"))
    create_chat_model(Settings(), service.client).reply("When?")

    assert "Authorization" not in service.requests[0].headers
    assert service.body["model"] == "qwen3.5:4b"
    assert service.body["temperature"] == 0
    assert service.body["max_tokens"] == 2048  # or one question could keep it busy for hours


@pytest.mark.parametrize(("setting", "sent"), [("", "none"), ("low", "low")])
def test_how_long_the_model_thinks(fake_service: MakeService, setting: str, sent: str) -> None:
    service = fake_service(openai_reply("ok"))
    settings = Settings.model_validate({"model_reasoning_effort": setting})
    create_chat_model(settings, service.client).reply("When?")
    assert service.body["reasoning_effort"] == sent


def test_anthropic_request_and_answer(fake_service: MakeService) -> None:
    thinking, text = {"type": "thinking", "thinking": "hm"}, {"type": "text", "text": "Fridays"}
    service = fake_service(anthropic_reply(thinking, text))
    model = create_chat_model(make_settings("anthropic"), service.client)

    assert model.reply("When?") == "Fridays"
    assert str(service.requests[0].url) == "https://api.anthropic.com/v1/messages"
    assert service.requests[0].headers["x-api-key"] == "secret-key"
    assert service.requests[0].headers["anthropic-version"] == "2023-06-01"
    assert service.body["max_tokens"] > 0


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(401, text="wrong key: secret-key"), "MODEL_API_KEY"),
        (httpx.Response(400), "refused the request"),
        (httpx.Response(404), "ollama pull big"),
        (httpx.Response(429), "busy"),
        (httpx.Response(302), "302"),
        (httpx.Response(500, text="secret-key"), "500"),
        (httpx.Response(200, text="not json"), "could not read"),
        (httpx.ReadTimeout("slow"), "too long"),
        (httpx.ConnectError("secret-key"), "Could not reach"),
        (httpx.ConnectTimeout("secret-key"), "Could not reach"),
    ],
)
@pytest.mark.parametrize("provider", ["openai", "anthropic"])
def test_failures_are_explained_without_the_key(
    fake_service: MakeService, provider: str, response: httpx.Response | Exception, message: str
) -> None:
    model = create_chat_model(make_settings(provider), fake_service(response).client)
    with pytest.raises(ModelError, match=message) as caught:
        model.reply("When?")
    assert "secret-key" not in str(caught.value)


@pytest.mark.parametrize(
    ("provider", "response", "message"),
    [
        ("openai", openai_reply("Dogs may", "length"), "cut short"),
        ("openai", openai_reply("  "), "empty"),
        ("openai", openai_reply(None), "could not read"),
        ("openai", httpx.Response(200, json=[]), "could not read"),
        ("anthropic", anthropic_reply(stop_reason="max_tokens"), "cut short"),
        ("anthropic", anthropic_reply(), "empty"),
        ("anthropic", httpx.Response(200, json={}), "could not read"),
    ],
)
def test_unusable_answers_are_refused(
    fake_service: MakeService, provider: str, response: httpx.Response, message: str
) -> None:
    model = create_chat_model(make_settings(provider), fake_service(response).client)
    with pytest.raises(ModelError, match=message):
        model.reply("When?")


# --- Tools ---

TOOL = Tool("order_tea", "Order tea.", {"kind": "Which tea", "place": "Which room"})
SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "description": "Which tea"},
        "place": {"type": "string", "description": "Which room"},
    },
    "required": ["kind", "place"],
}


def openai_choice(name: str, arguments: str, finish_reason: str = "tool_calls") -> httpx.Response:
    call = {"id": "1", "type": "function", "function": {"name": name, "arguments": arguments}}
    message = {"content": None, "tool_calls": [call]}
    choice = {"message": message, "finish_reason": finish_reason}
    return httpx.Response(200, json={"choices": [choice]})


def anthropic_choice(name: str, fields: object, stop_reason: str = "tool_use") -> httpx.Response:
    blocks = [
        {"type": "text", "text": "I order it."},
        {"type": "tool_use", "id": "1", "name": name, "input": fields},
    ]
    return httpx.Response(200, json={"content": blocks, "stop_reason": stop_reason})


def test_openai_chooses_a_tool(fake_service: MakeService) -> None:
    service = fake_service(openai_choice("order_tea", '{"kind": "green", "place": "14"}'))
    model = create_chat_model(make_settings("openai"), service.client)
    assert model.use_tool("Tea?", TOOL) == {"kind": "green", "place": "14"}
    function = {"name": "order_tea", "description": "Order tea.", "parameters": SCHEMA}
    assert service.body["tools"] == [{"type": "function", "function": function}]
    assert service.body["messages"] == [{"role": "user", "content": "Tea?"}]


def test_anthropic_chooses_a_tool(fake_service: MakeService) -> None:
    service = fake_service(anthropic_choice("order_tea", {"kind": "green", "place": "14"}))
    model = create_chat_model(make_settings("anthropic"), service.client)
    assert model.use_tool("Tea?", TOOL) == {"kind": "green", "place": "14"}
    assert service.body["tools"] == [
        {"name": "order_tea", "description": "Order tea.", "input_schema": SCHEMA}
    ]


@pytest.mark.parametrize(
    ("provider", "response", "fields"),
    [
        ("openai", openai_reply("NO"), None),
        ("openai", openai_choice("order_coffee", "{}"), None),  # there is no such tool
        ("openai", openai_choice("order_tea", '{"kind": 7, "sugar": "2"}'), {}),
        ("anthropic", anthropic_reply({"type": "text", "text": "NO"}), None),
        ("anthropic", anthropic_choice("order_coffee", {}), None),
        ("anthropic", anthropic_choice("order_tea", {"kind": "green"}), {"kind": "green"}),
    ],
)
def test_only_our_tool_and_its_texts_count(
    fake_service: MakeService, provider: str, response: httpx.Response, fields: Any
) -> None:
    model = create_chat_model(make_settings(provider), fake_service(response).client)
    assert model.use_tool("Tea?", TOOL) == fields


@pytest.mark.parametrize(
    ("provider", "response", "message"),
    [
        ("openai", openai_choice("order_tea", '{"kind": "gr', "length"), "could not read"),
        ("openai", openai_choice("order_tea", '{"kind": "green"}', "length"), "cut short"),
        ("openai", openai_choice("order_tea", "[]"), "could not read"),
        ("openai", httpx.Response(200, json={}), "could not read"),
        ("openai", httpx.Response(400), "refused the request"),
        ("anthropic", anthropic_choice("order_tea", {}, "max_tokens"), "cut short"),
        ("anthropic", anthropic_choice("order_tea", "green"), "could not read"),
        ("anthropic", httpx.Response(200, json={}), "could not read"),
    ],
)
def test_unusable_choices_are_refused(
    fake_service: MakeService, provider: str, response: httpx.Response, message: str
) -> None:
    model = create_chat_model(make_settings(provider), fake_service(response).client)
    with pytest.raises(ModelError, match=message):
        model.use_tool("Tea?", TOOL)
