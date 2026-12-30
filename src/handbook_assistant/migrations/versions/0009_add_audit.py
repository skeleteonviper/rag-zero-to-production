"""Add a record of who did what, and when a conversation was last used."""

from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    """Make the change."""
    # No name and no question. The id has no link to the table "users" on purpose: the record stays
    # when an account is deleted, and then nobody can find out any more whose id it was.
    op.execute("""
        CREATE TABLE audit_events (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            happened_at timestamptz NOT NULL DEFAULT now(),
            user_id uuid, -- empty: a command, or the worker
            action text NOT NULL,
            about text[] NOT NULL -- such as the documents that this person has seen
        )
    """)
    op.execute("CREATE INDEX audit_events_time ON audit_events (happened_at)")
    op.execute("CREATE INDEX audit_events_user ON audit_events (user_id, id)")
    # Old conversations are deleted some time after the last question, not after the first one.
    op.execute(
        "ALTER TABLE conversations ADD COLUMN last_used_at timestamptz NOT NULL DEFAULT now()"
    )
    op.execute(
        "UPDATE conversations SET last_used_at = coalesce("
        " (SELECT max(created_at) FROM exchanges WHERE conversation_id = conversations.id),"
        " created_at)"
    )
    op.execute("CREATE INDEX conversations_last_used ON conversations (last_used_at)")


def downgrade() -> None:
    """Undo the change. This deletes the whole record of who did what."""
    op.execute("ALTER TABLE conversations DROP COLUMN last_used_at")
    op.execute("DROP TABLE audit_events")
