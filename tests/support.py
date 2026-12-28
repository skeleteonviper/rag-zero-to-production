"""Helpers that several test files import."""

import json
from pathlib import Path
from typing import Any

import httpx

TEST_HANDBOOK = Path(__file__).parent / "handbook"
TEST_QUESTIONS = Path(__file__).parent / "evaluation" / "questions.toml"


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
