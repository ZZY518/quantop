from datetime import datetime
from pathlib import Path
import sys

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from app.core.database import SessionLocal  # noqa: E402
from app.models.bar import DwdStockBar  # noqa: E402
from app.models.daily import DwdStockDaily  # noqa: E402
from app.models.stock import StockBasic  # noqa: E402
from app.models.v1 import Asset, MarketBar  # noqa: E402


def main() -> None:
    db = SessionLocal()
    try:
        assets = migrate_assets(db)
        bars = migrate_bars(db)
        db.commit()
        print(f"legacy data migrated: assets={assets}, market_bars={bars}")
    finally:
        db.close()


def migrate_assets(db) -> int:
    count = 0
    for row in db.scalars(select(StockBasic)).all():
        existing = db.get(Asset, row.symbol)
        if existing is None:
            existing = Asset(symbol=row.symbol, created_at=datetime.utcnow(), updated_at=datetime.utcnow())
            db.add(existing)
        existing.name = row.name
        existing.market = row.market
        existing.exchange = row.exchange
        existing.industry = row.industry
        existing.list_date = row.list_date
        existing.status = row.status
        existing.updated_at = datetime.utcnow()
        count += 1
    return count


def migrate_bars(db) -> int:
    count = 0
    sources = db.scalars(select(DwdStockBar)).all()
    if not sources:
        sources = db.scalars(select(DwdStockDaily)).all()
    for row in sources:
        period = getattr(row, "period", "1d") or "1d"
        adjust = getattr(row, "adjust", "qfq") or "qfq"
        key = {"symbol": row.symbol, "period": period, "trade_date": row.trade_date, "adjust": adjust}
        existing = db.get(MarketBar, key)
        if existing is None:
            existing = MarketBar(**key, created_at=datetime.utcnow(), updated_at=datetime.utcnow())
            db.add(existing)
        existing.open = row.open
        existing.high = row.high
        existing.low = row.low
        existing.close = row.close
        existing.pre_close = row.pre_close
        existing.change_amount = row.change_amount
        existing.pct_chg = row.pct_chg
        existing.volume = row.volume
        existing.amount = row.amount
        existing.source = row.source
        existing.data_status = getattr(row, "data_status", "normal") or "normal"
        existing.updated_at = datetime.utcnow()
        count += 1
    return count


if __name__ == "__main__":
    main()
