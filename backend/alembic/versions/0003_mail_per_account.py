"""each account has its own mail server

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    for column in (
        sa.Column("smtp_host", sa.String(length=255), nullable=True),
        sa.Column("smtp_port", sa.Integer(), server_default="587", nullable=False),
        sa.Column("smtp_user", sa.String(length=255), nullable=True),
        sa.Column("smtp_from", sa.String(length=255), nullable=True),
        sa.Column("smtp_use_tls", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("smtp_password", sa.String(length=1024), nullable=True),
    ):
        op.add_column("users", column)


def downgrade() -> None:
    """Downgrade schema."""
    for name in ("host", "port", "user", "from", "use_tls", "password"):
        op.drop_column("users", f"smtp_{name}")
