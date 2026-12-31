"""Rerankers: the small local one, and services on the web."""

import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from handbook_assistant.errors import ModelError
from handbook_assistant.reranker import create_reranker
from handbook_assistant.settings import Settings
from support import FakeService

FakeServiceFactory = Callable[[httpx.Response | Exception], FakeService]


@pytest.fixture
def library() -> Any:
    """The library of the local reranker. Without it, as on an Intel Mac, a test is skipped."""
    return pytest.importorskip("fastembed.rerank.cross_encoder")


@pytest.fixture
def hosted() -> Settings:
    return Settings(
        reranker_provider="hosted",
        reranker_name="good-order",
        reranker_url="https://rerank.example/v2",
        reranker_api_key=SecretStr("secret-key"),
    )


def test_hosted_scores_return_in_our_order(
    hosted: Settings, fake_service: FakeServiceFactory
) -> None:
    results = [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.2}]
    service = fake_service(httpx.Response(200, json={"results": results}))
    reranker = create_reranker(hosted, service.client)
    assert reranker is not None
    assert reranker.score("Dogs?", ["Tea", "Dogs"]) == [0.2, 0.9]
    (request,) = service.requests
    assert str(request.url) == "https://rerank.example/v2/rerank"
    assert request.headers["Authorization"] == "Bearer secret-key"
    assert service.body == {
        "model": "good-order",
        "query": "Dogs?",
        "documents": ["Tea", "Dogs"],
        "top_n": 2,
    }


@pytest.mark.parametrize(
    "reply",
    [
        {},
        {"results": [{"index": 0, "relevance_score": 1}]},  # the second one is missing
        {"results": "no"},
        {"results": [{"index": 0, "relevance_score": 10**400}]},
    ],
)
def test_unreadable_reply_is_explained(
    hosted: Settings, fake_service: FakeServiceFactory, reply: Any
) -> None:
    reranker = create_reranker(hosted, fake_service(httpx.Response(200, json=reply)).client)
    assert reranker is not None
    with pytest.raises(ModelError, match="could not read"):
        reranker.score("Dogs?", ["Tea", "Dogs"])


def test_score_that_is_not_a_number_is_refused(
    hosted: Settings, fake_service: FakeServiceFactory
) -> None:
    reply = '{"results": [{"index": 0, "relevance_score": NaN}]}'
    reranker = create_reranker(hosted, fake_service(httpx.Response(200, text=reply)).client)
    assert reranker is not None
    with pytest.raises(ModelError, match="not a number"):
        reranker.score("Dogs?", ["Tea"])


@pytest.mark.parametrize(
    ("status", "message"),
    [(401, "Check RERANKER_API_KEY"), (404, "RERANKER_NAME and RERANKER_URL.$")],
)
def test_service_errors_name_the_right_settings(
    hosted: Settings, fake_service: FakeServiceFactory, status: int, message: str
) -> None:
    reranker = create_reranker(hosted, fake_service(httpx.Response(status)).client)
    assert reranker is not None
    with pytest.raises(ModelError, match=message):
        reranker.score("Dogs?", ["Tea"])


def test_search_works_without_a_reranker() -> None:
    assert create_reranker(Settings(reranker_provider="none"), httpx.Client()) is None


def test_unknown_local_model_shows_the_known_ones(library: Any) -> None:
    settings = Settings(reranker_name="unknown")
    with pytest.raises(
        ModelError, match="RERANKER_NAME to one of these: Xenova/ms-marco"
    ) as caught:
        create_reranker(settings, httpx.Client())
    # The licence of this one does not allow use in a company, so we do not suggest it.
    assert "jina-reranker-v2" not in str(caught.value)


def test_computer_without_the_library_is_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "fastembed.rerank.cross_encoder", None)
    with pytest.raises(ModelError, match="cannot run on this computer"):
        create_reranker(Settings(), httpx.Client())


# Without internet, the library raises a ValueError too.
@pytest.mark.parametrize("problem", [ValueError("no source"), OSError("no network")])
def test_failed_download_is_explained(
    monkeypatch: pytest.MonkeyPatch, library: Any, problem: Exception
) -> None:
    def fail(*_: Any, **__: Any) -> None:
        raise problem

    monkeypatch.setattr(library.TextCrossEncoder, "__init__", fail)
    with pytest.raises(ModelError, match="needs the internet"):
        create_reranker(Settings(), httpx.Client())


def test_local_model_gets_question_and_texts(
    monkeypatch: pytest.MonkeyPatch, library: Any, tmp_path: Path
) -> None:
    class SmallModel:
        list_supported_models = library.TextCrossEncoder.list_supported_models

        def __init__(self, name: str, cache_dir: str) -> None:
            assert Path(cache_dir) == tmp_path / "models"

        def rerank(self, query: str, documents: Iterable[str]) -> list[float]:
            return [len(query) + len(text) for text in documents]

    monkeypatch.setattr(library, "TextCrossEncoder", SmallModel)
    reranker = create_reranker(Settings(models_folder=Path("models")), httpx.Client())
    assert reranker is not None
    assert reranker.score("ab", ["c", "def"]) == [3, 5]

    def fail(self: SmallModel, query: str, documents: Iterable[str]) -> list[float]:
        raise RuntimeError("no memory left, while reading: ab")

    # The search goes on without the reranker, but only after our own kind of error.
    monkeypatch.setattr(SmallModel, "rerank", fail)
    with pytest.raises(ModelError, match="RuntimeError") as caught:
        reranker.score("ab", ["c"])
    assert "ab" not in str(caught.value)
