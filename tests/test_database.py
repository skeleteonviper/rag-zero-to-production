"""The real PostgreSQL database: table changes, storing and searching.

These tests need Docker: "docker compose up --detach --wait". They create a separate database
and remove it afterwards, so they never touch the stored handbook.
"""

from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr

from handbook_assistant import cli
from handbook_assistant.chunk_store import PostgresChunkStore, StoredDocument
from handbook_assistant.database import connect
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DatabaseError, DocumentError, ModelError
from handbook_assistant.settings import THIS_COMPUTER, Settings, load_settings
from support import TEST_HANDBOOK, FakeChatModel, FakeEmbeddingModel

pytestmark = pytest.mark.database

PROJECT = Path(__file__).parents[1]
TEST_DATABASE = "handbook_test"
PIECES = [Chunk("a.md > Dogs", "Dogs"), Chunk("b.md > Coffee", "Coffee"), Chunk("c.md > Tea", "T")]
DOCUMENT = StoredDocument("fingerprint", "test-model")
EMBEDDINGS = [[1.0, 0.0], [0.0, 1.0], [0.6, 0.8]]


def alembic_config() -> Config:
    return Config(toml_file=PROJECT / "pyproject.toml")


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
    """A connection to a database that has its tables."""
    command.upgrade(alembic_config(), "head")
    with closing(connect(settings)) as connection:
        yield connection


def store_pieces(connection: psycopg.Connection) -> PostgresChunkStore:
    """Store three pieces as one document."""
    store = PostgresChunkStore(connection)
    store.replace("a.md", DOCUMENT, PIECES, EMBEDDINGS)
    return store


def test_closest_piece_comes_first(connection: psycopg.Connection) -> None:
    # The length of an embedding does not matter, only its direction.
    matches = store_pieces(connection).find_closest([5.0, 0.0], limit=2)
    assert [match.chunk for match in matches] == [PIECES[0], PIECES[2]]
    assert [match.score for match in matches] == pytest.approx([1, 0.6])


def test_what_is_stored_is_saved_for_good(
    settings: Settings, connection: psycopg.Connection
) -> None:
    store_pieces(connection)
    with closing(connect(settings)) as other:
        store = PostgresChunkStore(other)
        assert store.chunks() == PIECES
        assert store.count_chunks() == len(PIECES)
        assert store.documents() == {"a.md": DOCUMENT}
        assert store.embedding_models() == {"test-model"}


def test_forgetting_fingerprints_keeps_the_pieces(connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    store.forget_fingerprints()
    assert store.documents() == {"a.md": StoredDocument("", "test-model")}
    assert store.chunks() == PIECES


def test_text_is_never_run_as_a_command(connection: psycopg.Connection) -> None:
    store = PostgresChunkStore(connection)
    trick = "'); DROP TABLE chunks; -- %s 日本語"
    store.replace(trick, DOCUMENT, [Chunk(trick, trick)], [[1.0, 0.0]])
    assert store.find_closest([1.0, 0.0], limit=1)[0].chunk == Chunk(trick, trick)


def test_a_new_version_replaces_only_its_own_document(connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    other = Chunk("b.md", "Other")
    store.replace("b.md", DOCUMENT, [other], [[1.0, 0.0]])
    new = Chunk("a.md > Cats", "Cats")
    store.replace("a.md", StoredDocument("new", "test-model"), [new], [[1.0, 0.0]])
    assert store.chunks() == [new, other]
    assert store.documents()["a.md"].fingerprint == "new"


def test_a_removed_document_takes_its_pieces_with_it(connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    store.remove("a.md")
    assert store.chunks() == []
    assert connection.execute("SELECT count(*) FROM chunks").fetchone() == (0,)


def test_a_failed_change_keeps_the_old_version(connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    with pytest.raises(DatabaseError, match="reported a problem"):
        # The second embedding is empty, which the database refuses.
        store.replace("a.md", StoredDocument("new", "x"), PIECES[:2], [[1.0, 0.0], []])
    assert store.chunks() == PIECES
    assert store.documents() == {"a.md": DOCUMENT}


def test_people_can_search_while_a_document_is_replaced(
    settings: Settings, connection: psycopg.Connection
) -> None:
    store = store_pieces(connection)
    with closing(connect(settings)) as other:
        # Stop in the middle of a change: everything is deleted, but not yet final.
        other.execute("DELETE FROM documents")
        assert len(store.find_closest([1.0, 0.0], limit=10)) == len(PIECES)


def test_only_one_program_changes_the_handbook(
    settings: Settings, connection: psycopg.Connection
) -> None:
    store = store_pieces(connection)
    with closing(connect(settings)) as connection_of_other:
        other = PostgresChunkStore(connection_of_other)
        with store.only_writer():
            with pytest.raises(DatabaseError, match="Someone else"), other.only_writer():
                pass
            assert other.chunks() == PIECES  # reading is always possible
        with pytest.raises(DocumentError), other.only_writer():
            raise DocumentError("Something went wrong.")
        with store.only_writer():
            pass  # free again, also after an error


def test_a_lost_connection_does_not_hide_the_real_problem(
    settings: Settings, connection: psycopg.Connection
) -> None:
    with (
        closing(connect(settings)) as lost,
        pytest.raises(ModelError, match="asleep"),
        PostgresChunkStore(lost).only_writer(),
    ):
        connection.execute("SELECT pg_terminate_backend(%s)", [lost.info.backend_pid])
        raise ModelError("The model is asleep.")


def test_embedding_of_another_length_is_explained(connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    with pytest.raises(DatabaseError, match="ingest --all"):
        store.find_closest([1.0, 0.0, 0.0], limit=1)


def test_missing_tables_are_explained(settings: Settings) -> None:
    with (
        closing(connect(settings)) as connection,
        pytest.raises(DatabaseError, match="alembic upgrade head"),
    ):
        PostgresChunkStore(connection).chunks()


def test_tables_of_an_older_version_are_explained(connection: psycopg.Connection) -> None:
    command.downgrade(alembic_config(), "0001")
    with pytest.raises(DatabaseError, match="alembic upgrade head"):
        PostgresChunkStore(connection).documents()


def test_table_changes_can_be_undone_and_repeated(connection: psycopg.Connection) -> None:
    store_pieces(connection)  # also when the tables are not empty
    command.downgrade(alembic_config(), "0001")
    command.upgrade(alembic_config(), "head")
    command.downgrade(alembic_config(), "base")
    assert connection.execute("SELECT to_regclass('chunks')").fetchone() == (None,)
    connection.rollback()
    command.upgrade(alembic_config(), "head")
    assert PostgresChunkStore(connection).chunks() == []


def test_wrong_password_is_explained_without_showing_it(settings: Settings) -> None:
    wrong = settings.model_copy(update={"database_password": SecretStr("wrong-secret")})
    with pytest.raises(DatabaseError, match="DATABASE_PASSWORD") as caught:
        connect(wrong)
    assert "wrong-secret" not in str(caught.value)


def test_commands_work_with_the_real_database(
    connection: psycopg.Connection,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("HANDBOOK_FOLDER", str(TEST_HANDBOOK))
    monkeypatch.setattr(cli, "create_embedding_model", lambda *_: FakeEmbeddingModel())
    monkeypatch.setattr(cli, "create_chat_model", lambda *_: FakeChatModel("On Fridays [1]"))
    assert cli.main(["ask", "dogs?"]) == 1  # nothing stored yet
    assert "handbook ingest" in capsys.readouterr().err
    assert cli.main(["ingest"]) == 0
    assert cli.main(["ask", "When may dogs come?"]) == 0
    assert "[1] holidays.md > Pets" in capsys.readouterr().out
