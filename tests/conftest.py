"""Parts that several tests share. Pytest loads this file by itself."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from handbook_assistant.documents import Chunk, load_chunks
from handbook_assistant.settings import Settings

TEST_HANDBOOK = Path(__file__).parent / "handbook"


@pytest.fixture(autouse=True)
def clean_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Run every test without the developer's own settings, .env file or API key."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def chunks() -> list[Chunk]:
    """The pieces of the small test handbook."""
    return load_chunks(TEST_HANDBOOK)


class FakeService:
    """Stands in for a model provider: remembers requests and sends a fixed response."""

    def __init__(self, response: httpx.Response | Exception) -> None:
        self.requests: list[httpx.Request] = []
        self._response = response
        self.client = httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self._response, Exception):
            raise self._response
        return self._response

    @property
    def body(self) -> Any:
        """The content of the only request."""
        (request,) = self.requests
        return json.loads(request.content)


@pytest.fixture
def fake_service() -> Callable[[httpx.Response | Exception], FakeService]:
    """Create a fake provider that gives the response the test wants."""
    return FakeService
