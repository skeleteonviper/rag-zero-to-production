"""The real PostgreSQL database: table changes, storing and searching.

These tests need Docker: "docker compose up --detach --wait". They create a separate database
and remove it afterwards, so they never touch the stored handbook.
"""

import logging
import random
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from dataclasses import replace
from datetime import date, timedelta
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
from handbook_assistant.access import EVERYONE, MAIN_FOLDER, Reader, Rules, folder_of
from handbook_assistant.answer_check import LeaveProposal, Outcome, Proposal, check_answer
from handbook_assistant.api.service import open_service
from handbook_assistant.audit_store import Action, PostgresAuditStore
from handbook_assistant.chunk_store import (
    PostgresChunkStore,
    PostgresReadableHandbook,
    StoredDocument,
    borrow_chunk_store,
)
from handbook_assistant.conversation_store import (
    PostgresConversationStore,
    Rating,
    Reason,
    StoredExchange,
)
from handbook_assistant.database import connect, open_pool
from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding, Progress
from handbook_assistant.errors import (
    BlockedUserError,
    DatabaseError,
    DocumentError,
    EvaluationError,
    LeaveConflictError,
    LimitError,
    ModelError,
    NoConnectionError,
    OwnRequestError,
    TicketAlreadySentError,
    UnknownAnswerError,
    UnknownConversationError,
    UnknownLeaveError,
    UnknownTicketError,
    WrongLeaveError,
)
from handbook_assistant.evaluation import load_questions
from handbook_assistant.job_store import Job, PostgresJobStore
from handbook_assistant.leave_proposal import show_leave
from handbook_assistant.leave_store import PostgresLeaveStore
from handbook_assistant.retention import AT_ONCE, Cleaner
from handbook_assistant.session_store import Person, PostgresSessionStore
from handbook_assistant.settings import THIS_COMPUTER, Settings, load_settings
from handbook_assistant.ticket_proposal import show_proposal
from handbook_assistant.ticket_store import PostgresTicketStore
from handbook_assistant.usage_store import HOUR, Limit, PostgresUsageStore, borrow_usage_store
from handbook_assistant.worker import work, work_once
from support import TEST_HANDBOOK, FakeChatModel, FakeEmbeddingModel

pytestmark = pytest.mark.database

PROJECT = Path(__file__).parents[1]
TEST_DATABASE = "handbook_test"
PIECES = [Chunk("a.md > Dogs", "Dogs"), Chunk("b.md > Coffee", "Coffee"), Chunk("c.md > Tea", "T")]
DOCUMENT = StoredDocument("fingerprint", "test-model")
EMBEDDINGS = [[1.0, 0.0], [0.0, 1.0], [0.6, 0.8]]
GUEST = Reader(frozenset())  # may read what everyone may
OPEN: Rules = {MAIN_FOLDER: (EVERYONE,)}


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
    """A connection to a database that has its tables, and lets everyone read the main folder."""
    command.upgrade(alembic_config(), "head")
    with closing(connect(settings)) as connection:
        PostgresChunkStore(connection).set_rules(OPEN)
        yield connection


def find_closest(store: PostgresChunkStore, embedding: Embedding, limit: int) -> list[Chunk]:
    """Search as somebody without any group."""
    return [found.chunk for found in store.read_as(GUEST).find_closest(embedding, limit)]


def find_words(store: PostgresChunkStore, question: str, language: str, limit: int) -> list[Chunk]:
    """Search as somebody without any group."""
    return [found.chunk for found in store.read_as(GUEST).find_words(question, language, limit)]


def pieces_in(store: PostgresChunkStore) -> list[Chunk]:
    """Read everything that somebody without any group may read."""
    return store.read_as(GUEST).chunks()


def store_pieces(connection: psycopg.Connection) -> PostgresChunkStore:
    """Store three pieces as one document."""
    store = PostgresChunkStore(connection)
    store.replace("a.md", DOCUMENT, PIECES, EMBEDDINGS, "english")
    return store


def test_closest_piece_comes_first(connection: psycopg.Connection) -> None:
    # The length of an embedding does not matter, only its direction.
    assert find_closest(store_pieces(connection), [5.0, 0.0], limit=2) == [PIECES[0], PIECES[2]]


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
        return [chunk.source for chunk in find_words(store, question, "english", limit=2)]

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
    assert find_words(store, question.format(code), "english", limit=1) == pieces[1:]


def test_when_nothing_else_works_one_common_word_is_enough(
    connection: psycopg.Connection,
) -> None:
    store = PostgresChunkStore(connection)
    pieces = [Chunk("dogs", "Dogs may come on Fridays."), Chunk("tea", "We have tea and coffee.")]
    store.replace("help.md", DOCUMENT, pieces, [[1.0, 0.0]] * 2, "english")
    question = "Yesterday somebody at reception told me to ask you about visitors, badges and dogs"
    handbook = store.read_as(GUEST)
    assert handbook.find_words(question, "english", 3) == []
    (found,) = handbook.find_words(question, "english", 3, any_word=True)
    assert found.chunk == pieces[0]
    # It must still share a word.
    assert handbook.find_words("Where can I park?", "english", 3, any_word=True) == []


def test_only_the_first_codes_of_a_very_long_question_count(
    connection: psycopg.Connection,
) -> None:
    store = PostgresChunkStore(connection)
    pieces = [Chunk("first", "ABC-100"), Chunk("last", "ABC-199")]
    store.replace("help.md", DOCUMENT, pieces, [[1.0, 0.0]] * 2, "english")
    question = " ".join(f"ABC-{number}" for number in range(100, 200))
    assert find_words(store, question, "english", limit=2) == pieces[:1]


def test_the_whole_code_must_match(connection: psycopg.Connection) -> None:
    store = PostgresChunkStore(connection)
    pieces = [
        Chunk("wrong", "INV-2026-0001. My new laptop shows this in the morning."),
        Chunk("right", "INV-2026-0042"),
    ]
    store.replace("invoices.md", DOCUMENT, pieces, [[1.0, 0.0]] * 2, "english")
    assert (
        find_words(store, LONG_QUESTION.format("INV-2026-0042"), "english", limit=1) == pieces[1:]
    )


@pytest.mark.parametrize(
    "question", ["x" * 3000 + "1", "x1" * 3000, "a-1 " * 3000, "\u0130\u00df-1"]
)
def test_strange_questions_are_no_problem(connection: psycopg.Connection, question: str) -> None:
    assert find_words(store_pieces(connection), question, "english", limit=1) == []


def test_similar_codes_and_numbers_are_not_mixed_up(connection: psycopg.Connection) -> None:
    store = PostgresChunkStore(connection)
    pieces = [Chunk("form", "Form S-05"), Chunk("price", "0.05 euros"), Chunk("time", "after 5")]
    store.replace("help.md", DOCUMENT, pieces, [[1.0, 0.0]] * 3, "english")
    question = "Somebody at reception told me yesterday to bring {}, where is it?"
    assert find_words(store, question.format("S-05"), "english", limit=3) == pieces[:1]
    for other in ("T-05", "after 5"):
        assert find_words(store, question.format(other), "english", limit=3) == []


READING = {name for name in vars(PostgresReadableHandbook) if not name.startswith("_")}


@pytest.mark.parametrize("seed", range(5))
def test_nobody_ever_gets_something_that_they_may_not_read(
    connection: psycopg.Connection, seed: int
) -> None:
    """Try random documents, rules and people, and compare with a simple calculation."""
    chance = random.Random(seed)  # noqa: S311 - always the same "random" values, so we can repeat it
    groups = ["office", "managers", "people team", "Ünï 'code\"", EVERYONE]
    folders = [MAIN_FOLDER, "managers", "people-team", "Managers", "50%_\\"]
    store = PostgresChunkStore(connection)
    names = {
        (f"{folder}/" if folder != MAIN_FOLDER else "") + f"{'north/' * deeper}{number}.md"
        for folder in folders
        for number, deeper in enumerate((0, 0, folder != MAIN_FOLDER))
    }
    for name in names:
        pieces = [Chunk(f"{name} > {number}", f"dogs {number}") for number in range(2)]
        embeddings = [[chance.random(), 1.0] for _ in pieces]
        store.replace(name, DOCUMENT, pieces, embeddings, "english")

    for _ in range(10):
        rules = {
            folder: tuple(chance.sample(groups, chance.randint(0, 2)))
            for folder in chance.sample(folders, chance.randint(0, len(folders)))
        }
        store.set_rules(rules)
        assert store.rules() == rules
        reader = Reader(frozenset(chance.sample(groups[:-1], chance.randint(0, 3))))
        allowed = {folder for folder, who in rules.items() if {*who} & {*reader.groups, EVERYONE}}
        expected = {
            f"{name} > {number}"
            for name in names
            if folder_of(name) in allowed
            for number in (0, 1)
        }

        handbook = store.read_as(reader)
        got = {
            "chunks": handbook.chunks(),
            "find_closest": [one.chunk for one in handbook.find_closest([1.0, 0.0], 1000)],
            "find_words": [one.chunk for one in handbook.find_words("dogs", "english", 1000)],
        }
        for name, chunks in got.items():
            assert {chunk.source for chunk in chunks} == expected, name
        for found in handbook.find_closest([1.0, 0.0], 1000):
            assert found.folder == folder_of(found.chunk.source)
        assert handbook.rules() == {folder: rules[folder] for folder in allowed}
        # Whoever adds another function to this class must add it here too.
        assert {*got, "rules"} == READING


@pytest.mark.parametrize(
    ("texts", "hidden", "question"),
    [
        # Hidden pieces with one of the words would change how rare each word is.
        (["dogs and cats", "dogs", "cats, birds and fish", "a fish"], "dogs", "dogs or fish"),
        # Hidden pieces about something else would change of how many pieces we count.
        (["sugar, bread, milk", *["bread, milk"] * 3], "paper", "sugar, bread, milk"),
    ],
)
def test_hidden_documents_do_not_change_the_order(
    connection: psycopg.Connection, texts: list[str], hidden: str, question: str
) -> None:
    store = PostgresChunkStore(connection)
    pieces = [Chunk(f"{number}", text) for number, text in enumerate(texts)]
    store.replace("a.md", DOCUMENT, pieces, [[1.0, 0.0]] * len(texts), "english")
    before = find_words(store, question, "english", 100)
    assert before
    many = [Chunk(f"hidden {number}", hidden) for number in range(40)]
    store.replace("managers/a.md", DOCUMENT, many, [[1.0, 0.0]] * 40, "english")
    store.set_rules({**OPEN, "managers": ("managers",)})
    assert find_words(store, question, "english", 100) == before
    # Somebody who may read them does get another result.
    manager = store.read_as(Reader(frozenset({"managers"})))
    assert [one.chunk for one in manager.find_words(question, "english", 100)] != before


def test_rules_change_all_at_once(settings: Settings, connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    with closing(connect(settings)) as other:
        # Stop in the middle of a change: the old rules are deleted, but not yet for good.
        other.execute("DELETE FROM access_rules")
        assert pieces_in(store) == PIECES
    with pytest.raises(DatabaseError):  # the second rule is wrong, so the first does not count
        store.set_rules({MAIN_FOLDER: ("nobody",), "a": ("\0",)})
    assert store.rules() == OPEN


def test_an_update_closes_everything_until_there_are_rules(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = store_pieces(connection)
    store.replace("managers/a.md", DOCUMENT, PIECES[:1], EMBEDDINGS[:1], "english")
    conversations = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    conversation = conversations.create(anna)
    answer = check_answer("dogs?", "On Fridays [1]", PIECES)
    exchange = StoredExchange("dogs?", "dogs?", answer, frozenset({MAIN_FOLDER}))
    conversations.add(anna, conversation, exchange)

    command.downgrade(alembic_config(), "0006")
    command.upgrade(alembic_config(), "head")
    assert pieces_in(store) == []
    assert connection.execute("SELECT count(*) FROM sessions").fetchone() == (0,)
    # Nobody knows where the old answer came from, so it needs the right to read everything.
    manager = Reader(frozenset({"managers"}))
    store.set_rules({**OPEN, "managers": ("managers",)})
    assert conversations.exchanges(anna, GUEST, conversation) == []
    (kept,) = conversations.exchanges(anna, manager, conversation)
    assert kept.folders == {MAIN_FOLDER, "managers"}


def test_old_answers_need_the_right_to_read_all_their_folders(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresConversationStore(connection)
    handbook = PostgresChunkStore(connection)
    handbook.set_rules({**OPEN, "managers": ("managers",)})
    anna = sign_in(connection, settings, "1")
    conversation = store.create(anna)
    answer = check_answer("dogs?", "On Fridays [1]", PIECES)
    for question, folders in (
        ("public", {MAIN_FOLDER}),
        ("nothing found", set[str]()),
        ("both", {MAIN_FOLDER, "managers"}),
        ("closed", {"people"}),  # a folder without a rule
    ):
        store.add(anna, conversation, StoredExchange(question, "", answer, frozenset(folders)))

    def questions(reader: Reader, last: int | None = None) -> list[str]:
        return [one.question for one in store.exchanges(anna, reader, conversation, last)]

    assert questions(GUEST) == ["public", "nothing found"]
    assert questions(GUEST, last=1) == ["nothing found"]  # the last one that they may read
    assert questions(Reader(frozenset({"managers"}))) == ["public", "nothing found", "both"]


def test_unknown_language_is_explained(connection: psycopg.Connection) -> None:
    with pytest.raises(DatabaseError, match="HANDBOOK_LANGUAGE"):
        find_words(PostgresChunkStore(connection), "dogs", "klingon", limit=1)


def test_what_is_stored_is_saved_for_good(
    settings: Settings, connection: psycopg.Connection
) -> None:
    store_pieces(connection)
    with closing(connect(settings)) as other:
        store = PostgresChunkStore(other)
        assert pieces_in(store) == PIECES
        assert store.count_chunks() == len(PIECES)
        assert store.documents() == {"a.md": DOCUMENT}
        assert store.embedding_models() == {"test-model"}


def test_forgetting_fingerprints_keeps_the_pieces(connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    store.forget_fingerprints()
    assert store.documents() == {"a.md": StoredDocument("", "test-model")}
    assert pieces_in(store) == PIECES


def test_text_is_never_run_as_a_command(connection: psycopg.Connection) -> None:
    store = PostgresChunkStore(connection)
    trick = "'); DROP TABLE chunks; -- %s 日本語"
    store.replace(trick, DOCUMENT, [Chunk(trick, trick)], [[1.0, 0.0]], "english")
    assert find_closest(store, [1.0, 0.0], limit=1) == [Chunk(trick, trick)]
    assert find_words(store, trick, "english", limit=1) == [Chunk(trick, trick)]


def test_a_new_version_replaces_only_its_own_document(connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    other = Chunk("b.md", "Other")
    store.replace("b.md", DOCUMENT, [other], [[1.0, 0.0]], "english")
    new = Chunk("a.md > Cats", "Cats")
    store.replace("a.md", StoredDocument("new", "test-model"), [new], [[1.0, 0.0]], "english")
    assert pieces_in(store) == [new, other]
    assert store.documents()["a.md"].fingerprint == "new"


def test_a_removed_document_takes_its_pieces_with_it(connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    store.remove("a.md")
    assert pieces_in(store) == []
    assert connection.execute("SELECT count(*) FROM chunks").fetchone() == (0,)


def test_a_failed_change_keeps_the_old_version(connection: psycopg.Connection) -> None:
    store = store_pieces(connection)
    with pytest.raises(DatabaseError, match="reported a problem"):
        # The second embedding is empty, which the database refuses.
        store.replace("a.md", StoredDocument("new", "x"), PIECES[:2], [[1.0, 0.0], []], "english")
    assert pieces_in(store) == PIECES
    assert store.documents() == {"a.md": DOCUMENT}


def test_people_can_search_while_a_document_is_replaced(
    settings: Settings, connection: psycopg.Connection
) -> None:
    store = store_pieces(connection)
    with closing(connect(settings)) as other:
        # Stop in the middle of a change: everything is deleted, but not yet final.
        other.execute("DELETE FROM documents")
        assert len(find_closest(store, [1.0, 0.0], limit=10)) == len(PIECES)


def test_only_one_program_changes_the_handbook(
    settings: Settings, connection: psycopg.Connection
) -> None:
    store = store_pieces(connection)
    with closing(connect(settings)) as connection_of_other:
        other = PostgresChunkStore(connection_of_other)
        with store.only_writer():
            with pytest.raises(DatabaseError, match="Someone else"), other.only_writer():
                pass
            assert pieces_in(other) == PIECES  # reading is always possible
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
        find_closest(store, [1.0, 0.0, 0.0], limit=1)


def test_missing_tables_are_explained(settings: Settings) -> None:
    with (
        closing(connect(settings)) as connection,
        pytest.raises(DatabaseError, match="alembic upgrade head"),
    ):
        pieces_in(PostgresChunkStore(connection))


def test_tables_of_an_older_version_are_explained(connection: psycopg.Connection) -> None:
    command.downgrade(alembic_config(), "0001")
    with pytest.raises(DatabaseError, match="alembic upgrade head"):
        PostgresChunkStore(connection).documents()


def test_ready_notices_a_forgotten_update(connection: psycopg.Connection) -> None:
    store = PostgresConversationStore(connection)
    store.check_ready()
    connection.commit()
    command.downgrade(alembic_config(), "0011")
    with pytest.raises(DatabaseError, match="alembic upgrade head"):
        store.check_ready()


def test_stored_pieces_can_be_searched_right_after_an_update(
    connection: psycopg.Connection,
) -> None:
    store = store_pieces(connection)
    command.downgrade(alembic_config(), "0002")
    command.upgrade(alembic_config(), "head")
    store.set_rules(OPEN)
    assert find_words(store, "coffee", "english", limit=1) == [PIECES[1]]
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
    assert pieces_in(PostgresChunkStore(connection)) == []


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
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    (tmp_path / "pets.md").write_text("## Pets\nDogs only.")
    rules = tmp_path / "access.toml"
    rules.write_text("[readers]\n'.' = ['everyone']\nmanagers = ['bosses']")
    options = settings.model_copy(update={"handbook_folder": tmp_path})
    store, jobs = PostgresChunkStore(connection), PostgresJobStore(connection)
    jobs.add("pets.md", is_removal=False)
    seen = []

    class Model(FakeEmbeddingModel):
        def embed_documents(
            self, texts: list[str], progress: Progress = lambda ready: None
        ) -> list[Embedding]:
            """Take long, and meanwhile somebody changes the rules."""
            seen.append(store.rules())
            rules.write_text("[readers]\n'.' = ['everyone']")
            progress(0)
            seen.append(store.rules())
            return super().embed_documents(texts, progress)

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
        if pauses == 2:
            rules.write_text("[readers]\n'.' = ['office']")  # while there is no work
        if pauses == 3:
            raise KeyboardInterrupt

    monkeypatch.setattr("handbook_assistant.worker.time.sleep", pause)
    # A document must be read in the other process. There, this change does not exist.
    monkeypatch.delattr("handbook_assistant.ingestion.read_document")
    with pytest.raises(KeyboardInterrupt):
        work(options, Model())
    assert store.rules() == {".": ("office",)}
    store.set_rules(OPEN)
    assert seen[:2] == [{".": (EVERYONE,), "managers": ("bosses",)}, {".": (EVERYONE,)}]
    assert jobs.jobs() == {}
    assert pieces_in(store) == [Chunk("pets.md > Pets", "Pets\nDogs only.")]
    assert "Now using the new rules" in caplog.text
    assert "bosses" not in caplog.text  # with Google, these are the addresses of people
    assert "office" not in caplog.text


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
    assert pieces_in(store) == []  # without the lock, the old worker cannot change anything
    assert jobs.jobs()["pets.md"].status == "running"
    assert work_once(options, FakeEmbeddingModel(), store, jobs)
    assert (len(pieces_in(store)), jobs.jobs()) == (1, {})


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


def test_conversations_are_kept_and_deleted(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresConversationStore(connection)
    anna, ben = (sign_in(connection, settings, subject) for subject in "12")
    first, second = store.create(anna), store.create(anna)
    # "\u0000" is the character that PostgreSQL refuses in texts. A model could write it.
    answer = check_answer("dogs?", "On 9 Fridays [1][7]\0", PIECES)
    exchanges = [
        StoredExchange(f"dogs {number}?", "dogs?", answer, frozenset({MAIN_FOLDER}))
        for number in range(4)
    ]
    for exchange in exchanges:
        store.add(anna, first, exchange)
    store.add(anna, second, exchanges[0])

    kept = store.exchanges(anna, GUEST, first)
    assert [one.question for one in kept] == ["dogs 0?", "dogs 1?", "dogs 2?", "dogs 3?"]
    assert [one.question for one in store.exchanges(anna, GUEST, first, last=2)] == [
        "dogs 2?",
        "dogs 3?",
    ]
    # Everything comes back, only without the text that did not pass our check.
    assert kept[0].answer == replace(answer, model_text="")
    assert kept[0].answer.unknown_numbers == ["9"]

    store.delete(anna, first)
    assert len(store.exchanges(anna, GUEST, second)) == 1
    assert connection.execute("SELECT count(*) FROM exchanges").fetchone() == (1,)
    # One that is deleted, and one of somebody else, look the same.
    uses = (
        lambda who, gone: store.exchanges(who, GUEST, gone),
        store.delete,
        lambda who, gone: store.add(who, gone, exchanges[0]),
    )
    for owner, conversation in ((anna, first), (ben, second)):
        for use in uses:
            with pytest.raises(UnknownConversationError):
                use(owner, conversation)
    assert len(store.exchanges(anna, GUEST, second)) == 1


def test_a_session_ends(connection: psycopg.Connection, settings: Settings) -> None:
    store = PostgresSessionStore(connection, settings)
    token = store.start(person("1"))
    user = store.user(token, is_active=True)
    assert user and (user.name, user.may_edit) == ("Anna", True)
    assert user.reader == Reader(frozenset({"office"}))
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


def limit(user_id: UUID | None, most: int) -> Limit:
    return Limit("question", user_id, most, HOUR, "Enough.")


def is_counted(store: PostgresUsageStore, *limits: Limit) -> bool:
    try:
        store.use(limits)
    except LimitError:
        return False
    return True


def test_uses_are_counted_for_each_person(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresUsageStore(connection)
    store.check_ready()
    anna, ben = (sign_in(connection, settings, subject) for subject in ("1", "2"))
    assert [is_counted(store, limit(anna, 2)) for _ in range(3)] == [True, True, False]
    assert is_counted(store, limit(ben, 2))
    assert is_counted(store, replace(limit(anna, 2), kind="upload"))
    with pytest.raises(LimitError, match=r"Enough. You can try again in 60 minutes") as caught:
        store.use([limit(anna, 2)])
    assert 3590 < caught.value.retry_after <= 3600


def test_the_count_starts_again_after_its_time(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresUsageStore(connection)
    anna = sign_in(connection, settings, "1")
    assert [is_counted(store, limit(anna, 1)) for _ in range(2)] == [True, False]
    connection.execute("UPDATE usage SET started_at = now() - interval '1 hour'")
    connection.commit()
    assert [is_counted(store, limit(anna, 1)) for _ in range(2)] == [True, False]


def test_when_the_common_limit_is_reached_the_person_loses_nothing(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresUsageStore(connection)
    anna, ben = (sign_in(connection, settings, subject) for subject in ("1", "2"))
    assert is_counted(store, limit(anna, 5), limit(None, 1))
    assert not is_counted(store, limit(ben, 5), limit(None, 1))
    counts = connection.execute("SELECT user_id, used FROM usage ORDER BY user_id").fetchall()
    assert counts == [(anna, 1), (None, 1)]  # nothing for Ben
    # Whoever is deleted takes the count along.
    connection.execute("DELETE FROM users WHERE id = %s", [anna])
    assert connection.execute("SELECT count(*) FROM usage").fetchone() == (1,)


def test_many_requests_at_once_cannot_pass_the_limit(
    connection: psycopg.Connection, settings: Settings
) -> None:
    anna = sign_in(connection, settings, "1")
    with open_pool(settings, 10) as pool:

        def ask(_: int) -> bool:
            with borrow_usage_store(pool, settings) as store:
                return is_counted(store, limit(anna, 5))  # type: ignore[arg-type]

        with ThreadPoolExecutor(20) as threads:
            assert sum(threads.map(ask, range(20))) == 5


def test_not_ready_when_the_tables_are_missing(connection: psycopg.Connection) -> None:
    stores: list[
        PostgresConversationStore
        | PostgresUsageStore
        | PostgresAuditStore
        | PostgresTicketStore
        | PostgresLeaveStore
    ]
    stores = [
        PostgresLeaveStore(connection),
        PostgresTicketStore(connection),
        PostgresConversationStore(connection),
        PostgresUsageStore(connection),
        PostgresAuditStore(connection),
    ]
    for store in stores:
        store.check_ready()
    command.downgrade(alembic_config(), "0003")
    for store in stores:
        with pytest.raises(DatabaseError, match="alembic upgrade head"):
            store.check_ready()
    command.upgrade(alembic_config(), "head")


def actions(connection: psycopg.Connection, user_id: UUID | None = None) -> list[str]:
    """Return what the record says about this user, or about commands and the worker."""
    events = PostgresAuditStore(connection).latest(1, None, 100)
    return [event.action for event in events if event.user_id == user_id]


def exchange_about(question: str, folder: str = MAIN_FOLDER) -> StoredExchange:
    answer = check_answer(question, "On Fridays [1]", PIECES)
    return StoredExchange(question, question, answer, frozenset({folder}))


def test_changes_are_written_down_with_the_change(
    connection: psycopg.Connection,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "load_settings", lambda: settings)
    sessions = PostgresSessionStore(connection, settings)
    conversations = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    conversations.delete(anna, conversations.create(anna))
    with pytest.raises(UnknownConversationError):
        conversations.delete(anna, uuid4())  # nothing happens, so nothing is written down
    conversations.create(anna)
    conversations.delete_all(anna)
    assert cli.main(["block", str(anna)]) == 0
    with pytest.raises(BlockedUserError):
        sessions.start(person("1"))
    assert cli.main(["unblock", str(anna)]) == 0

    assert actions(connection, anna) == [
        "signed in",
        "deleted a conversation",
        "deleted all their conversations",
        "was refused",
    ]
    assert actions(connection) == ["changed who may read", "blocked", "unblocked"]
    # Nothing to delete, and the same rules again: these are no changes.
    conversations.delete_all(anna)
    PostgresChunkStore(connection).set_rules(OPEN)
    assert len(actions(connection, anna)) == 4
    assert len(actions(connection)) == 3

    capsys.readouterr()
    assert cli.main(["audit"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 7
    assert lines[0].endswith("a command or the worker  changed who may read  .")
    assert f"a command or the worker  blocked  {anna}" in lines[-3]
    assert cli.main(["audit", "--user", str(anna), "--most", "2"]) == 0
    shown = capsys.readouterr().out
    assert "was refused" in shown  # the newest ones, also what a command did to this person
    assert "unblocked" in shown
    assert "signed in" not in shown
    assert "There may be more" in shown
    assert "Anna" not in shown


def test_the_record_names_changed_folders_but_no_people(connection: psycopg.Connection) -> None:
    store = PostgresChunkStore(connection)
    store.set_rules({**OPEN, "managers": ("anna@example.com",), "it": ("ben@example.com",)})
    store.set_rules({**OPEN, "managers": ("carla@example.com",)})
    events = PostgresAuditStore(connection).latest(1, None, 100)
    assert [event.about for event in events] == [
        [MAIN_FOLDER],
        ["it", "managers"],
        ["it", "managers"],
    ]


def test_the_record_shows_only_the_last_days(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresAuditStore(connection)
    anna = sign_in(connection, settings, "1")
    connection.execute("UPDATE audit_events SET happened_at = now() - interval '3 days'")
    connection.commit()
    store.write(anna, Action.SAW, ["a.md", "b.md"])
    (event,) = store.latest(2, None, 100)
    assert (event.action, event.about) == ("saw pages of", ["a.md", "b.md"])
    assert [event.action for event in store.events_of(anna)] == ["signed in", "saw pages of"]
    assert store.events_of(uuid4()) == []
    # Of one person only, when somebody asks for that.
    ben = sign_in(connection, settings, "2")
    assert [event.user_id for event in store.latest(2, ben, 100)] == [ben]


def test_people_get_and_delete_only_their_own_conversations(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresConversationStore(connection)
    anna, ben = (sign_in(connection, settings, subject) for subject in "12")
    of_anna, of_ben = store.create(anna), store.create(ben)
    store.create(anna)  # without a question
    store.add(anna, of_anna, exchange_about("dogs?"))
    store.add(anna, of_anna, exchange_about("salaries?", "managers"))
    store.add(ben, of_ben, exchange_about("cats?"))

    (kept,), left_out = store.everything(anna, GUEST)
    assert (kept.conversation_id, kept.question, left_out) == (of_anna, "dogs?", 1)
    assert (kept.answer, kept.pages) == ("On Fridays [1]", ["a.md > Dogs"])
    assert kept.asked_at.tzinfo

    assert (store.count(anna), store.count(ben)) == (1, 1)
    assert store.delete_all(anna) == 2
    assert (store.count(anna), store.count(ben)) == (0, 1)
    assert store.everything(anna, GUEST) == ([], 0)


def test_forgetting_somebody_leaves_no_name(
    connection: psycopg.Connection,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "load_settings", lambda: settings)
    anna, ben = (sign_in(connection, settings, subject) for subject in "12")
    store = PostgresConversationStore(connection)
    store.add(anna, store.create(anna), exchange_about("dogs?"))
    PostgresTicketStore(connection).create(anna, uuid4(), "Mouse", "Broken")
    leave = PostgresLeaveStore(connection)
    of_ben = uuid4()
    leave.create(anna, uuid4(), MONDAY, FRIDAY)
    leave.create(ben, of_ben, MONDAY, FRIDAY)
    leave.decide(anna, of_ben, approved=True, reason="")
    assert is_counted(PostgresUsageStore(connection), limit(anna, 5))

    assert cli.main(["forget", str(anna)]) == 0
    assert "all conversations, tickets and leave requests are deleted" in capsys.readouterr().out
    left = {}
    for table in ("conversations", "exchanges", "usage", "tickets"):
        left[table] = connection.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608
    assert set(left.values()) == {(0,)}
    assert connection.execute("SELECT id FROM users").fetchall() == [(ben,)]
    assert connection.execute("SELECT user_id FROM sessions").fetchall() == [(ben,)]
    # What Anna has decided about Ben stays, but without a name.
    (kept,) = connection.execute("SELECT user_id, state, decided_by FROM leave_requests").fetchall()
    assert kept == (ben, "approved", None)
    assert leave.of_user(ben)[0].decided_by == ""
    # The record keeps what this number did, but nobody knows any more who it was.
    did = ["signed in", "created ticket", "sent leave request", "approved leave request"]
    assert actions(connection, anna) == did
    assert actions(connection)[-1] == "deleted everything about"
    assert cli.main(["forget", str(anna)]) == 1
    assert "There is no user" in capsys.readouterr().err


def test_tickets_are_kept_and_closed(connection: psycopg.Connection, settings: Settings) -> None:
    store = PostgresTicketStore(connection)
    anna, ben, dana = (sign_in(connection, settings, subject) for subject in "123")
    first, second, of_ben = uuid4(), uuid4(), uuid4()
    created = store.create(anna, first, "Mouse", "Broken '); DROP TABLE tickets; --")
    assert (created.id, created.closed_at) == (first, None)
    assert not store.exists(anna, second)
    assert store.exists(anna, first)
    assert not store.exists(ben, first)
    assert store.create(anna, first, created.title, created.description) == created
    with pytest.raises(TicketAlreadySentError):
        store.create(anna, first, created.title, "Another text")
    later = store.create(anna, second, "Screen", "Black")
    assert later.number > created.number
    store.create(ben, of_ben, "Phone", "Lost")
    with pytest.raises(UnknownTicketError):
        store.create(ben, first, "Mouse", "Mine")

    assert store.of_user(anna) == [later, created]
    assert [one.ticket.id for one in store.open_tickets()] == [first, second, of_ben]
    assert (store.open_tickets()[0].name, store.open_tickets()[0].email) == (
        "Anna",
        "anna@example.com",
    )
    store.close(first, dana)
    assert [one.ticket.id for one in store.open_tickets()] == [second, of_ben]
    assert store.of_user(anna)[1].closed_at
    for gone in (first, uuid4()):
        with pytest.raises(UnknownTicketError):
            store.close(gone, dana)
    # Only what really happened is written down, and only the id: a title can be private.
    assert actions(connection, anna) == ["signed in", "created ticket", "created ticket"]
    (event,) = PostgresAuditStore(connection).events_of(dana)[1:]
    assert (event.action, event.about) == ("closed ticket", [str(first)])


def test_two_clicks_at_the_same_moment_make_one_ticket(
    connection: psycopg.Connection, settings: Settings
) -> None:
    anna, ticket_id = sign_in(connection, settings, "1"), uuid4()

    def click(number: int) -> int:
        with connect(settings) as own:
            return PostgresTicketStore(own).create(anna, ticket_id, "Mouse", "Broken").number

    with ThreadPoolExecutor(4) as people:
        assert len(set(people.map(click, range(4)))) == 1
    assert actions(connection, anna).count("created ticket") == 1


def test_only_tickets_that_are_long_closed_are_deleted(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresTicketStore(connection)
    anna = sign_in(connection, settings, "1")
    still_open, new, old = uuid4(), uuid4(), uuid4()
    for ticket_id in (still_open, new, old):
        store.create(anna, ticket_id, "Mouse", "Broken")
    connection.execute("UPDATE tickets SET created_at = now() - interval '99 days'")
    age = "UPDATE tickets SET closed_at = now() - %s::interval WHERE id = %s"
    connection.execute(age, ["9 days", new])
    connection.execute(age, ["11 days", old])
    connection.commit()
    Cleaner(settings.model_copy(update={"keep_tickets_days": 10})).clean_if_due(connection)
    assert [ticket.id for ticket in store.of_user(anna)] == [new, still_open]


MONDAY, FRIDAY = date(2027, 5, 3), date(2027, 5, 7)


def test_leave_goes_from_step_to_step(connection: psycopg.Connection, settings: Settings) -> None:
    store = PostgresLeaveStore(connection)
    anna, ben, carla = (sign_in(connection, settings, subject) for subject in "123")
    connection.execute("UPDATE users SET name = 'Carla' WHERE id = %s", [carla])
    connection.commit()
    first, second, of_ben = uuid4(), uuid4(), uuid4()
    store.create(anna, first, MONDAY, FRIDAY)
    store.create(anna, first, MONDAY, FRIDAY)  # the reply was lost
    assert (store.exists(anna, first), store.exists(ben, first)) == (True, False)
    with pytest.raises(LeaveConflictError, match="with other days"):
        store.create(anna, first, MONDAY, MONDAY)
    with pytest.raises(UnknownLeaveError):
        store.create(ben, first, MONDAY, FRIDAY)
    for days in ((FRIDAY, date(2027, 5, 14)), (date(2027, 4, 30), MONDAY), (MONDAY, MONDAY)):
        with pytest.raises(WrongLeaveError, match="some of these days"):
            store.create(anna, uuid4(), *days)
    store.create(anna, second, date(2027, 5, 10), date(2027, 5, 10))
    store.create(ben, of_ben, MONDAY, FRIDAY)
    assert [one.id for one in store.of_user(anna)] == [second, first]

    # A manager sees the oldest first, and never their own.
    assert [one.request.id for one in store.waiting(carla)] == [first, second, of_ben]
    assert [one.request.id for one in store.waiting(anna)] == [of_ben]
    with pytest.raises(OwnRequestError):
        store.decide(anna, first, approved=True, reason="")
    store.decide(carla, first, approved=True, reason="")
    (waiting, other) = store.waiting(carla)
    assert (waiting.request.id, waiting.approved_days) == (second, 5)
    assert (other.request.id, other.approved_days) == (of_ben, 0)
    assert (waiting.name, waiting.email) == ("Anna", "anna@example.com")

    with pytest.raises(WrongLeaveError, match="already approved"):
        store.create(anna, uuid4(), FRIDAY, date(2027, 5, 12))  # one waits, and one is approved

    # Every other way out of a decision is closed.
    with pytest.raises(LeaveConflictError, match="already decided"):
        store.decide(ben, first, approved=False, reason="No")
    with pytest.raises(LeaveConflictError):
        store.withdraw(anna, first)
    with pytest.raises(UnknownLeaveError):
        store.withdraw(ben, second)
    with pytest.raises(UnknownLeaveError):
        store.decide(carla, uuid4(), approved=True, reason="")

    store.decide(carla, second, approved=False, reason="Too many are away.")
    declined, approved = store.of_user(anna)
    assert (declined.state, declined.reason) == ("declined", "Too many are away.")
    assert (approved.state, approved.decided_by, approved.reason) == ("approved", "Carla", "")
    store.withdraw(ben, of_ben)
    (withdrawn,) = store.of_user(ben)
    assert (withdrawn.state, withdrawn.decided_at) == ("withdrawn", None)
    store.create(ben, uuid4(), MONDAY, FRIDAY)  # the days are free again
    # Only what really happened is written down.
    sent = "sent leave request"
    assert actions(connection, anna) == ["signed in", sent, sent]
    assert actions(connection, ben) == ["signed in", sent, "withdrew leave request", sent]
    did = ["signed in", "approved leave request", "declined leave request"]
    assert actions(connection, carla) == did


def test_two_managers_at_the_same_moment_make_one_decision(
    connection: psycopg.Connection, settings: Settings
) -> None:
    anna, *managers = (sign_in(connection, settings, subject) for subject in "12345")
    request = uuid4()
    PostgresLeaveStore(connection).create(anna, request, MONDAY, FRIDAY)

    def decide(manager: UUID) -> bool:
        with connect(settings) as own:
            try:
                PostgresLeaveStore(own).decide(manager, request, approved=True, reason="")
            except LeaveConflictError:
                return False
            return True

    with ThreadPoolExecutor(4) as people:
        assert sum(people.map(decide, managers)) == 1
    done = [action for one in managers for action in actions(connection, one)]
    assert done.count("approved leave request") == 1


def test_the_same_days_in_two_tabs_make_one_request(
    connection: psycopg.Connection, settings: Settings
) -> None:
    anna = sign_in(connection, settings, "1")

    def send(request_id: UUID) -> bool:
        with connect(settings) as own:
            try:
                PostgresLeaveStore(own).create(anna, request_id, MONDAY, FRIDAY)
            except WrongLeaveError:
                return False
            return True

    with ThreadPoolExecutor(4) as tabs:
        assert sum(tabs.map(send, [uuid4() for _ in range(4)])) == 1
        same = uuid4()
        PostgresLeaveStore(connection).withdraw(
            anna, PostgresLeaveStore(connection).of_user(anna)[0].id
        )
        assert all(tabs.map(send, [same] * 4))  # one form, and four clicks
    assert len(PostgresLeaveStore(connection).of_user(anna)) == 2


@pytest.mark.parametrize(
    "change",
    [
        "decided_by = user_id",
        "last_day = first_day - 1",
        "state = 'done'",
        "state = 'approved'",  # without the time of the decision
        "decided_at = now()",  # without a decision
        "state = 'declined', decided_at = now()",  # without a reason
        "reason = 'No'",
    ],
)
def test_the_database_refuses_a_request_that_makes_no_sense(
    connection: psycopg.Connection, settings: Settings, change: str
) -> None:
    anna = sign_in(connection, settings, "1")
    PostgresLeaveStore(connection).create(anna, uuid4(), MONDAY, FRIDAY)
    with pytest.raises(psycopg.errors.CheckViolation):
        connection.execute(f"UPDATE leave_requests SET {change}")  # noqa: S608
    connection.rollback()


def test_leave_is_deleted_long_after_its_last_day(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresLeaveStore(connection)
    anna = sign_in(connection, settings, "1")
    old, new = uuid4(), uuid4()
    for request_id, age in ((old, 12), (new, 9)):
        day = date.today() - timedelta(days=age)
        store.create(anna, request_id, day, day)
    Cleaner(settings.model_copy(update={"keep_leave_days": 10})).clean_if_due(connection)
    assert [request.id for request in store.of_user(anna)] == [new]


def test_old_things_are_deleted_and_new_ones_stay(
    connection: psycopg.Connection, settings: Settings
) -> None:
    options = {"keep_conversations_days": 10, "keep_accounts_days": 20, "keep_audit_days": 30}
    settings = settings.model_copy(update=options)
    store = PostgresConversationStore(connection)
    users = {name: sign_in(connection, settings, name) for name in ("old", "new", "blocked")}
    old, new = store.create(users["new"]), store.create(users["new"])
    connection.execute("DELETE FROM sessions")
    connection.execute("UPDATE users SET is_blocked = true WHERE id = %s", [users["blocked"]])
    connection.execute(
        "UPDATE users SET last_login_at = now() - interval '21 days' WHERE id <> %s", [users["new"]]
    )
    connection.execute(
        "UPDATE users SET last_login_at = now() - interval '19 days' WHERE id = %s", [users["new"]]
    )
    age = "UPDATE conversations SET last_used_at = now() - %s::interval WHERE id = %s"
    connection.execute(age, ["11 days", old])
    connection.execute(age, ["9 days", new])
    connection.execute("DELETE FROM audit_events")
    connection.execute(
        "INSERT INTO audit_events (happened_at, action, about)"
        " SELECT now() - days * interval '1 day', 'saw pages of', '{}'"
        " FROM unnest(ARRAY[29, 31]) AS days"
    )
    connection.commit()

    Cleaner(settings).clean_if_due(connection)
    assert connection.execute("SELECT id FROM conversations").fetchall() == [(new,)]
    kept = {row[0] for row in connection.execute("SELECT id FROM users")}
    assert kept == {users["new"], users["blocked"]}
    assert connection.execute("SELECT count(*) FROM audit_events").fetchone() == (1,)


def test_a_new_question_keeps_an_old_conversation(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    conversation = store.create(anna)
    connection.execute("UPDATE conversations SET last_used_at = now() - interval '1 year'")
    connection.commit()
    store.add(anna, conversation, exchange_about("dogs?"))
    Cleaner(settings).clean_if_due(connection)
    assert store.count(anna) == 1


def test_the_clean_up_waits_for_nobody(
    connection: psycopg.Connection, settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    store = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    store.create(anna)
    connection.execute("UPDATE conversations SET last_used_at = now() - interval '1 year'")
    connection.commit()
    count = "SELECT count(*) FROM conversations"
    with closing(connect(settings)) as other:
        other.execute("UPDATE conversations SET last_used_at = now()")  # not final yet
        connection.execute("SET lock_timeout = '2s'")
        connection.commit()
        Cleaner(settings).clean_if_due(connection)  # it leaves out what somebody is using
        assert "could not be deleted" not in caplog.text  # it did not wait until the time was up
        assert connection.execute(count).fetchone() == (1,)
        connection.commit()
        other.rollback()  # the question failed, so the conversation is still old
    Cleaner(settings).clean_if_due(connection)
    assert connection.execute(count).fetchone() == (0,)


def test_the_clean_up_deletes_only_old_sessions(
    connection: psycopg.Connection, settings: Settings
) -> None:
    old, new = (sign_in(connection, settings, subject) for subject in "12")
    connection.execute(
        "UPDATE sessions SET created_at = now() - interval '481 minutes' WHERE user_id = %s", [old]
    )
    # Somebody who is signed in keeps the account.
    connection.execute("UPDATE users SET last_login_at = now() - interval '2 years'")
    connection.commit()
    Cleaner(settings).clean_if_due(connection)
    assert connection.execute("SELECT user_id FROM sessions").fetchall() == [(new,)]
    assert connection.execute("SELECT id FROM users").fetchall() == [(new,)]


def test_one_problem_does_not_stop_the_clean_up(
    connection: psycopg.Connection,
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("handbook_assistant.retention.AGAIN_SECONDS", 0)
    PostgresConversationStore(connection).create(sign_in(connection, settings, "1"))
    connection.execute("UPDATE conversations SET last_used_at = now() - interval '1 year'")
    connection.execute("ALTER TABLE conversations RENAME TO away")
    connection.execute(
        "INSERT INTO audit_events (happened_at, action, about) VALUES ('2020-01-01', 'x', '{}')"
    )
    connection.commit()
    cleaner = Cleaner(settings)
    cleaner.clean_if_due(connection)
    assert "Old conversations could not be deleted" in caplog.text
    old = "SELECT count(*) FROM audit_events WHERE happened_at < '2021-01-01'"
    assert connection.execute(old).fetchone() == (0,)
    connection.execute("ALTER TABLE away RENAME TO conversations")
    connection.commit()
    cleaner.clean_if_due(connection)  # soon again, and not in an hour
    assert connection.execute("SELECT count(*) FROM conversations").fetchone() == (0,)


def test_the_clean_up_works_in_steps_and_once_an_hour(
    connection: psycopg.Connection, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def add_old_lines(number: int) -> None:
        connection.execute(
            "INSERT INTO audit_events (happened_at, action, about)"
            " SELECT now() - interval '2 years', 'saw pages of', '{}' FROM generate_series(1, %s)",
            [number],
        )
        connection.commit()

    def old_lines() -> Any:
        old = "happened_at < now() - interval '1 year'"
        row = connection.execute(f"SELECT count(*) FROM audit_events WHERE {old}").fetchone()  # noqa: S608
        connection.commit()
        return row[0] if row else None

    cleaner = Cleaner(settings)
    add_old_lines(2 * AT_ONCE + 1)
    cleaner.clean_if_due(connection)
    assert old_lines() == 0
    add_old_lines(1)
    cleaner.clean_if_due(connection)
    assert old_lines() == 1  # it was here a moment ago
    later = time.monotonic() + 3601
    monkeypatch.setattr("handbook_assistant.retention.time.monotonic", lambda: later)
    cleaner.clean_if_due(connection)
    assert old_lines() == 0


def test_an_update_knows_when_old_conversations_were_used(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    asked, empty = store.create(anna), store.create(anna)
    store.add(anna, asked, exchange_about("dogs?"))
    connection.execute("UPDATE conversations SET created_at = now() - interval '9 days'")
    connection.execute("UPDATE exchanges SET created_at = now() - interval '4 days'")
    connection.commit()
    command.downgrade(alembic_config(), "0008")
    command.upgrade(alembic_config(), "head")
    rows = connection.execute(
        "SELECT id, extract(day FROM now() - last_used_at)::int FROM conversations"
    ).fetchall()
    assert dict(rows) == {asked: 4, empty: 9}


def test_the_version_before_tickets_can_still_read_a_conversation(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    conversation = store.create(anna)
    store.add(anna, conversation, exchange_about("dogs?"))
    ticket = Proposal(uuid4(), "Mouse", "Broken")
    prepared = replace(exchange_about("Open a ticket"), answer=show_proposal(ticket, []))
    store.add(anna, conversation, prepared)
    (_, with_ticket), _ = store.everything(anna, GUEST)
    assert with_ticket.proposal
    assert with_ticket.proposal["title"] == "Mouse"
    connection.commit()
    command.downgrade(alembic_config(), "0009")
    left = connection.execute("SELECT question FROM exchanges").fetchall()
    connection.commit()
    command.upgrade(alembic_config(), "head")
    assert left == [("dogs?",)]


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
        data = client.post("/api/v1/me/data").json()
    assert [one["question"] for one in kept] == ["Dogs?", "And now?"]
    assert kept[1]["answer"]["understood_as"] == "Dogs may come [1]"  # what the fake model says
    assert [one["question"] for one in data["questions"]] == ["Dogs?", "And now?"]
    assert [(one["action"], one["about"]) for one in data["record"]] == [
        ("signed in", []),
        ("saw pages of", ["a.md"]),
        ("saw pages of", ["a.md"]),
        ("downloaded their data", []),
    ]


def test_the_web_api_waits_for_a_database_that_is_not_running(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("handbook_assistant.database.CONNECT_TIMEOUT_SECONDS", 1)
    stopped = settings.model_copy(update={"database_port": 1, "reranker_provider": "none"})
    with (
        open_service(stopped) as service,  # opening works, so that the server can start first
        pytest.raises(NoConnectionError, match="Could not connect"),
    ):
        service.check_ready()


def test_going_back_before_leave_keeps_the_conversations(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    conversation = store.create(anna)
    ticket = Proposal(uuid4(), "Mouse", "Broken")
    leave = LeaveProposal(uuid4(), MONDAY, None)
    for question, answer in (
        ("Open a ticket", show_proposal(ticket, [])),
        ("I need leave on 3 May", show_leave(leave, [])),
    ):
        store.add(anna, conversation, replace(exchange_about(question), answer=answer))
    (with_ticket, with_leave), _ = store.everything(anna, GUEST)
    assert (with_ticket.leave, with_leave.proposal) == (None, None)
    assert with_leave.leave == {"id": str(leave.id), "first_day": "2027-05-03", "last_day": None}
    connection.commit()
    command.downgrade(alembic_config(), "0010")
    left = connection.execute("SELECT question FROM exchanges").fetchall()
    connection.commit()
    command.upgrade(alembic_config(), "head")
    assert left == [("Open a ticket",), ("I need leave on 3 May",)]


def rated(
    store: PostgresConversationStore, owner: UUID, question: str, rating: Rating | None
) -> UUID:
    """Keep an answer in a new conversation, rate it, and return its id."""
    answer = store.add(owner, store.create(owner), exchange_about(question))
    store.rate(owner, answer, rating)
    return answer


def test_ratings_reach_the_team_without_a_name(
    connection: psycopg.Connection,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "load_settings", lambda: settings)
    store = PostgresConversationStore(connection)
    anna, ben = sign_in(connection, settings, "1"), sign_in(connection, settings, "2")
    rated(store, anna, "A good one?", Rating(True))
    rated(store, anna, "Nobody has rated this?", None)
    first = rated(store, anna, 'Say "24"?', Rating(False, Reason.WRONG, "It is\n25."))
    rated(store, anna, "And this?", Rating(False, Reason.OTHER))
    old = rated(store, ben, "Long ago?", Rating(False, Reason.OUTDATED))
    connection.execute(
        "UPDATE exchanges SET rated_at = now() - interval '8 days' WHERE answer_id = %s", [old]
    )
    with pytest.raises(UnknownAnswerError):
        store.rate(ben, first, None)  # it is not his
    with pytest.raises(UnknownAnswerError):
        store.rate(ben, uuid4(), None)
    prepared = exchange_about("Open a ticket")  # we have only prepared something, so no answer
    prepared = replace(prepared, answer=replace(prepared.answer, outcome=Outcome.PROPOSED))
    with pytest.raises(UnknownAnswerError):
        store.rate(anna, store.add(anna, store.create(anna), prepared), Rating(True))
    assert store.count_ratings() == {"helpful": 1, "unhelpful": 2}
    connection.commit()

    assert cli.main(["ratings"]) == 0
    shown = capsys.readouterr().out
    for expected in (
        "wrong",
        'Question: Say "24"?',
        "Answer: On Fridays [1]",
        "Pages: a.md > Dogs",
    ):
        assert expected in shown
    assert "Comment: It is\n25." in shown
    assert "Rated in the last 7 days: 1 helpful, 2 not." in shown
    for hidden in ("A good one?", "Nobody has rated", "Long ago?", "Anna", str(anna)):
        assert hidden not in shown
    # Each person sees in their record that somebody has read this. Once, and not for each answer.
    about_anna = PostgresAuditStore(connection).events_of(anna)
    assert [one.action for one in about_anna if one.about == [str(anna)]] == [
        "showed the team the unhelpful answers of"
    ]
    assert len(PostgresAuditStore(connection).events_of(ben)) == 1  # only his login

    assert cli.main(["ratings", "--most", "1"]) == 0
    shown = capsys.readouterr().out
    assert "And this?" in shown
    assert 'Say "24"?' not in shown  # not only "24", because the time can contain it
    assert "There may be more" in shown
    assert cli.main(["ratings", "--days", "9"]) == 0
    assert "Long ago?" in capsys.readouterr().out


def test_ratings_become_questions_for_the_exam(
    connection: psycopg.Connection,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(cli, "load_settings", lambda: settings)
    store = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    question = 'Is "24" right,\nor C:\\25?'
    rated(store, anna, question, Rating(False, Reason.WRONG))
    connection.commit()
    assert cli.main(["ratings", "--as-questions"]) == 0
    text = capsys.readouterr().out
    file = tmp_path / "questions.toml"
    file.write_text(text, encoding="utf-8")
    with pytest.raises(EvaluationError):  # a person must complete it first
        load_questions(file, PIECES)
    done = text.replace('kind = ""', 'kind = "exact"').replace(
        'source = ""', 'source = "a.md > Dogs"'
    )
    file.write_text(done.replace("facts = []", 'facts = ["24"]'), encoding="utf-8")
    (complete,) = load_questions(file, PIECES)
    assert complete.question == question
    # The name stays the same tomorrow, so the team sees which ones it already has.
    ((answer_id,),) = connection.execute("SELECT answer_id FROM exchanges").fetchall()
    assert complete.id == f"rated-{answer_id.hex[:8]}"


def test_ratings_are_deleted_with_the_conversation_and_can_be_downloaded(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    conversation = store.create(anna)
    answer = store.add(anna, conversation, exchange_about("Dogs?"))
    rating = Rating(False, Reason.INCOMPLETE, "And cats?")
    store.rate(anna, answer, rating)
    (kept,) = store.exchanges(anna, GUEST, conversation)
    assert (kept.answer_id, kept.rating) == (answer, rating)
    (downloaded,), _ = store.everything(anna, GUEST)
    assert downloaded.rating == rating
    store.rate(anna, answer, None)
    assert store.exchanges(anna, GUEST, conversation)[0].rating is None
    assert connection.execute("SELECT rated_at, rating_comment FROM exchanges").fetchall() == [
        (None, "")
    ]
    store.rate(anna, answer, rating)
    store.delete(anna, conversation)
    assert store.count_ratings() == {"helpful": 0, "unhelpful": 0}
    assert store.unhelpful(1, 10) == []


@pytest.mark.parametrize(
    "change",
    [
        "is_helpful = true",  # without a time
        "rated_at = now()",
        "rated_at = now(), is_helpful = true, rating_comment = 'x'",
        "rated_at = now(), is_helpful = false",  # without a reason
        "rated_at = now(), is_helpful = false, rating_reason = 'boring'",
        "rating_reason = 'wrong'",
        "answer_id = NULL",
    ],
)
def test_the_database_refuses_a_rating_that_makes_no_sense(
    connection: psycopg.Connection, settings: Settings, change: str
) -> None:
    store = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    store.add(anna, store.create(anna), exchange_about("Dogs?"))
    with pytest.raises(psycopg.errors.IntegrityError), connection.transaction():
        connection.execute(f"UPDATE exchanges SET {change}")  # noqa: S608 - our texts above


def test_answers_from_before_the_ratings_can_be_rated(
    connection: psycopg.Connection, settings: Settings
) -> None:
    store = PostgresConversationStore(connection)
    anna = sign_in(connection, settings, "1")
    conversation = store.create(anna)
    for question in ("One?", "Two?"):
        store.add(anna, conversation, exchange_about(question))
    connection.commit()
    command.downgrade(alembic_config(), "0011")
    command.upgrade(alembic_config(), "head")
    one, two = store.exchanges(anna, GUEST, conversation)
    assert one.answer_id
    assert one.answer_id != two.answer_id
    store.rate(anna, one.answer_id, Rating(True))
    assert store.count_ratings() == {"helpful": 1, "unhelpful": 0}


def test_we_know_for_how_long_a_document_waits(connection: psycopg.Connection) -> None:
    jobs = PostgresJobStore(connection)
    assert jobs.oldest_seconds() == 0
    for name in ("a.md", "b.md", "c.md", "d.md"):
        jobs.add(name, is_removal=False)
    change = "UPDATE jobs SET next_attempt = now() - {} * interval '1 minute' WHERE document = %s"
    for name, minutes in (("a.md", 10), ("b.md", 20), ("c.md", -30), ("d.md", 60)):
        connection.execute(change.format(minutes), [name])
    connection.execute("UPDATE jobs SET status = 'failed' WHERE document = 'd.md'")
    # "c" waits for its next attempt, and "d" for a person. Neither waits for the worker.
    assert jobs.oldest_seconds() == pytest.approx(1200, abs=30)
