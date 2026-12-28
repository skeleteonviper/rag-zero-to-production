"""The embedding model, using a fake service instead of the internet."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from handbook_assistant.embedding_model import BATCH_SIZE, create_embedding_model
from handbook_assistant.errors import ModelError
from handbook_assistant.settings import Settings
from support import FakeService

MakeService = Callable[[httpx.Response | Exception], FakeService]


def make_settings(**changes: str) -> Settings:
    """Settings for a hosted model, as they would arrive from the environment."""
    values = {
        "embedding_model_provider": "openai",
        "embedding_model_name": "small",
        "embedding_model_api_key": "secret-key",
    }
    return Settings.model_validate(values | changes)


def reply(*embeddings: list[Any]) -> httpx.Response:
    items = [{"index": index, "embedding": e} for index, e in enumerate(embeddings)]
    return httpx.Response(200, json={"data": items})


def test_request_and_reply(fake_service: MakeService) -> None:
    service = fake_service(reply([1, 0], [0, 1]))
    model = create_embedding_model(make_settings(), service.client)

    assert model.embed_documents(["dogs", "coffee"]) == [[1, 0], [0, 1]]
    assert str(service.requests[0].url) == "https://api.openai.com/v1/embeddings"
    assert service.requests[0].headers["Authorization"] == "Bearer secret-key"
    assert service.body == {"model": "small", "input": ["dogs", "coffee"]}


def test_ollama_needs_no_key_and_gets_the_words_its_model_expects(
    fake_service: MakeService,
) -> None:
    service = fake_service(reply([1, 0]))
    model = create_embedding_model(Settings(), service.client)
    model.embed_question("When?")
    model.embed_documents(["Fridays"])

    question, document = (json.loads(request.content) for request in service.requests)
    assert "Authorization" not in service.requests[0].headers
    assert question["model"] == "embeddinggemma-2:270m"
    assert question["input"] == ["task: search result | query: When?"]
    assert document["input"] == ["title: none | text: Fridays"]


def test_own_prefixes_are_used(fake_service: MakeService) -> None:
    service = fake_service(reply([1, 0]))
    settings = make_settings(embedding_question_prefix="query: ")
    create_embedding_model(settings, service.client).embed_question("When?")
    assert service.body["input"] == ["query: When?"]


def test_order_follows_the_index_and_not_the_reply(fake_service: MakeService) -> None:
    items = [{"index": 1, "embedding": [0, 1]}, {"index": 0, "embedding": [1, 0]}]
    service = fake_service(httpx.Response(200, json={"data": items}))
    model = create_embedding_model(make_settings(), service.client)
    assert model.embed_documents(["first", "second"]) == [[1, 0], [0, 1]]


def test_embeddings_of_different_lengths_are_refused(fake_service: MakeService) -> None:
    items = [{"index": 0, "embedding": [1, 2]}, {"index": 1, "embedding": [1, 2, 3]}]
    service = fake_service(httpx.Response(200, json={"data": items}))
    with pytest.raises(ModelError, match="different lengths"):
        create_embedding_model(Settings(), service.client).embed_documents(["a", "b"])


def test_long_lists_are_sent_in_parts_and_keep_their_order() -> None:
    sizes = []

    def answer(request: httpx.Request) -> httpx.Response:
        """Turn each text, which is a number, into an embedding with that number."""
        texts = json.loads(request.content)["input"]
        sizes.append(len(texts))
        return reply(*([float(text), 1] for text in texts))

    client = httpx.Client(transport=httpx.MockTransport(answer))
    model = create_embedding_model(make_settings(), client)
    texts = [str(number) for number in range(BATCH_SIZE + 1)]

    assert [embedding[0] for embedding in model.embed_documents(texts)] == list(map(float, texts))
    assert sizes == [BATCH_SIZE, 1]


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(401, text="wrong key: secret-key"), "EMBEDDING_MODEL_API_KEY"),
        (httpx.Response(400), "EMBEDDING_MODEL_NAME"),
        (httpx.Response(404), "ollama pull small"),
        (httpx.Response(501), "cannot do this kind of work"),
        (httpx.ConnectError("secret-key"), "EMBEDDING_MODEL_URL"),
        (httpx.Response(200, json=[]), "could not read"),
        (httpx.Response(200, json={"data": [{"index": 0}]}), "could not read"),
        (reply(["one"]), "could not read"),
        (reply(), "incomplete"),
        (reply([1, 0], [0, 1]), "incomplete"),  # two embeddings for one text
        (reply([]), "incomplete"),
        (reply([0, 0]), "incomplete"),
        (reply(["NaN", 1]), "incomplete"),
    ],
)
def test_failures_are_explained_without_the_key(
    fake_service: MakeService, response: httpx.Response | Exception, message: str
) -> None:
    model = create_embedding_model(make_settings(), fake_service(response).client)
    with pytest.raises(ModelError, match=message) as caught:
        model.embed_question("When?")
    assert "secret-key" not in str(caught.value)
