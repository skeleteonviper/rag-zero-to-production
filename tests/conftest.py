"""Preparation that several tests share. Pytest loads this file by itself."""

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from handbook_assistant.documents import Chunk, load_chunks
from handbook_assistant.settings import Settings
from support import TEST_HANDBOOK, FakeService


@pytest.fixture(autouse=True)
def clean_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Run every test without the developer's own settings, .env file or API key."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def chunks() -> list[Chunk]:
    """The pieces of the small test handbook."""
    return load_chunks(TEST_HANDBOOK, limit=1200)


@pytest.fixture
def fake_service() -> Callable[[httpx.Response | Exception], FakeService]:
    """Create a fake provider that gives the response the test wants."""
    return FakeService
