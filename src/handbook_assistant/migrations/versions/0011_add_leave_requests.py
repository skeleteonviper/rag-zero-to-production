"""Add the requests for leave, which a manager approves or declines."""

from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    """Make the change."""
    # The program checks all of this too. But a rule in the database also stops a mistake in the
    # program, and somebody who changes a row by hand.
    op.execute("""
        CREATE TABLE leave_requests (
            id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
            first_day date NOT NULL,
            last_day date NOT NULL CHECK (last_day >= first_day),
            state text NOT NULL DEFAULT 'waiting'
                CHECK (state IN ('waiting', 'approved', 'declined', 'withdrawn')),
            created_at timestamptz NOT NULL DEFAULT now(),
            decided_at timestamptz CHECK ((decided_at IS NOT NULL) = (state IN ('approved', 'declined'))),
            -- Empty when the account of the manager is deleted. Nobody decides about themselves.
            decided_by uuid REFERENCES users ON DELETE SET NULL CHECK (decided_by <> user_id),
            reason text NOT NULL DEFAULT '' CHECK ((reason <> '') = (state = 'declined'))
        )
    """)  # noqa: E501 - SQL is easier to read with one rule in one line
    op.execute("CREATE INDEX leave_requests_user ON leave_requests (user_id)")
    op.execute("CREATE INDEX leave_requests_manager ON leave_requests (decided_by)")
    op.execute(
        "CREATE INDEX leave_requests_waiting ON leave_requests (created_at) WHERE state = 'waiting'"
    )
    op.execute("CREATE INDEX leave_requests_age ON leave_requests (last_day)")


def downgrade() -> None:
    """Undo the change. This deletes all requests, and the questions that prepared one.

    The version before does not know such an answer, so it could not show the conversation.
    """
    op.execute("DELETE FROM exchanges WHERE answer->>'leave' IS NOT NULL")
    op.execute("DROP TABLE leave_requests")
