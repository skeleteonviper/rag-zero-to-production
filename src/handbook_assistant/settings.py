"""All settings of the application, read from the environment or a .env file.

Settings live outside the code so that the same code runs everywhere: a laptop with a free
local model, or a company server with a hosted one. Environment variables win over .env.
"""

from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from handbook_assistant.errors import SettingsError

# The normal address of each provider.
DEFAULT_URLS = {
    "ollama": "http://localhost:11434/v1",
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
}
DEFAULT_OLLAMA_MODEL = "qwen3.5:4b"
THIS_COMPUTER = ("localhost", "127.0.0.1", "::1")


class Settings(BaseSettings):
    """Every setting, with its type and default. Wrong values are refused at the start."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # "MODEL_NAME=" means "not set"
        extra="ignore",  # .env may also hold settings for other programs
        hide_input_in_errors=True,  # an error message must never show the key
    )

    model_provider: Literal["ollama", "openai", "anthropic"] = "ollama"
    model_name: str = ""
    model_api_key: SecretStr = SecretStr("")  # SecretStr prints as ****, never as the key
    model_url: str = ""
    model_timeout_seconds: float = Field(default=300, gt=0)
    handbook_folder: Path = Path("data/handbook")
    evaluation_folder: Path = Path("data/evaluation")
    search_limit: int = Field(default=3, ge=1, le=20)

    @model_validator(mode="after")
    def complete_and_check_model(self) -> Self:
        """Fill in the provider's defaults, then refuse incomplete or unsafe choices."""
        if self.model_provider == "ollama":
            self.model_name = self.model_name or DEFAULT_OLLAMA_MODEL
        if not self.model_name:
            raise ValueError(f"MODEL_NAME is needed when MODEL_PROVIDER is {self.model_provider}")

        custom_url = bool(self.model_url)
        self.model_url = (self.model_url or DEFAULT_URLS[self.model_provider]).rstrip("/")
        address = urlsplit(self.model_url)
        local = address.hostname in THIS_COMPUTER

        # Over plain http anyone on the network could read the key and the documents.
        if address.scheme != "https" and not (address.scheme == "http" and local):
            raise ValueError("MODEL_URL must start with https:// unless it is on this computer")

        # A service at its normal address always needs a key. A private one may not.
        needs_key = self.model_provider != "ollama" and not custom_url
        if needs_key and not self.model_api_key.get_secret_value():
            raise ValueError(
                f"MODEL_API_KEY is needed when MODEL_PROVIDER is {self.model_provider}"
            )
        return self


def load_settings() -> Settings:
    """Read the settings, and explain in plain words what is wrong with them."""
    try:
        return Settings()
    except ValidationError as error:
        problems = []
        for problem in error.errors():
            name = "_".join(str(part) for part in problem["loc"]).upper()
            message = problem["msg"].removeprefix("Value error, ")
            problems.append(f"  - {name}: {message}" if name else f"  - {message}")
        raise SettingsError(
            "Please check your settings (.env file or environment variables):\n"
            + "\n".join(problems)
        ) from None
