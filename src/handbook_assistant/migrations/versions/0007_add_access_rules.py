"""Add who may read which documents."""

from alembic import op

revision = "0007"
down_revision = "0006"

# "managers/bands.md" belongs to the folder "managers", and "leave.md" to the main folder. The
# function folder_of in access.py must give the same.
FOLDER = "CASE WHEN name LIKE '%/%' THEN split_part(name, '/', 1) ELSE '.' END"


def upgrade() -> None:
    """Make the change. Everybody must sign in again, and nobody can read until there are rules."""
    # A copy of access.toml, so that the search can use the rules. No row: nobody may read.
    op.execute("""
        CREATE TABLE access_rules (
            folder text PRIMARY KEY,
            readers text[] NOT NULL -- names of groups, or "everyone"
        )
    """)
    # The database calculates it from the name, so nobody can forget it or get it wrong.
    op.execute(
        f"ALTER TABLE documents ADD COLUMN folder text NOT NULL GENERATED ALWAYS AS ({FOLDER})"
        " STORED"
    )
    # We never asked in which groups the people of the open sessions are.
    op.execute("DELETE FROM sessions")
    op.execute(
        "ALTER TABLE sessions"
        " ADD COLUMN groups text[] NOT NULL"  # as the login service said at the start
    )
    # From which folders the model got something for this answer. Nobody wrote that down for old
    # answers, so we name all folders. That is careful: such an answer needs all of the rights.
    op.execute("ALTER TABLE exchanges ADD COLUMN folders text[]")
    op.execute(
        "UPDATE exchanges SET folders ="
        " ARRAY(SELECT folder FROM documents UNION SELECT '.' ORDER BY 1)"
    )
    op.execute("ALTER TABLE exchanges ALTER COLUMN folders SET NOT NULL")


def downgrade() -> None:
    """Undo the change. After this, everybody who can sign in may read all documents again."""
    op.execute("ALTER TABLE exchanges DROP COLUMN folders")
    op.execute("ALTER TABLE sessions DROP COLUMN groups")
    op.execute("ALTER TABLE documents DROP COLUMN folder")
    op.execute("DROP TABLE access_rules")
