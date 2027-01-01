"""What makes it possible to go back to the version before, without losing anything.

The program of the version before must work with the tables of the new one. So a change of the
database only adds something. What is no longer needed is removed one version later, when nobody
goes back to a program that uses it.
"""

import re
from io import StringIO

import psycopg
import pytest
from alembic import command
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from alembic.util import CommandError

from database_support import alembic_config

# These came before the first release, so nobody can go back to a program without them.
BEFORE_RELEASES = "0012"

# Changes that are right although they do more than add something, with the reason. For example:
# "0015": "removes the column users.city, which the program has not used since 0.25.0"
CHECKED_BY_HAND: dict[str, str] = {}

# We list what is harmless, not what is dangerous. So nothing is forgotten.
HARMLESS = re.compile(r"(CREATE TABLE|CREATE INDEX|DROP INDEX|COMMENT ON) ", re.IGNORECASE)
NEW_COLUMNS = re.compile(r"ALTER TABLE \S+ (ADD .*)", re.IGNORECASE)
# Without this, a new row could stop the older program from deleting what it points to.
GOES_TOO = r"ON DELETE (CASCADE|SET NULL)"
POINTS_WITHOUT = re.compile(rf"REFERENCES (?![^,]*{GOES_TOO})", re.IGNORECASE)
# One new column: a name and a type. It may be empty, or has a value for the rows of an old program.
NEW_COLUMN = re.compile(
    r"ADD (COLUMN )?(IF NOT EXISTS )?"
    r"(?!(CONSTRAINT|CHECK|UNIQUE|PRIMARY|FOREIGN|EXCLUDE)\b)"
    r"(?!.*\b(UNIQUE|PRIMARY KEY|CHECK)\b)"
    r"(?!(?!.*\bDEFAULT\b).*\bNOT NULL\b)"
    r"\S+ \S.*",
    re.IGNORECASE,
)


def only_adds(statement: str) -> bool:
    """Say if a program that does not know this change would not notice it."""
    text = " ".join(re.sub(r"--.*", "", statement).split()).rstrip("; ")
    if POINTS_WITHOUT.search(text):
        return False
    if columns := NEW_COLUMNS.fullmatch(text):
        # A comma inside of brackets, as in numeric(10, 2), does not start the next column.
        parts = re.split(r",\s*(?![^()]*\))", columns[1])
        return all(NEW_COLUMN.fullmatch(part) for part in parts)
    return not text or bool(HARMLESS.match(text))


def statements(revision: str) -> list[str]:
    """Return the SQL of this change, without running it."""
    written = StringIO()
    script = ScriptDirectory.from_config(alembic_config()).get_revision(revision)
    migration = MigrationContext.configure(
        dialect_name="postgresql", opts={"as_sql": True, "output_buffer": written}
    )
    with Operations.context(migration):
        script.module.upgrade()
    return written.getvalue().split(";")


def test_changes_of_the_database_only_add_something() -> None:
    for script in ScriptDirectory.from_config(alembic_config()).walk_revisions():
        if script.revision > BEFORE_RELEASES and script.revision not in CHECKED_BY_HAND:
            for statement in statements(script.revision):
                assert only_adds(statement), f"{script.revision}: {statement} See CONTRIBUTING.md"


def test_we_can_read_the_sql_of_a_change() -> None:
    """Otherwise the test above would be content with an empty text."""
    found = " ".join(statements(BEFORE_RELEASES))
    assert re.search(r"\b(CREATE|ALTER) ", found)


@pytest.mark.parametrize(
    "change",
    [
        "CREATE TABLE later (id int NOT NULL, name text UNIQUE)",
        "CREATE INDEX ON users (name)",
        "DROP INDEX old_index",  # only makes something slower
        "ALTER TABLE users ADD COLUMN city text",
        "ALTER TABLE users ADD price numeric(10, 2), ADD COLUMN city text",
        "ALTER TABLE users ADD COLUMN visits int NOT NULL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN city text -- it is never NOT NULL, or UNIQUE",
        "CREATE TABLE later (id int, by uuid REFERENCES users ON DELETE CASCADE)",
        "ALTER TABLE users\n    ADD COLUMN visits int DEFAULT 0 NOT NULL -- how often\n",
    ],
)
def test_what_an_older_program_does_not_notice(change: str) -> None:
    assert only_adds(change)


@pytest.mark.parametrize(
    "change",
    [
        "drop table users",
        "ALTER TABLE users DROP COLUMN name",
        "ALTER TABLE users DROP name",
        "ALTER TABLE users ADD city text, DROP name",
        "ALTER TABLE users RENAME COLUMN name TO full_name",
        "ALTER TABLE users ALTER COLUMN name SET NOT NULL",
        "ALTER TABLE users ALTER name TYPE int",
        "ALTER TABLE users ADD COLUMN city text NOT NULL",
        "ALTER TABLE users ADD COLUMN price numeric(10, 2) NOT NULL",
        "ALTER TABLE users ADD visits int NOT NULL DEFAULT 0, ADD city text NOT NULL",
        "ALTER TABLE users ADD CHECK (name <> '')",
        "ALTER TABLE users ADD CONSTRAINT one UNIQUE (name)",
        "ALTER TABLE users ADD CONSTRAINT one EXCLUDE (name WITH =)",
        "ALTER TABLE users ADD COLUMN city text UNIQUE",
        "CREATE TABLE later (id int, by uuid REFERENCES users, city text)",
        "ALTER TABLE tickets ADD COLUMN other uuid REFERENCES users (id)",
        "CREATE UNIQUE INDEX ON users (name)",
        "UPDATE users SET name = ''",
    ],
)
def test_what_an_older_program_would_notice(change: str) -> None:
    assert not only_adds(change)


@pytest.mark.database
def test_an_older_program_leaves_newer_tables_alone(
    connection: psycopg.Connection, caplog: pytest.LogCaptureFixture
) -> None:
    connection.execute("UPDATE alembic_version SET version_num = '9999'")
    connection.commit()
    command.upgrade(alembic_config(), "head")
    assert "The database is newer than this program" in caplog.text
    assert connection.execute("SELECT version_num FROM alembic_version").fetchall() == [("9999",)]


@pytest.mark.database
@pytest.mark.parametrize("stored", [["0000"], ["9999_trial"], ["0012", "9999"]])
def test_an_unknown_change_that_is_not_newer_is_an_error(
    connection: psycopg.Connection, stored: list[str]
) -> None:
    """Somebody has tried code that never became a release. Nobody knows what is in these tables."""
    connection.execute("DELETE FROM alembic_version")
    for one in stored:
        connection.execute("INSERT INTO alembic_version VALUES (%s)", [one])
    connection.commit()
    with pytest.raises(CommandError, match=stored[-1]):
        command.upgrade(alembic_config(), "head")
