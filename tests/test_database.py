"""The real PostgreSQL database: table changes, storing and searching.

These tests need Docker: "docker compose up --detach --wait". They create a separate database
and remove it afterwards, so they never touch the stored handbook.
"""

import time
from collections.abc import Iterator
from contextlib import ExitStack, closing
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr

from api_support import visit, wait_until
from handbook_assistant import cli
from handbook_assistant.answer_check import check_answer
from handbook_assistant.api.service import open_service
from handbook_assistant.chunk_store import (
    PostgresChunkStore,
    StoredDocument,
    borrow_chunk_store,
)
from handbook_assistant.conversation_store import PostgresConversationStore, StoredExchange
from handbook_assistant.database import connect, open_pool
from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding, Progress
from handbook_assistant.errors import (
    BlockedUserError,
    DatabaseError,
    DocumentError,
    ModelError,
    UnknownConversationError,
)
from handbook_assistant.job_store import Job, PostgresJobStore
from handbook_assistant.session_store import Person, PostgresSessionStore
from handbook_assistant.settings import THIS_COMPUTER, Settings, load_settings
from handbook_assistant.worker import work, work_once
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
    store.replace("a.md", DOCUMENT, PIECES, EMBEDDINGS, "english")
    return store


def test_closest_piece_comes_first(connection: psycopg.Connection) -> None:
    # The length of an embedding does not matter, only its direction.
    assert store_pieces(connection).find_closest([5.0, 0.0], limit=2) == [PIECES[0], PIECES[2]]


def test_search_by_words(connection: psycopg.Connection) -> None:
    texts = [
        "Error VPN-812: check the network",
        "Error VPN-821: use a cable. This error is an error.",
        "Error PRT-17: the printers are empty",
        "Holidays",
    ]
    store = PostgresChunkStore(connection)
    pieces = [Chunk(text[:13], text) for text in texts]
    store.replace("help.md", DOCUMENT, pieces, [[1.0, 0.0]] * 4, "english")

    def find(question: str) -> list[str]:
        return [chunk.source for chunk in store.find_words(question, "english", limit=2)]

    assert find("What is the error VPN-821?")[0] == "Error VPN-821"  # rare words count more
    assert find("my printer") == ["Error PRT-17:"]  # "printer" also finds "printers"
    assert find("Is the network at the zebra farm free on holidays?") == []  # too little in common
    assert find("") == []


LONG_QUESTION = "Since this morning my new laptop shows {}, can somebody please help me quickly?"


@pytest.mark.parametrize("question", ["{}", LONG_QUESTION], ids=["alone", "in a long question"])
@pytest.mark.parametrize(
    "code",
    [
        *[
            "VPN-821",
            "VPN 821",
            "vpn821",
            "vpn_821",
            "VPN: 821",
            "VPN #821",
            "VPN.821",
            "VPN - 821",
        ],
        "VPN\u2011821",  # a hyphen that does not break the line
        "VPN\u00ad821",  # an invisible hyphen
        "VPN\u00a0821",  # a space that does not break the line
        "VPN\u2212821",  # a minus sign
        *["p41", "F 22", "net 555", "inv-2026-0042", "INV-2026", "VPN-821/812"],
    ],
)
def test_codes_are_found_however_people_write_them(
    connection: psycopg.Connection, question: str, code: str
) -> None:
    store = PostgresChunkStore(connection)
    pieces = [
        Chunk("wrong", "VPN-812, F-20, INV-2027-0001. My laptop shows this in the morning. Help!"),
        Chunk("right", "See VPN-821, the forms F-22/P-41, NET\u00a0555 or INV-2026-0042."),
    ]
    store.replace("help.md", DOCUMENT, pieces, [[1.0, 0.0]] * 2, "english")
    assert store.find_words(question.format(code), "english", limit=1) == pieces[1:]


def test_only_the_first_codes_of_a_very_long_question_count(
    connection: psycopg.Connection,
) -> None:
    store = PostgresChunkStore(connection)
    pieces = [Chunk("first", "ABC-100"), Chunk("last", "ABC-199")]
    store.replace("help.md", DOCUMENT, pieces, [[1.0, 0.0]] * 2, "english")
    question = " ".join(f"ABC-{number}" for number in range(100, 200))
    assert store.find_words(question, "english", limit=2) == pieces[:1]


def test_the_whole_code_must_match(connection: psycopg.Connection) -> None:
    store = PostgresChunkStore(connection)
    pieces = [
        Chunk("wrong", "INV-2026-0001. My new laptop shows this in the morning."),
        Chunk("right", "INV-2026-0042"),
    ]
    store.replace("invoices.md", DOCUMENT, pieces, [[1.0, 0.0]] * 2, "english")
    assert store.find_words(LONG_QUESTION.format("INV-2026-0042"), "english", limit=1) == pieces[1:]


@pytest.mark.parametrize(
    "question", ["x" * 3000 + "1", "x1" * 3000, "a-1 " * 3000, "\u0130\u00df-1"]
)
def test_strange_questions_are_no_problem(connection: psycopg.Connection, question: str) -> None:
    assert store_pieces(connection).find_words(question, "english", limit=1) == []


def test_similar_codes_and_numbers_are_not_mixed_up(connection: psycopg.Connection) -> None:
    store = PostgresChunkStore(connection)
    pieces = [Chunk("form", "Form S-05"), Chunk("price", "0.05 euros"), Chunk("time", "after 5")]
    store.replace("help.md", DOCUMENT, pieces, [[1.0, 0.0]] * 3, "english")
    question = "Somebody at reception told me yesterday to bring {}, where is it?"
    assert store.find_words(question.format("S-05"), "english", limit=3) == pieces[:1]
    for other in ("T-05", "after 5"):
        assert store.find_words(question.format(other), "english", limit=3) == []


def test_unknown_language_is_explained(connection: psycopg.Connection) -> None:
    with pytest.raises(DatabaseError, match="HANDBOOK_LANGUAGE"):
        PostgresChunkStore(connection).find_words("dogs", "klingon", limit=1)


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
    store.replace(trick, DOCUMENT, [Chunk(trick, trick)], [[1.0, 0.0]], "english")
    assert store.find_closest([1.0, 0.0], limit=1) == [Chunk(trick, trick)]
    assert store.find_words(trick, "english", limit=1) == [Chunk(trick, trick)]


def test_a_new_version_replaces_only_its_own_document(connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    other = Chunk("b.md", "Other")
    store.replace("b.md", DOCUMENT, [other], [[1.0, 0.0]], "english")
    new = Chunk("a.md > Cats", "Cats")
    store.replace("a.md", StoredDocument("new", "test-model"), [new], [[1.0, 0.0]], "english")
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
        store.replace("a.md", StoredDocument("new", "x"), PIECES[:2], [[1.0, 0.0], []], "english")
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


def test_stored_pieces_can_be_searched_right_after_an_update(
    connection: psycopg.Connection,
) -> None:
    store = store_pieces(connection)
    command.downgrade(alembic_config(), "0002")
    command.upgrade(alembic_config(), "head")
    assert store.find_words("coffee", "english", limit=1) == [PIECES[1]]
    # The next "ingest" must prepare everything again, to store codes and the right language.
    assert store.documents()["a.md"].fingerprint == ""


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
    monkeypatch.setenv("RERANKER_PROVIDER", "none")
    monkeypatch.setattr(cli, "create_embedding_model", lambda *_: FakeEmbeddingModel())
    monkeypatch.setattr(cli, "create_chat_model", lambda *_: FakeChatModel("On Fridays [1]"))
    assert cli.main(["ask", "dogs?"]) == 1  # nothing stored yet
    assert "handbook ingest" in capsys.readouterr().err
    assert cli.main(["ingest"]) == 0
    assert cli.main(["ask", "When may dogs come?"]) == 0
    assert "[1] holidays.md > Pets" in capsys.readouterr().out


def test_many_requests_share_a_few_connections(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store_pieces(connection)
    with open_pool(settings, 5) as pool:
        with ExitStack() as together:
            stores = [together.enter_context(borrow_chunk_store(pool, settings)) for _ in range(5)]
            assert [store.count_chunks() for store in stores] == [3] * 5
        # The database restarts, or cuts a connection that was not used for a long time.
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
            " WHERE datname = current_database() AND pid != pg_backend_pid()"
        )
        connection.commit()
        started = time.monotonic()
        with borrow_chunk_store(pool, settings) as store:
            assert store.count_chunks() == 3
        assert time.monotonic() - started < 5  # not one failed attempt after the other


def test_jobs_wait_run_and_end(connection: psycopg.Connection) -> None:
    jobs = PostgresJobStore(connection)
    assert not jobs.is_due()
    assert jobs.take() is None

    jobs.add("old.md", is_removal=False)
    jobs.add("new.md", is_removal=False)
    jobs.add("gone.md", is_removal=True)
    assert jobs.is_due()
    assert jobs.take() == Job("gone.md", "running", is_removal=True, attempts=1)  # removals first
    jobs.finish("gone.md")

    started = jobs.take()
    assert started == Job("old.md", "running", attempts=1)
    jobs.show_progress("old.md", 16, 40)
    assert jobs.jobs()["old.md"] == Job("old.md", "running", attempts=1, done=16, total=40)
    jobs.try_again("old.md", 60, "Later")
    assert jobs.jobs()["old.md"].problem == "Later"

    assert jobs.take() == Job("new.md", "running", attempts=1)
    jobs.fail("new.md", "Damaged")
    assert not jobs.is_due()  # one has failed, and the other must wait a minute
    connection.execute("UPDATE jobs SET next_attempt = now() WHERE document = 'old.md'")
    connection.commit()
    again = jobs.take()
    assert again is not None
    assert (again.document, again.attempts, again.done) == ("old.md", 2, 0)

    jobs.settle(["new.md", "old.md"])
    assert list(jobs.jobs()) == ["old.md"]  # only failed ones are forgotten


def test_job_of_a_stopped_worker_is_taken_again(connection: psycopg.Connection) -> None:
    jobs = PostgresJobStore(connection)
    jobs.add("difficult.md", is_removal=False)
    jobs.take()  # and then the worker disappears
    jobs.add("easy.md", is_removal=False)
    assert jobs.is_due()
    # The one with fewer attempts goes first, so a difficult document does not hold up the others.
    assert [job.document for job in (jobs.take(), jobs.take()) if job] == [
        "easy.md",
        "difficult.md",
    ]
    jobs.finish("easy.md")
    assert jobs.jobs()["difficult.md"].attempts == 2


def test_new_upload_restarts_a_job(connection: psycopg.Connection) -> None:
    jobs = PostgresJobStore(connection)
    jobs.add("a.md", is_removal=True)
    jobs.take()
    jobs.show_progress("a.md", 1, 2)
    jobs.add("a.md", is_removal=False)
    # The worker does not know about it, and ends the old job in one of these ways.
    jobs.show_progress("a.md", 2, 2)
    jobs.try_again("a.md", 60, "Later")
    jobs.fail("a.md", "Damaged")
    jobs.finish("a.md")
    assert jobs.jobs() == {"a.md": Job("a.md", "waiting")}


def test_worker_prepares_documents_in_the_real_database(
    settings: Settings,
    connection: psycopg.Connection,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / "pets.md").write_text("## Pets\nDogs only.")
    options = settings.model_copy(update={"handbook_folder": tmp_path})
    store, jobs = PostgresChunkStore(connection), PostgresJobStore(connection)
    jobs.add("pets.md", is_removal=False)

    pauses = 0

    def pause(seconds: float) -> None:
        nonlocal pauses
        pauses += 1
        if pauses == 1:
            assert jobs.jobs() == {}
            jobs.add("pets.md", is_removal=False)
            # The database restarts. The worker connects again, and does the job.
            connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                " WHERE datname = current_database() AND pid != pg_backend_pid()"
            )
            connection.commit()
        if pauses == 3:
            raise KeyboardInterrupt

    monkeypatch.setattr("handbook_assistant.worker.time.sleep", pause)
    with pytest.raises(KeyboardInterrupt):
        work(options, FakeEmbeddingModel())
    assert jobs.jobs() == {}
    assert store.chunks() == [Chunk("pets.md > Pets", "Pets\nDogs only.")]


def test_lost_connection_in_the_middle_of_a_job(
    settings: Settings, connection: psycopg.Connection, tmp_path: Path
) -> None:
    (tmp_path / "pets.md").write_text("Dogs only.")
    options = settings.model_copy(update={"handbook_folder": tmp_path})
    jobs = PostgresJobStore(connection)
    jobs.add("pets.md", is_removal=False)

    with closing(connect(settings)) as lost:

        class Model(FakeEmbeddingModel):
            def embed_documents(
                self, texts: list[str], progress: Progress = lambda ready: None
            ) -> list[Embedding]:
                connection.execute("SELECT pg_terminate_backend(%s)", [lost.info.backend_pid])
                connection.commit()
                return super().embed_documents(texts, progress)

        with pytest.raises(DatabaseError):
            work_once(options, Model(), PostgresChunkStore(lost), PostgresJobStore(lost))
    store = PostgresChunkStore(connection)
    assert store.chunks() == []  # without the lock, the old worker cannot change anything
    assert jobs.jobs()["pets.md"].status == "running"
    assert work_once(options, FakeEmbeddingModel(), store, jobs)
    assert (len(store.chunks()), jobs.jobs()) == (1, {})


def test_everybody_knows_if_a_worker_is_running(
    settings: Settings, connection: psycopg.Connection
) -> None:
    jobs = PostgresJobStore(connection)
    with closing(connect(settings)) as first, closing(connect(settings)) as second:
        assert not jobs.is_worker_running()
        PostgresJobStore(first).announce_worker()
        PostgresJobStore(second).announce_worker()  # a reserve does not have to wait here
        assert jobs.is_worker_running()
        first.close()
        assert jobs.is_worker_running()
    wait_until(lambda: not jobs.is_worker_running())


def test_second_worker_waits_for_the_first(
    settings: Settings, connection: psycopg.Connection
) -> None:
    jobs = PostgresJobStore(connection)
    jobs.add("pets.md", is_removal=False)
    with closing(connect(settings)) as other, PostgresChunkStore(other).only_writer():
        PostgresJobStore(other).take()
        # The job looks as if somebody has stopped halfway. The lock shows that this is not so.
        assert not work_once(settings, FakeEmbeddingModel(), PostgresChunkStore(connection), jobs)
        assert jobs.jobs()["pets.md"].attempts == 1


def person(subject: str, **about: Any) -> Person:
    """Somebody who comes from the login service."""
    anna = Person("https://login.example.com", subject, "Anna", "anna@example.com", may_edit=True)
    return replace(anna, **about)


def sign_in(connection: psycopg.Connection, settings: Settings, subject: str) -> UUID:
    """Return the id of a user who has just signed in."""
    sessions = PostgresSessionStore(connection, settings)
    user = sessions.user(sessions.start(person(subject)), is_active=True)
    assert user
    return user.id


def test_conversations_are_kept_and_deleted(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresConversationStore(connection)
    anna, ben = (sign_in(connection, settings, subject) for subject in "12")
    first, second = store.create(anna), store.create(anna)
    # "\u0000" is the character that PostgreSQL refuses in texts. A model could write it.
    answer = check_answer("dogs?", "On 9 Fridays [1][7]\0", PIECES)
    exchanges = [StoredExchange(f"dogs {number}?", "dogs?", answer) for number in range(4)]
    for exchange in exchanges:
        store.add(anna, first, exchange)
    store.add(anna, second, exchanges[0])

    kept = store.exchanges(anna, first)
    assert [one.question for one in kept] == ["dogs 0?", "dogs 1?", "dogs 2?", "dogs 3?"]
    assert [one.question for one in store.exchanges(anna, first, last=2)] == ["dogs 2?", "dogs 3?"]
    # Everything comes back, only without the text that did not pass our check.
    assert kept[0].answer == replace(answer, model_text="")
    assert kept[0].answer.unknown_numbers == ["9"]

    store.delete(anna, first)
    assert len(store.exchanges(anna, second)) == 1
    assert connection.execute("SELECT count(*) FROM exchanges").fetchone() == (1,)
    # One that is deleted, and one of somebody else, look the same.
    uses = (store.exchanges, store.delete, lambda who, gone: store.add(who, gone, exchanges[0]))
    for owner, conversation in ((anna, first), (ben, second)):
        for use in uses:
            with pytest.raises(UnknownConversationError):
                use(owner, conversation)
    assert len(store.exchanges(anna, second)) == 1


def test_a_session_ends(connection: psycopg.Connection, settings: Settings) -> None:
    store = PostgresSessionStore(connection, settings)
    token = store.start(person("1"))
    user = store.user(token, is_active=True)
    assert user and (user.name, user.may_edit) == ("Anna", True)
    assert store.user("another token", is_active=True) is None
    # A stolen copy of the database does not contain the token.
    kept = connection.execute("SELECT token_hash FROM sessions").fetchone()
    assert kept and token.encode() not in kept[0]

    # Using it keeps it alive.
    connection.execute("UPDATE sessions SET last_used_at = now() - interval '29 minutes'")
    just_used = "SELECT last_used_at > now() - interval '1 minute' FROM sessions"
    for is_active in (False, True):  # a page that only looks for news does not count
        assert store.user(token, is_active=is_active)
        assert connection.execute(just_used).fetchone() == (is_active,)

    # It ends after a time without use, and in any case after some hours.
    for column, time_ago in (("last_used_at", "31 minutes"), ("created_at", "481 minutes")):
        token = store.start(person("1"))
        connection.execute(f"UPDATE sessions SET {column} = now() - interval '{time_ago}'")  # noqa: S608
        assert store.user(token, is_active=True) is None
    store.start(person("1"))  # this also removes the ended ones
    assert connection.execute("SELECT count(*) FROM sessions").fetchone() == (1,)

    token = store.start(person("1"))
    store.end(token)
    store.end(token)  # twice is fine
    assert store.user(token, is_active=True) is None


def test_an_active_person_stays_signed_in_with_the_shortest_limit(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresSessionStore(
        connection, settings.model_copy(update={"session_idle_minutes": 1})
    )
    token = store.start(person("1"))
    for _ in range(3):
        connection.execute(
            "UPDATE sessions SET last_used_at = last_used_at - interval '40 seconds'"
        )
        assert store.user(token, is_active=True)


def test_a_person_stays_the_same_user(connection: psycopg.Connection, settings: Settings) -> None:
    store = PostgresSessionStore(connection, settings)
    # A new name and address, but the same number at the same login service.
    store.start(person("1"))
    store.start(person("1", name="Anna Berg", email="berg@example.com"))
    # The same address, but somebody else. Then the same number at another login service.
    store.start(person("2"))
    store.start(person("1", issuer="https://other.example.com"))
    assert [(one.name, one.email) for one in store.accounts()] == [
        ("Anna", "anna@example.com"),
        ("Anna", "anna@example.com"),
        ("Anna Berg", "berg@example.com"),
    ]


def test_a_blocked_user_is_out_at_once(
    connection: psycopg.Connection,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    store = PostgresSessionStore(connection, settings)
    token = store.start(person("1"))
    user = store.user(token, is_active=True)
    assert user
    monkeypatch.setattr(cli, "load_settings", lambda: settings)

    assert cli.main(["block", str(user.id)]) == 0
    assert "blocked" in capsys.readouterr().out
    assert store.user(token, is_active=True) is None
    with pytest.raises(BlockedUserError):
        store.start(person("1"))

    assert cli.main(["unblock", str(user.id)]) == 0
    assert store.user(token, is_active=True) is None  # the old session does not come back
    assert store.user(store.start(person("1")), is_active=True)
    capsys.readouterr()
    assert cli.main(["users"]) == 0
    assert "Anna <anna@example.com>" in capsys.readouterr().out
    assert cli.main(["block", str(uuid4())]) == 1
    assert "There is no user" in capsys.readouterr().err


def test_not_ready_when_the_tables_are_missing(connection: psycopg.Connection) -> None:
    store = PostgresConversationStore(connection)
    store.check_ready()
    command.downgrade(alembic_config(), "0003")
    with pytest.raises(DatabaseError, match="alembic upgrade head"):
        store.check_ready()
    command.upgrade(alembic_config(), "head")


def test_a_conversation_over_the_real_web_api(
    connection: psycopg.Connection, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    store_pieces(connection)
    model = FakeChatModel("Dogs may come [1]")
    embeddings = SimpleNamespace(embed_question=lambda question: [1.0, 0.0])
    monkeypatch.setattr("handbook_assistant.api.service.create_chat_model", lambda *_: model)
    monkeypatch.setattr(
        "handbook_assistant.api.service.create_embedding_model", lambda *_: embeddings
    )
    options = {"embedding_model_name": "test-model", "reranker_provider": "none"}
    with open_service(settings.model_copy(update=options)) as service:
        client = visit(service, service.sign_in(person("1"), None))
        conversation_id = client.post("/api/v1/conversations").json()["id"]
        for question in ("Dogs?", "And now?"):
            body = {"question": question, "conversation_id": conversation_id}
            assert client.post("/api/v1/answers", json=body).status_code == 200
        kept = client.get(f"/api/v1/conversations/{conversation_id}").json()["exchanges"]
    assert [one["question"] for one in kept] == ["Dogs?", "And now?"]
    assert kept[1]["answer"]["understood_as"] == "Dogs may come [1]"  # what the fake model says


def test_the_web_api_waits_for_a_database_that_is_not_running(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("handbook_assistant.database.CONNECT_TIMEOUT_SECONDS", 1)
    stopped = settings.model_copy(update={"database_port": 1, "reranker_provider": "none"})
    with (
        open_service(stopped) as service,  # opening works, so that the server can start first
        pytest.raises(DatabaseError, match="Could not connect"),
    ):
        service.check_ready()
