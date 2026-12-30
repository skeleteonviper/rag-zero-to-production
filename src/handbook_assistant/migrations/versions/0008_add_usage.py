"""Add how often each person has used the assistant, for the limits."""

from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    """Make the change."""
    # One row for each person and kind of use, and one for everybody together. It is used again and
    # again, so this table stays small.
    op.execute("""
        CREATE TABLE usage (
            user_id uuid REFERENCES users ON DELETE CASCADE, -- empty: everybody together
            kind text NOT NULL,
            used integer NOT NULL, -- since started_at
            started_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE NULLS NOT DISTINCT (user_id, kind) -- also only one row without a person
        )
    """)


def downgrade() -> None:
    """Undo the change."""
    op.execute("DROP TABLE usage")
