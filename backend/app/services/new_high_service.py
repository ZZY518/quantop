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

    days=0 表示上市以来（历史新高），其余为最近 N 个交易日。
    basis="close"：最新收盘价高于参考区间的最高收盘价（口径更严，自媒体常用）
    basis="high" ：最新最高价突破参考区间的最高价（盘中破前高也算）
    """
    if basis not in {"close", "high"}:
        raise ValueError("basis must be close or high")
    all_history = int(days) <= 0
    days = 0 if all_history else max(2, min(250, int(days)))
    latest = db.scalar(
        select(func.max(MarketBar.trade_date)).where(
            MarketBar.period == "1d",
            MarketBar.adjust == DEFAULT_ADJUST,
        )
    )
    if latest is None:
        return _empty(days, basis)

    # 最新交易日的快照
    latest_rows = db.execute(
        select(
            MarketBar.symbol,
            MarketBar.close,
            MarketBar.high,
            MarketBar.amount,
            MarketBar.pct_chg,
        ).where(
            MarketBar.period == "1d",
            MarketBar.adjust == DEFAULT_ADJUST,
            MarketBar.trade_date == latest,
        )
    ).all()
    if not latest_rows:
        return _empty(days, basis)

    # 参考区间的最高价/最高收盘：历史新高就扫全量，否则只看窗口
    ref_column = MarketBar.close if basis == "close" else MarketBar.high
    ref_query = select(
        MarketBar.symbol,
        func.max(ref_column).label("ref"),
        func.count(ref_column).label("n"),
    ).where(
        MarketBar.period == "1d",
        MarketBar.adjust == DEFAULT_ADJUST,
        MarketBar.trade_date < latest,
    )
    if not all_history:
        ref_query = ref_query.where(MarketBar.trade_date >= latest - timedelta(days=days * 2 + 20))
    ref_map = {row[0]: (row[1], row[2]) for row in db.execute(ref_query.group_by(MarketBar.symbol)).all()}

    # 参考最高价出现的日期，用于展示「前高日期」。
    # 历史新高的区间是整个上市期，逐行扫描太慢，这里只对窗口口径查日期。
    ref_dates: dict[str, date] = {}
    if ref_map and not all_history:
        pick_query = select(MarketBar.symbol, MarketBar.trade_date, ref_column).where(
            MarketBar.period == "1d",
            MarketBar.adjust == DEFAULT_ADJUST,
            MarketBar.trade_date < latest,
            MarketBar.trade_date >= latest - timedelta(days=days * 2 + 20),
        )
        for symbol, trade_date, value in db.execute(pick_query).all():
            if symbol not in ref_map or value is None:
                continue
            if float(value) >= float(ref_map[symbol][0]):
                ref_dates[symbol] = trade_date

    hits: list[dict] = []
    for symbol, close, high, amount, pct_chg in latest_rows:
        ref_bundle = ref_map.get(symbol)
        if ref_bundle is None:
            continue
        ref_raw, ref_count = ref_bundle
        if ref_raw is None:
            continue
        if not all_history and (ref_count or 0) < days:
            continue
        ref = float(ref_raw)
        ref_date = ref_dates.get(symbol)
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
                "prev_high_date": ref_date.isoformat() if ref_date else None,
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
        "scope": "all" if all_history else "window",
        "basis": basis,
        "sort": sort,
        "universe": len(latest_rows),
        "count": len(hits),
        "hits": limited,
    }


def _symbol_from_token(db: Session, token: str) -> str | None:
    """把输入的一行解析成代码：支持 600410 / 600410.SH / 中文名称（含部分匹配）。"""
    text = (token or "").strip()
    if not text:
        return None

    # 已经是代码
    plain = text.upper().replace("SH", "").replace("SZ", "").replace("BJ", "").replace(".", "").strip()
    if plain.isdigit() and len(plain) == 6:
        exchange = text.upper().split(".")[-1] if "." in text else ("SH" if plain[0] in "69" else "BJ" if plain[0] in "48" else "SZ")
        return f"{plain}.{exchange}"

    # 中文名称：先精确，再唯一包含匹配，最后取前缀最像的
    rows = db.execute(select(Asset.symbol, Asset.name).where(Asset.name == text)).all()
    if not rows:
        rows = db.execute(select(Asset.symbol, Asset.name).where(Asset.name.like(f"%{text}%"))).all()
    if not rows:
        return None
    if len(rows) > 1:
        rows.sort(key=lambda row: (0 if row[1].startswith(text) else 1, len(row[1] or "")))
    return rows[0][0]


def resolve_rank_items(db: Session, raw_items: list) -> tuple[list[dict], list[str]]:
    """把用户手工输入的代码/名称补全成榜单行，返回 (items, 未识别的输入)。"""
    from app.data_sources.sina_cn_quote_client import SinaCnQuoteClient

    symbols: list[str] = []
    provided: dict[str, dict] = {}
    unmatched: list[str] = []
    for item in raw_items:
        if isinstance(item, str):
            token = item.strip()
            symbol = _symbol_from_token(db, token)
            if symbol is None:
                unmatched.append(token)
                continue
            provided.setdefault(symbol, {})
        elif isinstance(item, dict):
            raw = str(item.get("symbol") or "").strip()
            if not raw:
                continue
            symbol = _symbol_from_token(db, raw) or raw.upper()
            provided[symbol] = item
        else:
            continue
        if symbol and symbol not in symbols:
            symbols.append(symbol)

    if not symbols:
        return [], unmatched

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
    return result, unmatched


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
    return {
        "as_of": None,
        "days": days,
        "scope": "all" if days <= 0 else "window",
        "basis": basis,
        "universe": 0,
        "count": 0,
        "hits": [],
    }
