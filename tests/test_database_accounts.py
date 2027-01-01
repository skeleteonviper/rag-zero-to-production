"""The limited accounts of the server, the worker and the backups, in the real database.

What an account may do is only a list of words until somebody tries it. So here, the real parts of
the application do their whole work with these accounts, and then we try what is forbidden.
"""

import time
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from pydantic import SecretStr

from api_support import visit
from database_support import (
    DOCUMENT,
    EMBEDDINGS,
    GUEST,
    PIECES,
    exchange_about,
    person,
    sign_in,
    store_pieces,
)
from handbook_assistant import cli
from handbook_assistant.access import EVERYONE, Reader
from handbook_assistant.api.service import open_service
from handbook_assistant.chunk_store import PostgresChunkStore
from handbook_assistant.conversation_store import PostgresConversationStore, Rating, Reason
from handbook_assistant.database import borrow_connection, connect, explain_problems, open_pool
from handbook_assistant.database_accounts import BACKUP, RIGHTS, SERVER, WORKER, set_accounts
from handbook_assistant.errors import (
    BlockedUserError,
    DatabaseError,
    LimitError,
    NoConnectionError,
    SettingsError,
)
from handbook_assistant.job_store import PostgresJobStore
from handbook_assistant.leave_store import PostgresLeaveStore
from handbook_assistant.retention import Cleaner
from handbook_assistant.session_store import PostgresSessionStore
from handbook_assistant.settings import Settings
from handbook_assistant.ticket_store import PostgresTicketStore
from handbook_assistant.usage_store import HOUR, Limit, PostgresUsageStore
from handbook_assistant.worker import RulesKeeper, work_once
from support import FakeChatModel, FakeEmbeddingModel

pytestmark = pytest.mark.database

PASSWORDS = {
    "database_server_password": SecretStr("for the server"),
    "database_worker_password": SecretStr("for the worker"),
    "database_backup_password": SecretStr("for the backups"),
}


def as_account(settings: Settings, account: str) -> Settings:
    """Return the settings of a program that has only this account."""
    password = PASSWORDS[f"database_{account.removeprefix('handbook_')}_password"]
    return settings.model_copy(update={"database_user": account, "database_password": password})


@pytest.fixture
def owner(connection: psycopg.Connection, settings: Settings) -> psycopg.Connection:
    """The owner of the tables, after "handbook accounts"."""
    set_accounts(connection, settings.model_copy(update=PASSWORDS))
    return connection


@pytest.fixture
def server_connection(
    owner: psycopg.Connection, settings: Settings
) -> Iterator[psycopg.Connection]:
    with closing(connect(as_account(settings, SERVER))) as connection:
        yield connection


@pytest.fixture
def worker_connection(
    owner: psycopg.Connection, settings: Settings
) -> Iterator[psycopg.Connection]:
    with closing(connect(as_account(settings, WORKER))) as connection:
        yield connection


def test_every_table_has_a_decision(owner: psycopg.Connection) -> None:
    """Whoever adds a table must also decide who may use it, in database_accounts.py."""
    rows = owner.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    tables = {name for (name,) in rows} - {"alembic_version"}
    assert tables == RIGHTS[SERVER].keys() | RIGHTS[WORKER].keys()


def test_the_account_for_backups_reads_everything_and_changes_nothing(
    owner: psycopg.Connection, settings: Settings
) -> None:
    # An account belongs to the whole PostgreSQL, so it remembers what an earlier test gave it.
    name = sql.Identifier(BACKUP)
    owner.execute(sql.SQL("ALTER ROLE {} NOBYPASSRLS").format(name))
    owner.execute(sql.SQL("REVOKE pg_read_all_data FROM {}").format(name))
    set_accounts(owner, settings.model_copy(update=PASSWORDS))

    store_pieces(owner)
    owner.execute("INSERT INTO audit_events (action, about) VALUES ('test', '{}')")
    owner.execute("CREATE TABLE new_one (id int)")
    owner.execute("INSERT INTO new_one VALUES (1)")
    owner.commit()
    tables = owner.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()
    with closing(connect(as_account(settings, BACKUP))) as connection:
        connection.rollback()
        connection.autocommit = True  # so that we can go on after each refusal
        for (table,) in tables:
            counted = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
            # Also rows that the server sees only for somebody. And a table that nobody thought of.
            assert connection.execute(counted).fetchone() == owner.execute(counted).fetchone()
            # PostgreSQL itself says what this account may change: nothing, also no single column.
            row = connection.execute(
                "SELECT has_any_column_privilege(%(table)s, 'INSERT'),"
                " has_any_column_privilege(%(table)s, 'UPDATE'),"
                " has_table_privilege(%(table)s, 'DELETE, TRUNCATE, TRIGGER')",
                {"table": table},
            ).fetchone()
            assert row == (table == "backups", False, False), table
        connection.execute("INSERT INTO backups DEFAULT VALUES")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute("DELETE FROM backups")


def test_the_server_knows_the_last_backup(owner: psycopg.Connection, settings: Settings) -> None:
    store_pieces(owner)
    with open_service(as_account(settings, SERVER)) as service:
        assert service.find_last_backup() is None
        owner.execute("INSERT INTO backups VALUES ('2027-01-02Z'), ('2027-01-01Z')")
        owner.commit()
        assert service.find_last_backup() == datetime(2027, 1, 2, tzinfo=UTC)


def test_people_can_do_everything_with_the_account_of_the_server(
    owner: psycopg.Connection,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    store_pieces(owner)
    model = FakeChatModel("Dogs may come [1]")
    embeddings = SimpleNamespace(embed_question=lambda question: [1.0, 0.0])
    monkeypatch.setattr("handbook_assistant.api.service.create_chat_model", lambda *_: model)
    monkeypatch.setattr(
        "handbook_assistant.api.service.create_embedding_model", lambda *_: embeddings
    )
    (tmp_path / "a.md").write_text("Dogs")
    options = {
        "embedding_model_name": "test-model",
        "reranker_provider": "none",
        "handbook_folder": tmp_path,
        "keep_free_megabytes": 0,
        "upload_megabytes": 1,
    }
    with open_service(as_account(settings, SERVER).model_copy(update=options)) as service:
        token = service.sign_in(person("1"), None)
        assert service.sign_in(person("1"), token)  # and once more, without the old session
        client = visit(service, service.sign_in(person("1"), None))
        user_id = client.get("/api/v1/me").json()["id"]
        assert client.get("/health/ready").status_code == 200
        conversation = client.post("/api/v1/conversations").json()["id"]
        body = {"question": "Dogs?", "conversation_id": conversation}
        answer = client.post("/api/v1/answers", json=body).json()
        assert answer["outcome"] == "answered"
        rating = {"is_helpful": False, "reason": "wrong", "comment": "Cats too"}
        done = [
            client.put(f"/api/v1/answers/{answer['id']}/rating", json=rating),
            client.delete(f"/api/v1/answers/{answer['id']}/rating"),
            client.get(f"/api/v1/conversations/{conversation}"),
            client.get("/api/v1/me/privacy"),
            client.post("/api/v1/me/data"),
            client.put("/api/v1/documents/new.md", content=b"New"),
            client.get("/api/v1/documents"),
            client.delete("/api/v1/documents/a.md"),
            client.delete(f"/api/v1/conversations/{conversation}"),
            client.delete("/api/v1/me/conversations"),
        ]
        assert [one.status_code // 100 for one in done] == [2] * len(done), done
        assert service.count_ratings()
        assert service.library.backlog().jobs["waiting"] == 2
    assert PostgresChunkStore(owner).count_chunks() == 0  # the pieces went with their document
    row = owner.execute("SELECT count(*) FROM audit_events WHERE user_id = %s", [user_id])
    assert row.fetchone() == (8,)


def test_the_stores_work_with_the_account_of_the_server(
    server_connection: psycopg.Connection, settings: Settings, owner: psycopg.Connection
) -> None:
    anna, ben = (sign_in(server_connection, settings, subject) for subject in "12")
    conversations = PostgresConversationStore(server_connection)
    answer = conversations.add(anna, conversations.create(anna), exchange_about("dogs?"))
    conversations.rate(anna, answer, Rating(False, Reason.WRONG, "No"))
    assert len(conversations.unhelpful(1, 10)) == 1

    tickets, ticket = PostgresTicketStore(server_connection), uuid4()
    for _ in range(2):  # the second one changes nothing
        tickets.create(anna, ticket, "Broken", "My screen is black")
    assert len(tickets.open_tickets()) == 1
    tickets.close(ticket, ben)

    leave, first, second = PostgresLeaveStore(server_connection), uuid4(), uuid4()
    day = date.today() + timedelta(days=30)
    leave.create(anna, first, day, day)
    leave.create(anna, second, day + timedelta(days=1), day + timedelta(days=1))
    assert len(leave.waiting(ben)) == 2
    leave.decide(ben, first, approved=False, reason="No")
    leave.withdraw(anna, second)

    usage = PostgresUsageStore(server_connection)
    limit = Limit("test", anna, 1, HOUR, "Too much.")
    usage.use([limit])
    with pytest.raises(LimitError):
        usage.use([limit])

    # A blocked person stays out, and the refusal is written down.
    PostgresSessionStore(owner, settings).block(anna, blocked=True)
    with pytest.raises(BlockedUserError):
        PostgresSessionStore(server_connection, settings).start(person("1"))


def test_the_worker_can_do_its_work_with_its_account(
    worker_connection: psycopg.Connection,
    settings: Settings,
    owner: psycopg.Connection,
    tmp_path: Path,
) -> None:
    (tmp_path / "access.toml").write_text("[readers]\n'.' = ['everyone']\nnew = ['bosses']")
    (tmp_path / "pets.md").write_text("Dogs only.")
    options = settings.model_copy(update={"handbook_folder": tmp_path})
    store, jobs = PostgresChunkStore(worker_connection), PostgresJobStore(worker_connection)
    jobs.announce_worker()
    RulesKeeper(options).update(store)
    assert store.rules()["new"] == ("bosses",)
    for text in ("Dogs only.", "Cats too."):  # first a new document, then a new version
        (tmp_path / "pets.md").write_text(text)
        jobs.add("pets.md", is_removal=False)
        assert work_once(options, FakeEmbeddingModel(), store, jobs)
        assert jobs.jobs() == {}
        assert [one.text for one in PostgresChunkStore(owner).read_as(GUEST).chunks()] == [text]
    (tmp_path / "pets.md").unlink()
    jobs.add("pets.md", is_removal=True)
    assert work_once(options, FakeEmbeddingModel(), store, jobs)
    assert store.count_chunks() == 0


def test_the_worker_deletes_everything_old_with_its_account(
    worker_connection: psycopg.Connection,
    settings: Settings,
    owner: psycopg.Connection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    anna = sign_in(owner, settings, "1")
    conversations = PostgresConversationStore(owner)
    conversations.add(anna, conversations.create(anna), exchange_about("dogs?"))
    ticket = uuid4()
    PostgresTicketStore(owner).create(anna, ticket, "Broken", "Black")
    PostgresTicketStore(owner).close(ticket, anna)
    PostgresLeaveStore(owner).create(anna, uuid4(), date(2020, 1, 6), date(2020, 1, 6))
    # Everything is from 2020. Nobody can delete a ticket together with its account by accident:
    # the account is of today.
    for table, column in {
        "sessions": "created_at",
        "conversations": "last_used_at",
        "tickets": "closed_at",
        "audit_events": "happened_at",
    }.items():
        owner.execute(f"UPDATE {table} SET {column} = '2020-01-06'")  # noqa: S608
    owner.commit()
    Cleaner(settings).clean_if_due(worker_connection)
    for table in ("sessions", "conversations", "exchanges", "tickets", "leave_requests"):
        assert owner.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)  # noqa: S608
    assert owner.execute("SELECT count(*) FROM audit_events").fetchone() == (0,)

    owner.execute("UPDATE users SET last_login_at = '2020-01-06'")
    owner.commit()
    Cleaner(settings).clean_if_due(worker_connection)
    assert owner.execute("SELECT count(*) FROM users").fetchone() == (0,)
    assert "could not be deleted" not in caplog.text


def test_the_second_lock_hides_what_a_mistake_would_show(
    server_connection: psycopg.Connection, owner: psycopg.Connection
) -> None:
    """Somebody has forgotten to look at the rules. The database has not."""
    store = PostgresChunkStore(owner)
    for name, piece in zip(("a.md", "bosses/b.md", "nobody/c.md"), PIECES, strict=True):
        store.replace(name, DOCUMENT, [piece], EMBEDDINGS[:1], "english")
    store.set_rules({".": (EVERYONE,), "bosses": ('it\'s {me}, "boss"',)})

    server_connection.autocommit = True  # so that each command alone is a transaction
    forgotten = "SELECT text FROM chunks ORDER BY id"
    assert len(owner.execute(forgotten).fetchall()) == 3
    assert server_connection.execute(forgotten).fetchall() == []  # nobody has said who reads
    handbook = PostgresChunkStore(server_connection)
    assert handbook.count_chunks() == 0
    for groups, expected in ((set(), ["Dogs"]), ({'it\'s {me}, "boss"'}, ["Dogs", "Coffee"])):
        reader = Reader(frozenset(groups))
        assert [one.text for one in handbook.read_as(reader).chunks()] == expected
        with server_connection.transaction():
            server_connection.execute(
                "SELECT set_config('handbook.names', %s::text[]::text, true)", [reader.names]
            )
            assert [text for (text,) in server_connection.execute(forgotten)] == expected
        # It counts only until the end of the transaction. The next person starts with nothing.
        assert server_connection.execute(forgotten).fetchall() == []


FORBIDDEN = {
    SERVER: (
        # The record: change it, delete it, or write a line with another time.
        "UPDATE audit_events SET about = '{}'",
        "DELETE FROM audit_events",
        "TRUNCATE audit_events",
        "INSERT INTO audit_events (happened_at, action, about) VALUES (now(), 'saw', '{}')",
        # Who may read what, and who is blocked.
        "INSERT INTO access_rules VALUES ('bosses', '{everyone}')",
        "UPDATE access_rules SET readers = '{everyone}'",
        "UPDATE users SET is_blocked = false",
        "DELETE FROM users",
        # A backup that nobody has made.
        "INSERT INTO backups DEFAULT VALUES",
        # The handbook without the worker.
        "INSERT INTO chunks (document_id, source, text) VALUES (1, 'a', 'b')",
        "UPDATE chunks SET text = 'b'",
        "UPDATE exchanges SET answer = '{}'",
        # The tables themselves, and the other lock.
        "DROP TABLE audit_events",
        "ALTER TABLE chunks DISABLE ROW LEVEL SECURITY",
        "CREATE TABLE mine (id int)",
        "SET ROLE handbook_worker",
        "SELECT pg_read_file('/etc/passwd')",
        "COPY users TO PROGRAM 'cat'",
        "SELECT * FROM pg_authid",
    ),
    WORKER: (
        "UPDATE audit_events SET about = '{}'",
        "SELECT question FROM exchanges",
        "SELECT name FROM users",
        "SELECT email FROM users",
        "SELECT description FROM tickets",
        "SELECT reason FROM leave_requests",
        "UPDATE users SET is_blocked = false",
        "INSERT INTO sessions (token_hash, user_id, may_edit, groups)"
        " VALUES ('x', gen_random_uuid(), true, '{}')",
        "SET ROLE handbook_server",
    ),
}


@pytest.mark.parametrize("account", FORBIDDEN)
def test_what_an_account_cannot_do(
    owner: psycopg.Connection, settings: Settings, account: str
) -> None:
    with closing(connect(as_account(settings, account))) as connection:
        for command in FORBIDDEN[account]:
            with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
                connection.execute(command)


def test_nobody_can_remove_the_traces_of_today(
    worker_connection: psycopg.Connection, settings: Settings, owner: psycopg.Connection
) -> None:
    sign_in(owner, settings, "1")
    before = owner.execute("SELECT count(*) FROM audit_events").fetchone()
    owner.commit()
    with worker_connection.transaction():
        assert worker_connection.execute("DELETE FROM audit_events").rowcount == 0
    assert owner.execute("SELECT count(*) FROM audit_events").fetchone() == before != (0,)


def test_the_command_brings_the_accounts_up_to_date(
    owner: psycopg.Connection,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Somebody has given a right by hand, and removed a lock. And there is a new password.
    owner.execute(f"GRANT ALL ON audit_events TO {SERVER}")
    owner.execute(f"GRANT UPDATE (is_blocked) ON users TO {SERVER}")
    owner.execute(f"CREATE POLICY more ON chunks TO {SERVER} USING (true)")
    owner.execute("ALTER TABLE audit_events DISABLE ROW LEVEL SECURITY")
    store_pieces(owner)
    owner.commit()
    changed = PASSWORDS | {"database_server_password": SecretStr("a new one")}
    monkeypatch.setattr(cli, "load_settings", lambda: settings.model_copy(update=changed))
    for _ in range(2):  # doing it again does no harm
        assert cli.main(["accounts"]) == 0
    assert "up to date" in capsys.readouterr().out

    with pytest.raises(NoConnectionError):
        connect(as_account(settings, SERVER))
    monkeypatch.setitem(PASSWORDS, "database_server_password", SecretStr("a new one"))
    with closing(connect(as_account(settings, SERVER))) as connection:
        assert connection.execute("SELECT * FROM chunks").fetchall() == []
        for command in ("DELETE FROM audit_events", "UPDATE users SET is_blocked = false"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
                connection.execute(command)


@pytest.mark.parametrize("missing", PASSWORDS)
def test_an_account_without_a_password_is_refused(
    connection: psycopg.Connection, settings: Settings, missing: str
) -> None:
    options = settings.model_copy(update=PASSWORDS | {missing: SecretStr("")})
    with pytest.raises(SettingsError, match="DATABASE_SERVER_PASSWORD"):
        set_accounts(connection, options)


def test_the_tables_must_be_there_first(settings: Settings) -> None:
    with (
        closing(connect(settings)) as connection,
        pytest.raises(DatabaseError, match="alembic upgrade head"),
    ):
        set_accounts(connection, settings.model_copy(update=PASSWORDS))


def test_a_request_cannot_keep_the_database_busy_for_ever(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("handbook_assistant.database.LONGEST_MILLISECONDS", 200)
    started = time.monotonic()
    with open_pool(settings, 1) as pool, borrow_connection(pool, settings) as connection:
        with pytest.raises(DatabaseError, match="57014"), explain_problems():
            connection.execute("SELECT pg_sleep(20)")
        connection.rollback()
        # The same when our own code forgets to end a transaction.
        connection.execute("SELECT 1")
        time.sleep(0.6)
        with pytest.raises(psycopg.errors.IdleInTransactionSessionTimeout):
            connection.execute("SELECT 1")
    assert time.monotonic() - started < 10
