"""The settings: good defaults, and clear refusals."""

from pathlib import Path

import pytest

from handbook_assistant.errors import SettingsError
from handbook_assistant.settings import load_settings


def set_environment(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_free_local_model_is_the_default() -> None:
    settings = load_settings()
    assert settings.model_provider == "ollama"
    assert settings.model_name == "qwen3.5:4b"
    assert settings.model_url == "http://127.0.0.1:11434/v1"
    assert settings.embedding_model_name == "embeddinggemma-2:270m"
    assert settings.embedding_model_url == "http://127.0.0.1:11434/v1"
    assert settings.reranker_name == "Xenova/ms-marco-MiniLM-L-6-v2"
    assert settings.search_limit == 3


def test_the_two_models_can_use_different_services(monkeypatch: pytest.MonkeyPatch) -> None:
    set_environment(
        monkeypatch,
        MODEL_PROVIDER="anthropic",
        MODEL_NAME="big",
        MODEL_API_KEY="answer-key",
        EMBEDDING_MODEL_PROVIDER="openai",
        EMBEDDING_MODEL_NAME="small",
        EMBEDDING_MODEL_API_KEY="search-key",
    )
    settings = load_settings()
    assert settings.model_url == "https://api.anthropic.com"
    assert settings.embedding_model_url == "https://api.openai.com/v1"
    assert settings.embedding_model_api_key.get_secret_value() == "search-key"
    assert settings.embedding_question_prefix == ""  # only our default model gets these words


@pytest.mark.parametrize(
    ("provider", "url"),
    [("openai", "https://api.openai.com/v1"), ("anthropic", "https://api.anthropic.com")],
)
def test_hosted_provider_uses_its_normal_address(
    monkeypatch: pytest.MonkeyPatch, provider: str, url: str
) -> None:
    set_environment(monkeypatch, MODEL_PROVIDER=provider, MODEL_NAME="big", MODEL_API_KEY="k")
    assert load_settings().model_url == url


def test_slash_at_the_end_of_an_address_is_removed(monkeypatch: pytest.MonkeyPatch) -> None:
    set_environment(
        monkeypatch,
        RERANKER_PROVIDER="hosted",
        RERANKER_NAME="x",
        RERANKER_URL="https://rerank.example/v2/",
    )
    assert load_settings().reranker_url == "https://rerank.example/v2"


def test_env_file_is_read_but_environment_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    Path(".env").write_text("MODEL_NAME=from-file\nSEARCH_LIMIT=5\nOTHER_PROGRAM=1\n")
    set_environment(monkeypatch, MODEL_NAME="from-environment")
    settings = load_settings()
    assert (settings.model_name, settings.search_limit) == ("from-environment", 5)


def test_example_file_works_as_it_is() -> None:
    example = Path(__file__).parents[1] / ".env.example"
    Path(".env").write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
    assert load_settings().model_name == "qwen3.5:4b"


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"MODEL_PROVIDER": "unknown"}, "MODEL_PROVIDER"),
        ({"MODEL_PROVIDER": "openai", "MODEL_API_KEY": "k"}, "MODEL_NAME is needed"),
        ({"MODEL_PROVIDER": "openai", "MODEL_NAME": "big"}, "MODEL_API_KEY is needed"),
        ({"MODEL_URL": "http://models.example/v1"}, "https://"),
        ({"MODEL_URL": "file:///secret"}, "https://"),
        ({"EMBEDDING_MODEL_PROVIDER": "anthropic"}, "EMBEDDING_MODEL_PROVIDER"),
        ({"EMBEDDING_MODEL_PROVIDER": "openai"}, "EMBEDDING_MODEL_NAME is needed"),
        (
            {"EMBEDDING_MODEL_PROVIDER": "openai", "EMBEDDING_MODEL_NAME": "small"},
            "EMBEDDING_MODEL_API_KEY is needed",
        ),
        ({"EMBEDDING_MODEL_URL": "http://models.example/v1"}, "EMBEDDING_MODEL_URL must start"),
        ({"RERANKER_PROVIDER": "hosted", "RERANKER_NAME": "x"}, "RERANKER_URL is needed"),
        (
            {
                "RERANKER_PROVIDER": "hosted",
                "RERANKER_NAME": "x",
                "RERANKER_URL": "http://rerank.example",
            },
            "RERANKER_URL must start",
        ),
        ({"SEARCH_LIMIT": "0"}, "SEARCH_LIMIT"),
        ({"MODEL_TIMEOUT_SECONDS": "soon"}, "MODEL_TIMEOUT_SECONDS"),
    ],
)
def test_wrong_settings_are_explained(
    monkeypatch: pytest.MonkeyPatch, values: dict[str, str], message: str
) -> None:
    set_environment(monkeypatch, **values)
    with pytest.raises(SettingsError, match=message):
        load_settings()


def test_key_is_never_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    set_environment(monkeypatch, MODEL_API_KEY="secret-key", EMBEDDING_MODEL_API_KEY="secret-key")
    assert "secret-key" not in repr(load_settings())

    set_environment(monkeypatch, MODEL_PROVIDER="openai")  # incomplete, so it is refused
    with pytest.raises(SettingsError) as caught:
        load_settings()
    assert "secret-key" not in str(caught.value)


@pytest.mark.parametrize(
    ("host", "chosen", "expected"),
    [
        ("127.0.0.1", "", "prefer"),
        ("db.example.com", "", "verify-full"),  # the password and handbook cross a network
        ("database", "disable", "disable"),  # for example, two containers side by side
    ],
)
def test_connection_to_another_computer_is_protected(
    monkeypatch: pytest.MonkeyPatch, host: str, chosen: str, expected: str
) -> None:
    monkeypatch.setenv("DATABASE_HOST", host)
    monkeypatch.setenv("DATABASE_SSLMODE", chosen)
    assert load_settings().database_sslmode == expected
