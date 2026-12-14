"""sector fund minute source column

Revision ID: 202612140003
Revises: 202612140002
Create Date: 2026-12-14
"""

from alembic import op
import sqlalchemy as sa


revision = "202612140003"
down_revision = "202612140002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sector_fund_minute",
        sa.Column("source", sa.String(16), nullable=False, server_default="tencent"),
    )


def downgrade() -> None:
    op.drop_column("sector_fund_minute", "source")
