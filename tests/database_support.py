"""What the tests of the real database share. Their fixtures are in conftest.py."""

from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
from alembic.config import Config

from handbook_assistant.access import EVERYONE, MAIN_FOLDER, Reader, Rules
from handbook_assistant.answer_check import check_answer
from handbook_assistant.chunk_store import PostgresChunkStore, StoredDocument
from handbook_assistant.conversation_store import StoredExchange
from handbook_assistant.documents import Chunk
from handbook_assistant.session_store import Person, PostgresSessionStore
from handbook_assistant.settings import Settings

PROJECT = Path(__file__).parents[1]
TEST_DATABASE = "handbook_test"
PIECES = [Chunk("a.md > Dogs", "Dogs"), Chunk("b.md > Coffee", "Coffee"), Chunk("c.md > Tea", "T")]
DOCUMENT = StoredDocument("fingerprint", "test-model")
EMBEDDINGS = [[1.0, 0.0], [0.0, 1.0], [0.6, 0.8]]
GUEST = Reader(frozenset())  # may read what everyone may
OPEN: Rules = {MAIN_FOLDER: (EVERYONE,)}


def alembic_config() -> Config:
    return Config(toml_file=PROJECT / "pyproject.toml")


def store_pieces(connection: psycopg.Connection) -> PostgresChunkStore:
    """Store three pieces as one document."""
    store = PostgresChunkStore(connection)
    store.replace("a.md", DOCUMENT, PIECES, EMBEDDINGS, "english")
    return store


def person(subject: str, **about: Any) -> Person:
    """Somebody who comes from the login service."""
    anna = Person(
        "https://login.example.com",
        subject,
        "Anna",
        "anna@example.com",
        True,
        frozenset({"office"}),
    )
    return replace(anna, **about)


def sign_in(connection: psycopg.Connection, settings: Settings, subject: str) -> UUID:
    """Return the id of a user who has just signed in."""
    sessions = PostgresSessionStore(connection, settings)
    user = sessions.user(sessions.start(person(subject)), is_active=True)
    assert user
    return user.id


def exchange_about(question: str, folder: str = MAIN_FOLDER) -> StoredExchange:
    answer = check_answer(question, "On Fridays [1]", PIECES)
    return StoredExchange(question, question, answer, frozenset({folder}))
