"""Add the tickets for the IT desk."""

from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    """Make the change."""
    op.execute("""
        CREATE TABLE tickets (
            id uuid PRIMARY KEY,
            number bigint GENERATED ALWAYS AS IDENTITY UNIQUE, -- for people, who cannot say the id
            user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
            title text NOT NULL,
            description text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            closed_at timestamptz -- empty: the IT desk still has to do something
        )
    """)
    op.execute("CREATE INDEX tickets_user ON tickets (user_id)")
    op.execute("CREATE INDEX tickets_open ON tickets (number) WHERE closed_at IS NULL")
    op.execute("CREATE INDEX tickets_closed ON tickets (closed_at)")


def downgrade() -> None:
    """Undo the change. This deletes all tickets, and the questions that prepared one.

    The version before does not know such an answer, so it could not show the conversation.
    """
    op.execute("DELETE FROM exchanges WHERE answer->>'outcome' = 'proposed'")
    op.execute("DROP TABLE tickets")
