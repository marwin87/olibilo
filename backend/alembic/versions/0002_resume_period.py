"""resume_period replaces the paused status

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-01 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "bill_templates", sa.Column("resume_period", sa.String(length=7), nullable=True)
    )
    # A paused bill is now an active bill that ended at its last paid month (or at its
    # start when nothing was paid), so no payments are generated after it.
    op.execute("""
        UPDATE bill_templates
        SET end_period = COALESCE(
                (SELECT MAX(p.period) FROM payment_instances p
                 WHERE p.bill_id = bill_templates.id
                   AND p.status = 'paid' AND p.hidden IS NULL),
                start_period,
                strftime('%Y-%m', created_at)
            ),
            status = 'active'
        WHERE status = 'paused'
        """)
    # What pausing hid was unpaid and system-made, so it can simply go.
    op.execute("DELETE FROM payment_instances WHERE hidden = 'paused'")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("bill_templates", "resume_period")
