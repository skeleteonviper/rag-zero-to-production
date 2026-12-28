"""Create the table for the pieces of the handbook."""

from alembic import op

revision = "0001"
down_revision = None  # this is the first change


def upgrade() -> None:
    """Make the change."""
    # pgvector adds the "vector" type, for embeddings.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # "vector" without a length accepts every embedding model: ours makes 768 numbers, and
    # others make 1,024 or more.
    op.execute(
        """
        CREATE TABLE chunks (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            source text NOT NULL,          -- where the text came from, for the citation
            text text NOT NULL,
            embedding vector NOT NULL,
            embedding_model text NOT NULL  -- embeddings of different models cannot be compared
        )
        """
    )


def downgrade() -> None:
    """Undo the change."""
    # We leave the extension, because something else in this database may use it.
    op.execute("DROP TABLE chunks")
