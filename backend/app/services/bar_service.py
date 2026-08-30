from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import MarketBar
from app.core.constants import DEFAULT_ADJUST

DERIVED_PERIODS = ("1w", "1m")


class BarService:
    def __init__(self, db: Session, source: str):
        self.db = db
        self.source = source

    def aggregate_for_symbols(
        self,
        symbols: list[str],
        period: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int:
        total = 0
        for symbol in symbols:
            total += self.aggregate_symbol(symbol, period, start_date=start_date, end_date=end_date)
        return total

    def read_symbol_1d(self, symbol: str, start_date: date | None = None, end_date: date | None = None) -> list[dict]:
        query = (
            select(MarketBar)
            .where(MarketBar.symbol == symbol, MarketBar.period == "1d", MarketBar.adjust == DEFAULT_ADJUST)
            .order_by(MarketBar.trade_date)
        )
        if start_date:
            query = query.where(MarketBar.trade_date >= start_date)
        if end_date:
            query = query.where(MarketBar.trade_date <= end_date)

        return [self._bar_to_full_dict(row) for row in self.db.execute(query).scalars()]

    def aggregate_symbol(
        self,
        symbol: str,
        period: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> int:
        source_rows = self.read_symbol_1d(symbol, start_date=start_date, end_date=end_date)
        rows = self._aggregate_rows(source_rows, period)
        for row in rows:
            self.db.merge(MarketBar(**row, period=period, source=self.source))
        return len(rows)

    def _aggregate_rows(self, rows: list[dict], period: str) -> list[dict]:
        if not rows:
            return []
        rule = {"1w": "W-FRI", "1m": "ME"}[period]
        df = pd.DataFrame(rows).sort_values("trade_date")
        df["trade_date"] = pd.to_datetime(df["trade_date"])
        records = []
        for _key, group in df.groupby(pd.Grouper(key="trade_date", freq=rule)):
            if group.empty:
                continue
            first = group.iloc[0]
            last = group.iloc[-1]
            pre_close = first.get("pre_close")
            close = last["close"]
            change_amount = None if pd.isna(pre_close) else close - pre_close
            pct_chg = None if not pre_close else change_amount / pre_close * 100
            records.append(
                {
                    "symbol": last["symbol"],
                    "trade_date": last["trade_date"].date(),
                    "open": first["open"],
                    "high": group["high"].max(),
                    "low": group["low"].min(),
                    "close": close,
                    "pre_close": pre_close,
                    "change_amount": change_amount,
                    "pct_chg": pct_chg,
                    "volume": group["volume"].sum(),
                    "amount": group["amount"].sum(),
                    "adjust": last.get("adjust", DEFAULT_ADJUST),
                    "data_status": "normal",
                }
            )
        return records

    def _bar_to_full_dict(self, row: MarketBar) -> dict:
        return {
            column.name: getattr(row, column.name)
            for column in MarketBar.__table__.columns
            if column.name not in {"created_at", "updated_at", "source", "period"}
        }
