from __future__ import annotations

from datetime import timedelta
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import DEFAULT_ADJUST
from app.core.datasources import chain_for
from app.core.us_sectors import US_SECTORS
from app.data_sources.nasdaq_quote_client import NasdaqExtendedClient, session_market
from app.data_sources.sina_us_quote_client import SinaUsQuoteClient
from app.models.domain import MarketBar

# 20 个交易日大约 30 个自然日，多取一些以覆盖假期。
LOOKBACK_DAYS = 45


def list_us_sectors(db: Session) -> list[dict]:
    symbols = [item["symbol"] for item in US_SECTORS]
    latest_date = db.scalar(
        select(func.max(MarketBar.trade_date)).where(
            MarketBar.symbol.in_(symbols),
            MarketBar.period == "1d",
            MarketBar.adjust == DEFAULT_ADJUST,
        )
    )
    if latest_date is None:
        return [_empty_row(item) for item in US_SECTORS]

    rows = db.scalars(
        select(MarketBar)
        .where(
            MarketBar.symbol.in_(symbols),
            MarketBar.period == "1d",
            MarketBar.adjust == DEFAULT_ADJUST,
            MarketBar.trade_date >= latest_date - timedelta(days=LOOKBACK_DAYS),
        )
        .order_by(MarketBar.symbol, MarketBar.trade_date)
    ).all()

    bars_by_symbol: dict[str, list[MarketBar]] = {}
    for row in rows:
        bars_by_symbol.setdefault(row.symbol, []).append(row)

    result = [_build_row(item, bars_by_symbol.get(item["symbol"], [])) for item in US_SECTORS]

    tracked_returns = [row["return_20d"] for row in result if row["return_20d"] is not None]
    baseline = median(tracked_returns) if tracked_returns else None
    for row in result:
        if row["return_20d"] is not None and baseline is not None:
            row["relative_20d"] = round(row["return_20d"] - baseline, 4)
        else:
            row["relative_20d"] = None

    # 日线之外的「最新价/涨跌幅」用实时行情覆盖，5日/20日/相对强度仍来自日线
    _apply_live_quotes(result)

    ranked = sorted(
        (row for row in result if _display_pct(row) is not None),
        key=_display_pct,
        reverse=True,
    )
    for index, row in enumerate(ranked, start=1):
        row["rank"] = index
    return result


def _apply_live_quotes(rows: list[dict]) -> None:
    symbols = [item["symbol"] for item in US_SECTORS]
    chain = chain_for("us_extended")
    market = session_market()

    # 盘前/盘后优先用纳斯达克官方接口（只有它稳定给出扩展时段价），失败再退回新浪。
    # 它的冷启动要几秒，所以缓存没热时先让新浪顶着，同时后台去抓，下次进来就是纳斯达克的数据。
    if market and "nasdaq" in chain:
        client = NasdaqExtendedClient()
        needed = max(3, len(symbols) // 2)
        if client.coverage(symbols, market) < needed:
            client.warm_async(symbols, assetclass="etf", market=market)
        else:
            extended = _nasdaq_quotes(symbols, market)
            if len(extended) >= needed:
                _fill_from(rows, extended)
                # 纳斯达克没返回的那几只，用新浪补齐，别让它们掉回日线
                missing = [row["symbol"] for row in rows if row["live_price"] is None]
                if missing:
                    gap = _sina_quotes(missing)
                    _fill_from([row for row in rows if row["symbol"] in missing], gap)
                return

    _fill_from(rows, _sina_quotes(symbols))


def _sina_quotes(symbols: list[str]) -> dict[str, dict]:
    try:
        return SinaUsQuoteClient().get_quotes(symbols)
    except Exception:
        return {}


def _nasdaq_quotes(symbols: list[str], market: str) -> dict[str, dict]:
    try:
        return NasdaqExtendedClient().get_quotes(symbols, assetclass="etf", market=market)
    except Exception:
        return {}


def _fill_from(rows: list[dict], quotes: dict[str, dict]) -> None:
    for row in rows:
        quote = quotes.get(row["symbol"])
        if quote is None:
            row["live_price"] = None
            row["live_pct"] = None
            row["session"] = None
            row["live_source"] = None
            continue
        row["live_price"] = round(float(quote["price"]), 2)
        session_pct = quote.get("session_pct")
        row["live_pct"] = round(float(session_pct), 2) if session_pct is not None else None
        row["session"] = quote.get("session")
        row["live_source"] = quote.get("source") or "sina"


def _display_pct(row: dict) -> float | None:
    """有实时涨跌幅就用实时的，否则回落到日线。"""
    return row.get("live_pct") if row.get("live_pct") is not None else row.get("pct_chg")


def _build_row(item: dict[str, str], bars: list[MarketBar]) -> dict:
    if not bars:
        return _empty_row(item)

    closes = [float(bar.close) for bar in bars if bar.close is not None]
    if not closes:
        return _empty_row(item)

    close = closes[-1]
    previous = closes[-2] if len(closes) >= 2 else None
    # 库里存了源给的涨跌幅就直接用，没有才拿收盘价推算
    stored = bars[-1].pct_chg
    pct_chg = float(stored) if stored is not None else ((close / previous - 1) * 100 if previous else None)
    return {
        "symbol": item["symbol"],
        "name": item["name"],
        "name_en": item["name_en"],
        "tracked": True,
        "trade_date": bars[-1].trade_date,
        "close": round(close, 2),
        "pct_chg": round(pct_chg, 2) if pct_chg is not None else None,
        "return_5d": _pct_change(closes, 5),
        "return_20d": _pct_change(closes, 20),
        "volume": float(bars[-1].volume) if bars[-1].volume is not None else None,
        "relative_20d": None,
        "rank": None,
        "live_price": None,
        "live_pct": None,
        "session": None,
    }


def _pct_change(closes: list[float], periods: int) -> float | None:
    if len(closes) <= periods:
        return None
    base = closes[-1 - periods]
    if not base:
        return None
    return round((closes[-1] / base - 1) * 100, 2)


def _empty_row(item: dict[str, str]) -> dict:
    return {
        "symbol": item["symbol"],
        "name": item["name"],
        "name_en": item["name_en"],
        "tracked": False,
        "trade_date": None,
        "close": None,
        "pct_chg": None,
        "return_5d": None,
        "return_20d": None,
        "volume": None,
        "relative_20d": None,
        "rank": None,
        "live_price": None,
        "live_pct": None,
        "session": None,
    }
