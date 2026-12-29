"""Add conversations, so that people can ask follow-up questions."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    """Make the change."""
    # We keep the time from the start, because nobody can find it out later. Old conversations
    # will be deleted by it.
    op.execute("""
        CREATE TABLE conversations (
            id uuid PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    # An exchange is one question and its answer.
    op.execute("""
        CREATE TABLE exchanges (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            conversation_id uuid NOT NULL REFERENCES conversations ON DELETE CASCADE,
            question text NOT NULL, -- as the person typed it
            understood_as text NOT NULL, -- completed with the help of the conversation
            answer json NOT NULL, -- with the pages as they were at that time
            created_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX exchanges_conversation ON exchanges (conversation_id, id)")


def downgrade() -> None:
    """Undo the change. This deletes all conversations."""
    op.execute("DROP TABLE exchanges")
    op.execute("DROP TABLE conversations")
