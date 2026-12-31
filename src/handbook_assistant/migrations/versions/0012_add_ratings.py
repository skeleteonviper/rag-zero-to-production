"""Let people rate an answer. The rating is a part of the answer, and is deleted with it."""

from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    """Make the change."""
    # Our own "id" counts up. In an address, it would tell everybody how much the others ask. So an
    # answer gets a second name that says nothing. Earlier answers get one here too. For this, the
    # database writes the whole table again, and nobody can use it until that is done.
    op.execute("ALTER TABLE exchanges ADD COLUMN answer_id uuid NOT NULL DEFAULT gen_random_uuid()")
    op.execute("CREATE UNIQUE INDEX exchanges_answer ON exchanges (answer_id)")
    op.execute("""
        ALTER TABLE exchanges
            ADD COLUMN rated_at timestamptz,
            ADD COLUMN is_helpful boolean,
            ADD COLUMN rating_reason text NOT NULL DEFAULT '',
            ADD COLUMN rating_comment text NOT NULL DEFAULT '',
            ADD CHECK ((rated_at IS NULL) = (is_helpful IS NULL)),
            -- Only somebody who was not helped tells us more.
            ADD CHECK (is_helpful IS FALSE OR (rating_reason = '' AND rating_comment = '')),
            ADD CHECK (is_helpful IS NOT FALSE OR rating_reason IN
                ('wrong', 'incomplete', 'outdated', 'not_found', 'other'))
    """)
    op.execute("CREATE INDEX exchanges_rated ON exchanges (rated_at) WHERE rated_at IS NOT NULL")


def downgrade() -> None:
    """Undo the change. This deletes all ratings, and the answers stay."""
    op.execute("""
        ALTER TABLE exchanges
            DROP COLUMN answer_id,
            DROP COLUMN rated_at,
            DROP COLUMN is_helpful,
            DROP COLUMN rating_reason,
            DROP COLUMN rating_comment
    """)
