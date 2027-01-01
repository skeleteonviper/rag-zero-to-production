"""Alembic runs this file to connect to the database and apply the changes in "versions"."""

import logging
import re

from alembic import context
from alembic.util import CommandError
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from handbook_assistant.database import connect
from handbook_assistant.errors import HandbookAssistantError
from handbook_assistant.settings import load_settings

logger = logging.getLogger("alembic.runtime.migration")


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
            if newer := _newer_changes():
                # Somebody went back to the version before this one. Our changes only ever add
                # something, so this program works with the newer tables too.
                logger.info(
                    "The database is newer than this program: it does not know the change %s. "
                    "Nothing was changed.",
                    ", ".join(newer),
                )
                return
            context.run_migrations()


def _newer_changes() -> list[str]:
    """Return the last changes in the database, if they are newer than this program.

    Their numbers count up. So a number that we do not know, but that is not higher than ours, is no
    newer version: it comes from code that never became a release. Then Alembic stops with an error.
    """
    known = {script.revision for script in context.script.walk_revisions()}
    stored = context.get_context().get_current_heads()
    are_newer = all(re.fullmatch(r"\d{4}", one) and one > max(known) for one in stored)
    return list(stored) if are_newer else []


# Show which changes are applied.
logging.basicConfig(format="%(message)s")
logging.getLogger("alembic").setLevel(logging.INFO)
logging.getLogger("alembic.util.messaging").setLevel(logging.CRITICAL)  # it repeats errors

try:
    run_migrations()
except HandbookAssistantError as error:
    # Alembic shows this kind of error as one clear line.
    raise CommandError(str(error)) from None
