"""Preparation that several tests share. Pytest loads this file by itself."""

import logging
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

import httpx
import psycopg
import pytest
from alembic import command

from database_support import OPEN, TEST_DATABASE, alembic_config
from handbook_assistant.chunk_store import PostgresChunkStore
from handbook_assistant.database import connect
from handbook_assistant.documents import Chunk
from handbook_assistant.settings import THIS_COMPUTER, Settings, load_settings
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


# --- The real database, for the tests with the mark "database" ---


@pytest.fixture(scope="session")
def server() -> Settings:
    """The developer's own database settings, read before other fixtures hide them."""
    settings = load_settings()
    if settings.database_host not in THIS_COMPUTER:
        pytest.fail("These tests create and delete a database, so they only run on this computer.")
    return settings


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch, server: Settings) -> Iterator[Settings]:
    """Settings for a new, empty database, which is removed after the test."""
    for name in ("host", "port", "name", "user"):
        monkeypatch.setenv(f"DATABASE_{name.upper()}", str(getattr(server, f"database_{name}")))
    monkeypatch.setenv("DATABASE_PASSWORD", server.database_password.get_secret_value())
    with closing(connect(server)) as admin:
        admin.autocommit = True  # databases cannot be created inside a transaction
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DATABASE}")
        monkeypatch.setenv("DATABASE_NAME", TEST_DATABASE)
        yield load_settings()
        admin.execute(f"DROP DATABASE {TEST_DATABASE} WITH (FORCE)")


@pytest.fixture
def connection(settings: Settings) -> Iterator[psycopg.Connection]:
    """A connection to a database that has its tables, and lets everyone read the main folder."""
    command.upgrade(alembic_config(), "head")
    with closing(connect(settings)) as connection:
        PostgresChunkStore(connection).set_rules(OPEN)
        yield connection
