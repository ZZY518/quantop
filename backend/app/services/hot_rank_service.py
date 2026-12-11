from __future__ import annotations

from datetime import datetime, timezone, timedelta
from threading import Lock, Thread

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.data_sources.eastmoney_hot_rank_client import EastmoneyHotRankClient
from app.core.constants import DEFAULT_ADJUST
from app.models.domain import Asset, MarketBar
from app.services.factor_cache_service import (
    clear_derived_factor_analysis_cache,
    get_hot_rank_cache,
    hot_rank_cache_age,
    set_hot_rank_cache,
)


HOT_RANK_TTL_SECONDS = 60

_fetch_lock = Lock()
_refresh_flag_lock = Lock()
_refreshing = False


def hot_rank(limit: int = 100, db: Session | None = None, refresh: bool = False) -> list[dict]:
    if refresh:
        clear_derived_factor_analysis_cache()
        return _fetch_hot_rank(limit, db, force=True)

    cached = get_hot_rank_cache(limit)
    if cached is None:
        return _fetch_hot_rank(limit, db)

    age = hot_rank_cache_age(limit)
    if age is not None and age < HOT_RANK_TTL_SECONDS:
        return cached

    _refresh_in_background(limit)
    return cached


def _fetch_hot_rank(limit: int, db: Session | None, force: bool = False) -> list[dict]:
    with _fetch_lock:
        if not force:
            cached = get_hot_rank_cache(limit)
            age = hot_rank_cache_age(limit)
            if cached is not None and age is not None and age < HOT_RANK_TTL_SECONDS:
                return cached
        return _build_hot_rank(limit, db)


def _refresh_in_background(limit: int) -> None:
    global _refreshing
    with _refresh_flag_lock:
        if _refreshing:
            return
        _refreshing = True

    def run() -> None:
        global _refreshing
        from app.core.database import SessionLocal

        db = SessionLocal()
        try:
            _fetch_hot_rank(limit, db)
        except Exception:
            pass
        finally:
            db.close()
            with _refresh_flag_lock:
                _refreshing = False

    Thread(target=run, daemon=True, name="hot-rank-refresh").start()


def _build_hot_rank(limit: int, db: Session | None) -> list[dict]:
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
                select(Asset.symbol, Asset.name).where(
                    (Asset.symbol.in_(symbols))
                    | (func.substr(Asset.symbol, 1, 6).in_([_plain_symbol(symbol) for symbol in symbols]))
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
        select(MarketBar.symbol, func.max(MarketBar.trade_date).label("trade_date"))
        .where(MarketBar.symbol.in_(symbols), MarketBar.period == "1d", MarketBar.adjust == DEFAULT_ADJUST)
        .group_by(MarketBar.symbol)
        .subquery()
    )
    rows = db.execute(
        select(MarketBar)
        .join(
            latest_subquery,
            (MarketBar.symbol == latest_subquery.c.symbol)
            & (MarketBar.trade_date == latest_subquery.c.trade_date),
        )
        .where(MarketBar.period == "1d", MarketBar.adjust == DEFAULT_ADJUST)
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
