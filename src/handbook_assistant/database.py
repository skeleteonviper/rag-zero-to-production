"""Connect to PostgreSQL, the database, and explain in plain words when that fails."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg_pool import ConnectionPool, PoolTimeout

from handbook_assistant.errors import DatabaseError, NoConnectionError
from handbook_assistant.settings import Settings

CONNECT_TIMEOUT_SECONDS = 10

# A request should take milliseconds here. If one takes this long, something is wrong, and the
# database gives up. Otherwise it would keep a connection that others need. The worker and the
# commands have no such limit, because a change of all tables may take a while.
LONGEST_MILLISECONDS = 30_000

# The worker and "handbook ingest" hold a lock for a long time. If their computer disappears
# without a word, the database would normally keep that lock for about two hours, and nobody could
# take over. With this, it asks after 30 seconds of silence, and gives up after three questions.
NOTICE_LOST_COMPUTERS = """
    SELECT set_config('tcp_keepalives_idle', '30', false),
           set_config('tcp_keepalives_interval', '10', false),
           set_config('tcp_keepalives_count', '3', false)
"""


def connect(settings: Settings) -> psycopg.Connection:
    """Open a connection. The caller must close it."""
    try:
        connection = psycopg.connect(**_connection_options(settings))
        try:
            with connection.transaction():
                connection.execute(NOTICE_LOST_COMPUTERS)
        except psycopg.Error:
            connection.close()
            raise
        return connection
    except psycopg.OperationalError:
        # Leave out the original message: it is long, technical and names the user.
        raise _no_connection(settings) from None


@contextmanager
def open_pool(settings: Settings, connections: int) -> Iterator[ConnectionPool]:
    """Keep connections open for many requests, because opening one takes time.

    The database does not have to run yet, and it may restart later.
    """

    def check(connection: psycopg.Connection) -> None:
        # Never hand out a dead connection. When one is dead, the database has probably restarted.
        # So replace all of them at once, instead of finding out one after the other.
        try:
            ConnectionPool.check_connection(connection)
        except psycopg.OperationalError:
            pool.drain()
            raise

    with ConnectionPool(
        kwargs={
            **_connection_options(settings),
            "options": f"-c statement_timeout={LONGEST_MILLISECONDS}"
            f" -c idle_in_transaction_session_timeout={LONGEST_MILLISECONDS}",
        },
        min_size=1,
        max_size=connections,
        timeout=CONNECT_TIMEOUT_SECONDS,  # how long a request waits for a connection
        # After this time the pool gives up, and the next request makes it try again. A longer
        # time means longer pauses, and then we would notice late that the database is back.
        reconnect_timeout=CONNECT_TIMEOUT_SECONDS,
        check=check,
        name="handbook",
    ) as pool:
        yield pool


@contextmanager
def borrow_connection(pool: ConnectionPool, settings: Settings) -> Iterator[psycopg.Connection]:
    """Take a connection out of the pool, and give it back afterwards."""
    try:
        with pool.connection() as connection:
            yield connection
    except PoolTimeout:
        raise _no_connection(settings) from None


def _connection_options(settings: Settings) -> dict[str, Any]:
    """Return what PostgreSQL needs to know to let us in."""
    return {
        "host": settings.database_host,
        "port": settings.database_port,
        "dbname": settings.database_name,
        "user": settings.database_user,
        "password": settings.database_password.get_secret_value(),
        "sslmode": settings.database_sslmode,
        "connect_timeout": CONNECT_TIMEOUT_SECONDS,
    }


def _no_connection(settings: Settings) -> NoConnectionError:
    return NoConnectionError(
        f"Could not connect to the database at {settings.database_host}:"
        f"{settings.database_port}. Is it running (docker compose up --detach --wait)? "
        "If it is, check the DATABASE_ settings, such as DATABASE_PASSWORD."
    )


@contextmanager
def explain_problems() -> Iterator[None]:
    """Turn the database's technical errors into messages that say what to do."""
    try:
        yield
    except (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn):
        raise DatabaseError(
            "The tables in the database are missing or too old. Update them with: "
            "uv run alembic upgrade head"
        ) from None
    except psycopg.errors.UndefinedObject:
        raise DatabaseError(
            "The database does not know this language. Check HANDBOOK_LANGUAGE, or use: simple"
        ) from None
    except psycopg.Error as error:
        # The code is safe to show. The full message could repeat a text from the handbook.
        code = error.sqlstate or type(error).__name__
        raise DatabaseError(f"The database reported a problem ({code}).") from None
