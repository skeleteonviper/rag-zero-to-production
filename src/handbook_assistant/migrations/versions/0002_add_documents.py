"""Remember every document, so that only changed ones are prepared again."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    """Make the change."""
    op.execute(
        """
        CREATE TABLE documents (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            name text NOT NULL UNIQUE,      -- its path inside the handbook folder
            fingerprint text NOT NULL,      -- changes when the document changes
            embedding_model text NOT NULL   -- embeddings of different models cannot be compared
        )
        """
    )
    # We do not know which file an old piece came from. "handbook ingest" makes them again.
    op.execute("DELETE FROM chunks")
    # CASCADE: when a document goes, its pieces go with it. None can be forgotten.
    op.execute(
        """
        ALTER TABLE chunks
            ADD COLUMN document_id bigint NOT NULL REFERENCES documents ON DELETE CASCADE,
            DROP COLUMN embedding_model
        """
    )
    # Finds the pieces of a document quickly.
    op.execute("CREATE INDEX chunks_document_id ON chunks (document_id)")


def downgrade() -> None:
    """Undo the change. The stored pieces must be made again with "handbook ingest"."""
    op.execute("DELETE FROM chunks")
    op.execute(
        "ALTER TABLE chunks DROP COLUMN document_id, ADD COLUMN embedding_model text NOT NULL"
    )
    op.execute("DROP TABLE documents")
