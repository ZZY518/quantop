"""sector fund minute data (tencent board fund flow)

Revision ID: 202612140001
Revises: 202607120001
Create Date: 2026-12-14
"""

from alembic import op
import sqlalchemy as sa


revision = "202612140001"
down_revision = "202607120001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sector_fund_board",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("board_code", sa.String(32), nullable=False),
        sa.Column("board_name", sa.String(64), nullable=False),
        sa.Column("board_type", sa.String(16), nullable=False),
        sa.Column("source", sa.String(32), nullable=False, server_default="tencent"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("board_code", name="uq_sector_fund_board_code"),
    )
    op.create_index("ix_sector_fund_board_board_code", "sector_fund_board", ["board_code"])
    op.create_index("ix_sector_fund_board_board_type", "sector_fund_board", ["board_type"])

    op.create_table(
        "sector_fund_minute",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("board_code", sa.String(32), nullable=False),
        sa.Column("board_name", sa.String(64), nullable=False),
        sa.Column("board_type", sa.String(16), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("minute", sa.Time(), nullable=False),
        sa.Column("price", sa.Numeric(18, 4)),
        sa.Column("pct_change", sa.Numeric(12, 4)),
        sa.Column("main_net", sa.Numeric(24, 4)),
        sa.Column("super_net", sa.Numeric(24, 4)),
        sa.Column("big_net", sa.Numeric(24, 4)),
        sa.Column("normal_net", sa.Numeric(24, 4)),
        sa.Column("small_net", sa.Numeric(24, 4)),
        sa.Column("main_in", sa.Numeric(24, 4)),
        sa.Column("main_out", sa.Numeric(24, 4)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("board_code", "trade_date", "minute", name="uq_sector_fund_minute_slot"),
    )
    op.create_index("ix_sector_fund_minute_board_code", "sector_fund_minute", ["board_code"])
    op.create_index("ix_sector_fund_minute_board_type", "sector_fund_minute", ["board_type"])
    op.create_index("ix_sector_fund_minute_trade_date", "sector_fund_minute", ["trade_date"])


def downgrade() -> None:
    op.drop_table("sector_fund_minute")
    op.drop_table("sector_fund_board")
