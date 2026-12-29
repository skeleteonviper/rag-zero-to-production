"""Connect to PostgreSQL, the database, and explain in plain words when that fails."""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from handbook_assistant.errors import DatabaseError
from handbook_assistant.settings import Settings

CONNECT_TIMEOUT_SECONDS = 10


def connect(settings: Settings) -> psycopg.Connection:
    """Open a connection. The caller must close it."""
    try:
        return psycopg.connect(
            host=settings.database_host,
            port=settings.database_port,
            dbname=settings.database_name,
            user=settings.database_user,
            password=settings.database_password.get_secret_value(),
            sslmode=settings.database_sslmode,
            connect_timeout=CONNECT_TIMEOUT_SECONDS,
        )
    except psycopg.OperationalError:
        # Leave out the original message: it is long, technical and names the user.
        raise DatabaseError(
            f"Could not connect to the database at {settings.database_host}:"
            f"{settings.database_port}. Is it running (docker compose up --detach --wait)? "
            "If it is, check the DATABASE_ settings, such as DATABASE_PASSWORD."
        ) from None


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
