from __future__ import annotations

from datetime import datetime, timezone, timedelta
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.data_sources.eastmoney_hot_rank_client import EastmoneyHotRankClient
from app.core.constants import DEFAULT_ADJUST
from app.models.daily import DwdStockDaily
from app.models.stock import StockBasic
from app.services.factor_cache_service import (
    clear_derived_factor_analysis_cache,
    get_hot_rank_cache,
    set_hot_rank_cache,
)


def hot_rank(limit: int = 100, db: Session | None = None, refresh: bool = False) -> list[dict]:
    if not refresh:
        cached = get_hot_rank_cache(limit)
        if cached is not None:
            return cached

    if refresh:
        clear_derived_factor_analysis_cache()

    client = EastmoneyHotRankClient()
    fetched_at = datetime.now(timezone(timedelta(hours=8)))
    rows = client.get_hot_rank(limit=limit)
    try:
        remote_quotes = client.get_stock_quotes([row["symbol"] for row in rows])
    except Exception:
        remote_quotes = {}
    names: dict[str, str] = {}
    if db is not None:
        symbols = [row["symbol"] for row in rows]
        if symbols:
            stock_rows = db.execute(
                select(StockBasic.symbol, StockBasic.name).where(
                    (StockBasic.symbol.in_(symbols))
                    | (func.substr(StockBasic.symbol, 1, 6).in_([_plain_symbol(symbol) for symbol in symbols]))
                )
            ).all()
            for symbol, name in stock_rows:
                names[symbol] = name
                names[_plain_symbol(symbol)] = name
    quote_by_symbol = _load_latest_daily_quote_map(db, [row["symbol"] for row in rows]) if db is not None else {}
    result = [
        {
            **row,
            "name": names.get(row["symbol"])
            or names.get(_plain_symbol(row["symbol"]))
            or row["name"]
            or remote_quotes.get(row["symbol"], {}).get("name")
            or remote_quotes.get(_plain_symbol(row["symbol"]), {}).get("name")
            or "-",
            "has_local_stock": row["symbol"] in names
            or _plain_symbol(row["symbol"]) in names
            or row["symbol"] in quote_by_symbol,
            "latest_price": _first_not_none(
                quote_by_symbol.get(row["symbol"], {}).get("latest_price"),
                remote_quotes.get(row["symbol"], {}).get("latest_price"),
                remote_quotes.get(_plain_symbol(row["symbol"]), {}).get("latest_price"),
            ),
            "change_amount": _first_not_none(
                quote_by_symbol.get(row["symbol"], {}).get("change_amount"),
                remote_quotes.get(row["symbol"], {}).get("change_amount"),
                remote_quotes.get(_plain_symbol(row["symbol"]), {}).get("change_amount"),
            ),
            "pct_chg": _first_not_none(
                quote_by_symbol.get(row["symbol"], {}).get("pct_chg"),
                remote_quotes.get(row["symbol"], {}).get("pct_chg"),
                remote_quotes.get(_plain_symbol(row["symbol"]), {}).get("pct_chg"),
            ),
            "source": client.source,
            "fetched_at": fetched_at,
        }
        for row in rows
    ]
    return set_hot_rank_cache(limit, result)


def _plain_symbol(symbol: str) -> str:
    return str(symbol or "").split(".")[0].upper()


def _first_not_none(*values):
    for value in values:
        if value is not None:
            return value
    return None


def _load_latest_daily_quote_map(db: Session, symbols: list[str]) -> dict[str, dict]:
    if not symbols:
        return {}

    latest_subquery = (
        select(DwdStockDaily.symbol, func.max(DwdStockDaily.trade_date).label("trade_date"))
        .where(DwdStockDaily.symbol.in_(symbols), DwdStockDaily.adjust == DEFAULT_ADJUST)
        .group_by(DwdStockDaily.symbol)
        .subquery()
    )
    rows = db.execute(
        select(DwdStockDaily)
        .join(
            latest_subquery,
            (DwdStockDaily.symbol == latest_subquery.c.symbol)
            & (DwdStockDaily.trade_date == latest_subquery.c.trade_date),
        )
        .where(DwdStockDaily.adjust == DEFAULT_ADJUST)
    ).scalars().all()

    quote_map: dict[str, dict] = {}
    for row in rows:
        quote_map[row.symbol] = {
            "name": "",
            "latest_price": float(row.close) if row.close is not None else None,
            "change_amount": float(row.change_amount) if row.change_amount is not None else None,
            "pct_chg": float(row.pct_chg) if row.pct_chg is not None else None,
        }
    return quote_map
