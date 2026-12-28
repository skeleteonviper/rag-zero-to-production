"""Alembic runs this file to connect to the database and apply the changes in "versions"."""

import logging

from alembic import context
from alembic.util import CommandError
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from handbook_assistant.database import connect
from handbook_assistant.errors import HandbookAssistantError
from handbook_assistant.settings import load_settings


def run_migrations() -> None:
    """Apply the changes. If one of them fails, none of them is kept."""
    settings = load_settings()
    # Connect the same way as the application, with the same settings and checks.
    engine = create_engine(
        "postgresql+psycopg://", creator=lambda: connect(settings), poolclass=NullPool
    )
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


# Show which changes are applied.
logging.basicConfig(format="%(message)s")
logging.getLogger("alembic").setLevel(logging.INFO)
logging.getLogger("alembic.util.messaging").setLevel(logging.CRITICAL)  # it repeats errors

try:
    run_migrations()
except HandbookAssistantError as error:
    # Alembic shows this kind of error as one clear line.
    raise CommandError(str(error)) from None
