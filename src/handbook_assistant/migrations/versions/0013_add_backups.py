"""Remember when a backup was made and tested, so that somebody notices when there is none."""

from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    """Make the change."""
    # One short line a day. So nobody has to delete old ones.
    op.execute("CREATE TABLE backups (made_at timestamptz PRIMARY KEY DEFAULT now())")


def downgrade() -> None:
    """Undo the change. The backups themselves stay."""
    op.execute("DROP TABLE backups")
