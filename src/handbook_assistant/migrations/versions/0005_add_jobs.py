"""Add jobs, so that documents can be prepared in the background."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    """Make the change."""
    # One row for each document that still needs work. When the work is done, the row goes.
    op.execute("""
        CREATE TABLE jobs (
            document text PRIMARY KEY, -- its name in the handbook folder
            status text NOT NULL CHECK (status IN ('waiting', 'running', 'failed')),
            is_removal boolean NOT NULL, -- somebody deleted the document
            attempts integer NOT NULL DEFAULT 0,
            next_attempt timestamptz NOT NULL DEFAULT now(),
            done integer NOT NULL DEFAULT 0, -- how many pieces are prepared
            total integer NOT NULL DEFAULT 0, -- of how many. 0 means that we do not know yet
            problem text NOT NULL DEFAULT '' -- for the person who uploaded it
        )
    """)


def downgrade() -> None:
    """Undo the change."""
    op.execute("DROP TABLE jobs")
