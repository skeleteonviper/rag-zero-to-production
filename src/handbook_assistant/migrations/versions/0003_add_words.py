"""Add the words of each piece, so that search also finds exact codes and names."""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    """Make the change."""
    # A "tsvector" is a list of the words in a text, in their basic form: "rules" becomes "rule".
    op.execute("ALTER TABLE chunks ADD COLUMN words tsvector")
    # Good enough to search at once. Without fingerprints, the next "handbook ingest" prepares
    # every document again, with the language in the settings and with codes such as "VPN-821".
    op.execute("UPDATE chunks SET words = to_tsvector('english', text)")
    op.execute("UPDATE documents SET fingerprint = ''")
    op.execute("ALTER TABLE chunks ALTER COLUMN words SET NOT NULL")
    # Like the index at the end of a book: for each word, it knows the pieces that have it.
    op.execute("CREATE INDEX chunks_words ON chunks USING gin (words)")


def downgrade() -> None:
    """Undo the change."""
    op.execute("ALTER TABLE chunks DROP COLUMN words")
