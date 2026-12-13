from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import DEFAULT_ADJUST
from app.models.domain import Asset, MarketBar


def list_new_highs(
    db: Session,
    days: int = 20,
    basis: str = "close",
    limit: int = 50,
    min_amount: float = 0.0,
    sort: str = "amount",
) -> dict:
    """筛出「创 N 日新高」的股票。

    basis="close"：最新收盘价高于前 N 个交易日的最高收盘价（口径更严，自媒体常用）
    basis="high" ：最新最高价突破前 N 个交易日的最高价（盘中破前高也算）
    """
    if basis not in {"close", "high"}:
        raise ValueError("basis must be close or high")
    days = max(2, min(250, int(days)))
    latest = db.scalar(
        select(func.max(MarketBar.trade_date)).where(
            MarketBar.period == "1d",
            MarketBar.adjust == DEFAULT_ADJUST,
        )
    )
    if latest is None:
        return _empty(days, basis)

    window_start = latest - timedelta(days=days * 2 + 20)
    rows = db.execute(
        select(
            MarketBar.symbol,
            MarketBar.trade_date,
            MarketBar.close,
            MarketBar.high,
            MarketBar.amount,
            MarketBar.pct_chg,
        )
        .where(
            MarketBar.period == "1d",
            MarketBar.adjust == DEFAULT_ADJUST,
            MarketBar.trade_date >= window_start,
        )
        .order_by(MarketBar.symbol, MarketBar.trade_date)
    ).all()

    bars_by_symbol: dict[str, list[tuple]] = {}
    for symbol, trade_date, close, high, amount, pct_chg in rows:
        bars_by_symbol.setdefault(symbol, []).append((trade_date, close, high, amount, pct_chg))

    hits: list[dict] = []
    for symbol, bars in bars_by_symbol.items():
        if len(bars) < days + 1:
            continue
        # 只用最新交易日还在交易的标的，避免停牌股混进来
        if bars[-1][0] != latest:
            continue
        window = bars[-days - 1 : -1]
        ref_values = [float(bar[1] if basis == "close" else bar[2]) for bar in window if bar[1] is not None]
        if len(ref_values) < days:
            continue
        ref = max(ref_values)
        ref_date = window[ref_values.index(ref)][0]
        last_date, close, high, amount, pct_chg = bars[-1]
        if close is None:
            continue
        current = float(close if basis == "close" else (high if high is not None else close))
        if current <= ref:
            continue
        amount_value = float(amount) if amount is not None else 0.0
        if amount_value < min_amount:
            continue
        hits.append(
            {
                "symbol": symbol,
                "close": round(float(close), 2),
                "high": round(float(high), 2) if high is not None else None,
                "pct_chg": round(float(pct_chg), 2) if pct_chg is not None else None,
                "amount": amount_value,
                "prev_high": round(ref, 2),
                "prev_high_date": ref_date.isoformat(),
                "break_pct": round((current / ref - 1) * 100, 2) if ref else None,
            }
        )

    if hits:
        names = dict(
            db.execute(select(Asset.symbol, Asset.name).where(Asset.symbol.in_([hit["symbol"] for hit in hits]))).all()
        )
        for hit in hits:
            hit["name"] = names.get(hit["symbol"]) or hit["symbol"]

    sorters = {
        "amount": lambda item: item["amount"],
        "pct": lambda item: item.get("pct_chg") or -999,
        "break": lambda item: item.get("break_pct") or -999,
    }
    hits.sort(key=sorters.get(sort, sorters["amount"]), reverse=True)
    limited = hits[: max(1, min(200, limit))]
    return {
        "as_of": latest.isoformat(),
        "days": days,
        "basis": basis,
        "sort": sort,
        "universe": len(bars_by_symbol),
        "count": len(hits),
        "hits": limited,
    }


def resolve_rank_items(db: Session, raw_items: list) -> list[dict]:
    """把用户手工输入的代码补全成榜单行：名称从 asset，涨幅优先实时行情、其次日线。"""
    from app.data_sources.sina_cn_quote_client import SinaCnQuoteClient

    symbols: list[str] = []
    provided: dict[str, dict] = {}
    for item in raw_items:
        if isinstance(item, str):
            symbol = item.strip().upper()
            provided[symbol] = {}
        elif isinstance(item, dict):
            symbol = str(item.get("symbol") or "").strip().upper()
            if symbol:
                provided[symbol] = item
        else:
            continue
        if symbol and symbol not in symbols:
            symbols.append(symbol)

    if not symbols:
        return []

    names = dict(db.execute(select(Asset.symbol, Asset.name).where(Asset.symbol.in_(symbols))).all())
    try:
        quotes = SinaCnQuoteClient().get_quotes(symbols)
    except Exception:
        quotes = {}

    result: list[dict] = []
    for symbol in symbols:
        quote = quotes.get(symbol) or {}
        pct = provided[symbol].get("pct")
        if pct is None:
            pct = quote.get("pct_chg")
        if pct is None:
            row = db.execute(
                select(MarketBar.pct_chg, MarketBar.close)
                .where(MarketBar.symbol == symbol, MarketBar.period == "1d")
                .order_by(MarketBar.trade_date.desc())
                .limit(1)
            ).first()
            if row is not None:
                pct = float(row[0]) if row[0] is not None else None
        name = quote.get("name") or provided[symbol].get("name") or names.get(symbol) or symbol
        result.append(
            {
                "symbol": symbol,
                "name": str(name),
                "pct": round(float(pct), 2) if pct is not None else 0.0,
                "close": round(float(quote["price"]), 2) if quote.get("price") else provided[symbol].get("close"),
            }
        )
    return result


def resolve_buy_date(db: Session, symbol: str, trading_days_back: int = 60) -> date | None:
    """给视频任务挑一个起点：往前 N 个交易日那根 K 线的日期。"""
    bars = db.execute(
        select(MarketBar.trade_date)
        .where(
            MarketBar.symbol == symbol,
            MarketBar.period == "1d",
            MarketBar.adjust == DEFAULT_ADJUST,
        )
        .order_by(MarketBar.trade_date)
    ).scalars().all()
    if not bars:
        return None
    index = max(0, len(bars) - 1 - max(0, int(trading_days_back)))
    return bars[index]


def _empty(days: int, basis: str) -> dict:
    return {"as_of": None, "days": days, "basis": basis, "universe": 0, "count": 0, "hits": []}
