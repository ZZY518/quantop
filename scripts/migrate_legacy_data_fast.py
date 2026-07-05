from pathlib import Path
import sys

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from app.core.database import engine  # noqa: E402


def main() -> None:
    with engine.begin() as conn:
        assets = conn.execute(
            text(
                """
                INSERT OR REPLACE INTO asset (
                    symbol, name, market, exchange, industry, list_date, status, created_at, updated_at
                )
                SELECT
                    symbol, name, market, exchange, industry, list_date, status,
                    COALESCE(created_at, CURRENT_TIMESTAMP),
                    CURRENT_TIMESTAMP
                FROM stock_basic
                """
            )
        ).rowcount

        source_table = "dwd_stock_bar" if _count(conn, "dwd_stock_bar") else "dwd_stock_daily"
        period_expr = "period" if source_table == "dwd_stock_bar" else "'1d'"
        bars = conn.execute(
            text(
                f"""
                INSERT OR REPLACE INTO market_bar (
                    symbol, period, trade_date, adjust,
                    open, high, low, close, pre_close, change_amount, pct_chg,
                    volume, amount, source, data_status, created_at, updated_at
                )
                SELECT
                    symbol,
                    {period_expr},
                    trade_date,
                    COALESCE(NULLIF(adjust, ''), 'qfq'),
                    open, high, low, close, pre_close, change_amount, pct_chg,
                    volume, amount, source,
                    COALESCE(NULLIF(data_status, ''), 'normal'),
                    COALESCE(created_at, CURRENT_TIMESTAMP),
                    CURRENT_TIMESTAMP
                FROM {source_table}
                """
            )
        ).rowcount

    print(f"legacy data migrated: assets={assets}, market_bars={bars}, source={source_table}")


def _count(conn, table: str) -> int:
    return int(conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() or 0)


if __name__ == "__main__":
    main()
