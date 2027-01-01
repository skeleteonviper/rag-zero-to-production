"""When was the last backup? deploy/database/backup.sh writes it down after each one that works."""

from datetime import datetime

from psycopg_pool import ConnectionPool

from handbook_assistant.database import borrow_connection
from handbook_assistant.settings import Settings


def find_last_backup(pool: ConnectionPool, settings: Settings) -> datetime | None:
    """Return the time of the last backup that was made and tested, or nothing."""
    with borrow_connection(pool, settings) as connection, connection.transaction():
        row = connection.execute("SELECT max(made_at) FROM backups").fetchone()
    return row[0] if row else None
