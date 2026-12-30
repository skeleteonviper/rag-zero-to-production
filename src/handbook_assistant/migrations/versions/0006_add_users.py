"""Add users and their sessions, and give every conversation an owner."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    """Make the change. This deletes all earlier conversations, because nobody owns them."""
    op.execute("""
        CREATE TABLE users (
            id uuid PRIMARY KEY,
            issuer text NOT NULL, -- the login service that knows this person
            subject text NOT NULL, -- its own number for them, which never changes
            name text NOT NULL,
            email text NOT NULL, -- only to show it, never to find out who somebody is
            is_blocked boolean NOT NULL DEFAULT false,
            created_at timestamptz NOT NULL DEFAULT now(),
            last_login_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (issuer, subject)
        )
    """)
    op.execute("""
        CREATE TABLE sessions (
            token_hash bytea PRIMARY KEY, -- a fingerprint. Only the browser has the token itself
            user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
            may_edit boolean NOT NULL, -- as the login service said when the session started
            created_at timestamptz NOT NULL DEFAULT now(),
            last_used_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX sessions_user ON sessions (user_id)")
    # We cannot find out who asked these questions. Kept without an owner, they would stay for
    # ever, and nobody could read or delete them.
    op.execute("DELETE FROM conversations")
    op.execute(
        "ALTER TABLE conversations"
        " ADD COLUMN user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE"
    )
    op.execute("CREATE INDEX conversations_user ON conversations (user_id)")


def downgrade() -> None:
    """Undo the change. This deletes all users, and everybody could read every conversation."""
    op.execute("ALTER TABLE conversations DROP COLUMN user_id")
    op.execute("DROP TABLE sessions")
    op.execute("DROP TABLE users")
