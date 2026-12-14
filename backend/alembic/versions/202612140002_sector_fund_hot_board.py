"""sector fund hot board snapshot

Revision ID: 202612140002
Revises: 202612140001
Create Date: 2026-12-14
"""

from alembic import op
import sqlalchemy as sa


revision = "202612140002"
down_revision = "202612140001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sector_fund_hot_board",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("session", sa.String(8), nullable=False, server_default="pm"),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("board_code", sa.String(32), nullable=False),
        sa.Column("board_name", sa.String(64), nullable=False),
        sa.Column("board_type", sa.String(16), nullable=False, server_default="concept"),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("captured_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("trade_date", "session", "rank", name="uq_sector_fund_hot_board_slot"),
    )
    op.create_index("ix_sector_fund_hot_board_trade_date", "sector_fund_hot_board", ["trade_date"])
    op.create_index("ix_sector_fund_hot_board_board_code", "sector_fund_hot_board", ["board_code"])


def downgrade() -> None:
    op.drop_table("sector_fund_hot_board")
