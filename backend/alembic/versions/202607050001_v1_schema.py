"""v1 schema

Revision ID: 202607050001
Revises:
Create Date: 2026-07-05
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "202607050001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "sync_task_log" in inspector.get_table_names():
        existing_columns = {column["name"] for column in inspector.get_columns("sync_task_log")}
        if "progress_total" not in existing_columns:
            op.add_column("sync_task_log", sa.Column("progress_total", sa.Integer(), nullable=False, server_default="0"))
        if "progress_done" not in existing_columns:
            op.add_column("sync_task_log", sa.Column("progress_done", sa.Integer(), nullable=False, server_default="0"))
        if "progress_message" not in existing_columns:
            op.add_column("sync_task_log", sa.Column("progress_message", sa.String(255)))

    op.create_table(
        "asset",
        sa.Column("symbol", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("market", sa.String(32), nullable=False),
        sa.Column("exchange", sa.String(32), nullable=False),
        sa.Column("industry", sa.String(128)),
        sa.Column("list_date", sa.Date()),
        sa.Column("status", sa.String(32), nullable=False, server_default="listed"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_asset_market", "asset", ["market"])

    op.create_table(
        "raw_snapshot",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("dataset", sa.String(128), nullable=False),
        sa.Column("symbol", sa.String(32)),
        sa.Column("period", sa.String(16)),
        sa.Column("trade_date", sa.Date()),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for col in ("source", "dataset", "symbol", "period", "trade_date", "content_hash"):
        op.create_index(f"ix_raw_snapshot_{col}", "raw_snapshot", [col])

    op.create_table(
        "market_bar",
        sa.Column("symbol", sa.String(32), primary_key=True),
        sa.Column("period", sa.String(16), primary_key=True),
        sa.Column("trade_date", sa.Date(), primary_key=True),
        sa.Column("adjust", sa.String(16), primary_key=True),
        sa.Column("open", sa.Numeric(18, 4), nullable=False),
        sa.Column("high", sa.Numeric(18, 4), nullable=False),
        sa.Column("low", sa.Numeric(18, 4), nullable=False),
        sa.Column("close", sa.Numeric(18, 4), nullable=False),
        sa.Column("pre_close", sa.Numeric(18, 4)),
        sa.Column("change_amount", sa.Numeric(18, 4)),
        sa.Column("pct_chg", sa.Numeric(18, 4)),
        sa.Column("volume", sa.Numeric(24, 4), nullable=False),
        sa.Column("amount", sa.Numeric(24, 4), nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("data_status", sa.String(32), nullable=False, server_default="normal"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "factor_value",
        sa.Column("symbol", sa.String(32), primary_key=True),
        sa.Column("period", sa.String(16), primary_key=True),
        sa.Column("trade_date", sa.Date(), primary_key=True),
        sa.Column("factor_set", sa.String(64), primary_key=True),
        sa.Column("factor_version", sa.String(32), primary_key=True),
        sa.Column("values_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "score_snapshot",
        sa.Column("symbol", sa.String(32), primary_key=True),
        sa.Column("period", sa.String(16), primary_key=True),
        sa.Column("trade_date", sa.Date(), primary_key=True),
        sa.Column("score_version", sa.String(32), primary_key=True),
        sa.Column("factor_set", sa.String(64), nullable=False),
        sa.Column("score_trend", sa.Numeric(18, 4)),
        sa.Column("score_momentum", sa.Numeric(18, 4)),
        sa.Column("score_liquidity", sa.Numeric(18, 4)),
        sa.Column("score_risk", sa.Numeric(18, 4)),
        sa.Column("total_score", sa.Numeric(18, 4)),
        sa.Column("rank_total", sa.Integer()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_score_snapshot_total_score", "score_snapshot", ["total_score"])
    op.create_index("ix_score_snapshot_rank_total", "score_snapshot", ["rank_total"])

    op.create_table(
        "strategy_signal",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("strategy", sa.String(64), nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("period", sa.String(16), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("signal", sa.String(32), nullable=False),
        sa.Column("weight", sa.Numeric(18, 6)),
        sa.Column("reason", sa.String(255)),
        sa.Column("score_version", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    for col in ("strategy", "symbol", "trade_date"):
        op.create_index(f"ix_strategy_signal_{col}", "strategy_signal", [col])

    op.create_table(
        "backtest_run",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("strategy", sa.String(64), nullable=False),
        sa.Column("period", sa.String(16), nullable=False),
        sa.Column("start_date", sa.Date()),
        sa.Column("end_date", sa.Date()),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("metrics_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_backtest_run_strategy", "backtest_run", ["strategy"])

    op.create_table(
        "backtest_equity",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("equity", sa.Numeric(24, 6), nullable=False),
        sa.Column("daily_return", sa.Numeric(18, 6)),
    )
    op.create_index("ix_backtest_equity_run_id", "backtest_equity", ["run_id"])
    op.create_index("ix_backtest_equity_trade_date", "backtest_equity", ["trade_date"])

    op.create_table(
        "backtest_position",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("weight", sa.Numeric(18, 6), nullable=False),
    )
    for col in ("run_id", "symbol", "trade_date"):
        op.create_index(f"ix_backtest_position_{col}", "backtest_position", [col])

    op.create_table(
        "job",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("type", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("progress_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("progress_done", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("progress_message", sa.String(255)),
        sa.Column("error_message", sa.Text()),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime()),
        sa.Column("finished_at", sa.DateTime()),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_job_type", "job", ["type"])
    op.create_index("ix_job_status", "job", ["status"])

    op.create_table(
        "job_event",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("level", sa.String(16), nullable=False),
        sa.Column("message", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_job_event_job_id", "job_event", ["job_id"])


def downgrade() -> None:
    for table in (
        "job_event",
        "job",
        "backtest_position",
        "backtest_equity",
        "backtest_run",
        "strategy_signal",
        "score_snapshot",
        "factor_value",
        "market_bar",
        "raw_snapshot",
        "asset",
    ):
        op.drop_table(table)
