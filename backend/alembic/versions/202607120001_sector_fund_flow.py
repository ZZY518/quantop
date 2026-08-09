"""sector fund flow snapshots

Revision ID: 202607120001
Revises: 202607050001
Create Date: 2026-07-12
"""

from alembic import op
import sqlalchemy as sa


revision = "202607120001"
down_revision = "202607050001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sector_fund_flow_batch",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sector_type", sa.String(16), nullable=False),
        sa.Column("window", sa.String(16), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("captured_at", sa.DateTime(), nullable=False),
        sa.Column("source", sa.String(64), nullable=False, server_default="eastmoney"),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "sector_type", "window", "trade_date", "captured_at", name="uq_sector_fund_flow_batch_slot"
        ),
    )
    for column in ("sector_type", "window", "trade_date", "captured_at"):
        op.create_index(f"ix_sector_fund_flow_batch_{column}", "sector_fund_flow_batch", [column])

    op.create_table(
        "sector_fund_flow_item",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "batch_id",
            sa.Integer(),
            sa.ForeignKey("sector_fund_flow_batch.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("sector_code", sa.String(32), nullable=False),
        sa.Column("sector_name", sa.String(128), nullable=False),
        sa.Column("pct_change", sa.Numeric(18, 4)),
        sa.Column("main_net_inflow", sa.Numeric(24, 4)),
        sa.Column("main_net_ratio", sa.Numeric(18, 4)),
        sa.Column("top_stock_name", sa.String(128)),
        sa.Column("top_stock_code", sa.String(32)),
        sa.UniqueConstraint("batch_id", "sector_code", name="uq_sector_fund_flow_item_batch_sector"),
    )
    op.create_index("ix_sector_fund_flow_item_batch_id", "sector_fund_flow_item", ["batch_id"])
    op.create_index("ix_sector_fund_flow_item_sector_code", "sector_fund_flow_item", ["sector_code"])
    op.create_index("ix_sector_fund_flow_item_main_net_inflow", "sector_fund_flow_item", ["main_net_inflow"])

def downgrade() -> None:
    op.drop_table("sector_fund_flow_item")
    op.drop_table("sector_fund_flow_batch")
