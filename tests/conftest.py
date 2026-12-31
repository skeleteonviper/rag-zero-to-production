"""Preparation that several tests share. Pytest loads this file by itself."""

import logging
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest

from handbook_assistant.documents import Chunk
from handbook_assistant.settings import Settings
from support import TEST_HANDBOOK, FakeService, read_folder


@pytest.fixture(autouse=True)
def clean_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Run every test without the developer's own settings, .env file or API key."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.fixture(autouse=True)
def clean_logging() -> Iterator[None]:
    """Remove what a command of the program has set up. Its output is gone after the test."""
    yield
    root = logging.getLogger()
    for handler in list(root.handlers):
        if type(handler) is logging.StreamHandler:  # and not one of those that pytest needs
            root.removeHandler(handler)
    root.setLevel(logging.WARNING)


@pytest.fixture(autouse=True)
def quick_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not wait before a request is sent again."""
    monkeypatch.setattr("handbook_assistant.model_service.FIRST_WAIT_SECONDS", 0)


@pytest.fixture
def chunks() -> list[Chunk]:
    """The pieces of the small test handbook."""
    return read_folder(TEST_HANDBOOK)


@pytest.fixture
def fake_service() -> Callable[[httpx.Response | Exception], FakeService]:
    """Create a fake provider that gives the response the test wants."""
    return FakeService
