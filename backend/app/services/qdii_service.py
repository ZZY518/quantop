from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock, Thread

from app.core.qdii_funds import QDII_BY_CODE, QDII_FUNDS
from app.data_sources.fund_holdings_client import FundHoldingsClient, build_holdings
from app.data_sources.sina_us_quote_client import SinaUsQuoteClient

INDEX_PROXIES: tuple[tuple[str, str], ...] = (
    ("纳指ETF", "QQQ"),
    ("标普ETF", "SPY"),
    ("道指ETF", "DIA"),
)

CACHE_FILE = Path(__file__).resolve().parents[3] / "data" / "qdii_holdings.json"
HOLDINGS_TTL_SECONDS = 12 * 3600
QUOTE_CACHE_SECONDS = 30

_lock = Lock()
_holdings_cache: dict[str, dict] = {}
_holdings_loaded_at: datetime | None = None
_holdings_refreshing = False
_quote_cache: dict | None = None
_quote_cache_at: datetime | None = None
_quote_refreshing = False


def list_qdii_funds(force: bool = False, force_holdings: bool = False) -> dict:
    global _quote_cache, _quote_cache_at

    # 刷新按钮只刷行情；持仓是季报数据，12 小时一次就够，不跟着刷
    _ensure_holdings(force=force_holdings)

    with _lock:
        fresh = (
            _quote_cache is not None
            and _quote_cache_at is not None
            and (datetime.now(timezone.utc) - _quote_cache_at).total_seconds() < QUOTE_CACHE_SECONDS
        )
        if fresh and not force:
            return _quote_cache
        stale = _quote_cache

    # 缓存过期时先把旧数据返回，后台重建：服务器上新浪不通时一次重建要等好几个超时
    if stale is not None and not force:
        _refresh_quotes_in_background()
        return stale

    client = SinaUsQuoteClient()
    symbols = sorted({row["symbol"] for fund in _holdings_cache.values() for row in fund.get("holdings", [])})
    symbols += [symbol for _, symbol in INDEX_PROXIES]
    quotes = client.get_quotes(symbols)
    fx = client.get_usdcny()
    session = _session_of_quotes(quotes)
    # 盘前/盘后用扩展时段涨跌，盘中/收盘用常规涨跌
    use_extended = session in ("pre_market", "after_hours")

    indices = [
        {
            "label": label,
            "symbol": symbol,
            "pct": round(
                (
                    quotes[symbol]["session_pct"]
                    if use_extended
                    else quotes[symbol]["regular_pct"]
                ),
                4,
            )
            if symbol in quotes and (quotes[symbol].get("session_pct") is not None)
            else None,
            "pct_close": round(quotes[symbol]["regular_pct"], 4) if symbol in quotes else None,
            "pct_after": round(quotes[symbol]["after_pct"], 4)
            if symbol in quotes and quotes[symbol].get("after_pct") is not None
            else None,
            "session": quotes[symbol]["session"] if symbol in quotes else "unknown",
        }
        for label, symbol in INDEX_PROXIES
    ]

    funds = []
    for fund in QDII_FUNDS:
        entry = _holdings_cache.get(fund["code"], {})
        rows = entry.get("holdings", [])
        covered = entry.get("covered", 0.0)
        if not rows or not covered:
            funds.append(
                {
                    "code": fund["code"],
                    "name": fund["name"],
                    "short": fund["short"],
                    "pct": None,
                    "session": session,
                    "pct_close": None,
                    "pct_after": None,
                    "covered": 0.0,
                    "as_of": entry.get("as_of"),
                    "holdings_count": 0,
                }
            )
            continue

        close_weighted = 0.0
        after_weighted = 0.0
        for row in rows:
            quote = quotes.get(row["symbol"])
            if quote is None:
                continue
            weight = row["weight"] / 100.0
            close_weighted += weight * (quote.get("regular_pct") or 0.0)
            after_weighted += weight * (quote.get("after_pct") or 0.0)

        scale = 100.0 / (entry.get("filled") or 0.0) if entry.get("filled") else 0.0
        pct_close = close_weighted * scale
        pct_after = after_weighted * scale
        pct = pct_after if use_extended else pct_close

        funds.append(
            {
                "code": fund["code"],
                "name": fund["name"],
                "short": fund["short"],
                "pct": round(pct, 2),
                "session": session,
                "pct_close": round(pct_close, 2),
                "pct_after": round(pct_after, 2),
                "covered": covered,
                "as_of": entry.get("as_of"),
                "holdings_count": len(rows),
            }
        )

    funds.sort(key=lambda item: item["pct"] if item["pct"] is not None else -999, reverse=True)
    payload = {
        "session": session,
        "updated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "indices": indices,
        "fx": fx,
        "funds": funds,
    }
    with _lock:
        _quote_cache = payload
        _quote_cache_at = datetime.now(timezone.utc)
    return payload


def _refresh_quotes_in_background() -> None:
    global _quote_refreshing

    with _lock:
        if _quote_refreshing:
            return
        _quote_refreshing = True

    def run() -> None:
        global _quote_refreshing
        try:
            list_qdii_funds(force=True)
        except Exception:
            pass
        finally:
            with _lock:
                _quote_refreshing = False

    Thread(target=run, daemon=True, name="qdii-quotes-refresh").start()


def get_qdii_detail(code: str) -> dict:
    fund = QDII_BY_CODE.get(code)
    if fund is None:
        raise KeyError(code)

    _ensure_holdings()
    entry = _holdings_cache.get(code, {})
    rows = entry.get("holdings", [])
    covered = entry.get("covered", 0.0)

    client = SinaUsQuoteClient()
    quotes = client.get_quotes([row["symbol"] for row in rows]) if rows else {}
    fx = client.get_usdcny()
    session = _session_of_quotes(quotes)
    use_extended = session in ("pre_market", "after_hours")

    constituents = []
    for row in rows:
        quote = quotes.get(row["symbol"])
        regular = quote.get("regular_pct") if quote else None
        after = quote.get("after_pct") if quote else None
        picked = after if use_extended else regular
        constituents.append(
            {
                "symbol": row["symbol"],
                "name": row["name"],
                "weight": row["weight"],
                "pct": round(picked, 4) if picked is not None else None,
                "contribution": round((row["weight"] / 100.0) * picked, 4) if picked is not None else None,
                "close_pct": round(regular, 4) if regular is not None else None,
                "after_pct": round(after, 4) if after is not None else None,
                "close_contribution": round((row["weight"] / 100.0) * regular, 4) if regular is not None else None,
                "after_contribution": round((row["weight"] / 100.0) * after, 4) if after is not None else None,
                "price": round(quote["price"], 2) if quote else None,
            }
        )

    scale = 100.0 / (entry.get("filled") or 0.0) if entry.get("filled") else 0.0
    close_weighted = sum(
        (item["weight"] / 100.0) * item["close_pct"] for item in constituents if item["close_pct"] is not None
    )
    after_weighted = sum(
        (item["weight"] / 100.0) * item["after_pct"] for item in constituents if item["after_pct"] is not None
    )
    pct_close = round(close_weighted * scale, 2)
    pct_after = round(after_weighted * scale, 2)

    return {
        "code": fund["code"],
        "name": fund["name"],
        "short": fund["short"],
        "session": session,
        "pct": pct_after if use_extended else pct_close,
        "pct_close": pct_close,
        "pct_after": pct_after,
        "covered": covered,
        "as_of": entry.get("as_of"),
        "base_as_of": entry.get("base_as_of"),
        "fx": fx,
        "constituents": constituents,
    }


def _session_of_quotes(quotes: dict[str, dict]) -> str:
    """取行情的时段：盘前 / 盘中 / 盘后 / 已收盘。"""
    for quote in quotes.values():
        session = quote.get("session")
        if session in ("pre_market", "regular", "after_hours", "closed"):
            return session
    return "closed"


def _ensure_holdings(force: bool = False) -> None:
    global _holdings_cache, _holdings_loaded_at

    with _lock:
        fresh = (
            _holdings_cache
            and _holdings_loaded_at is not None
            and (datetime.now(timezone.utc) - _holdings_loaded_at).total_seconds() < HOLDINGS_TTL_SECONDS
        )
        if fresh and not force:
            return

    if not _holdings_cache and CACHE_FILE.exists():
        try:
            cached = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            with _lock:
                _holdings_cache = cached.get("funds", {})
                stamp = cached.get("saved_at")
                _holdings_loaded_at = (
                    datetime.fromisoformat(stamp) if stamp else datetime.now(timezone.utc)
                )
            if not force:
                # 过期了也先用旧持仓，后台线程慢慢更新：季报数据 12 小时才该刷一次，
                # 没必要把用户挡在 20 多秒的串行抓取前面。
                if not fresh:
                    _refresh_holdings_in_background()
                return
        except Exception:
            pass

    _load_holdings_from_source()


def _refresh_holdings_in_background() -> None:
    global _holdings_refreshing

    with _lock:
        if _holdings_refreshing:
            return
        _holdings_refreshing = True

    def run() -> None:
        global _holdings_refreshing
        try:
            _load_holdings_from_source()
        except Exception:
            pass
        finally:
            with _lock:
                _holdings_refreshing = False

    Thread(target=run, daemon=True, name="qdii-holdings-refresh").start()


def _load_holdings_from_source() -> None:
    global _holdings_cache, _holdings_loaded_at

    client = FundHoldingsClient()

    def load(fund: dict) -> tuple[str, dict]:
        try:
            return fund["code"], build_holdings(client, fund["code"])
        except Exception:
            return fund["code"], {}

    # 天天基金有频率限制，必须串行并留间隔；结果会落盘，只有首次或过期才重抓
    results: list[tuple[str, dict]] = []
    for index, fund in enumerate(QDII_FUNDS):
        if index:
            time.sleep(0.8)
        results.append(load(fund))

    with _lock:
        _holdings_cache = {code: data for code, data in results}
        _holdings_loaded_at = datetime.now(timezone.utc)

    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(
            json.dumps(
                {"saved_at": _holdings_loaded_at.isoformat(), "funds": _holdings_cache},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    except Exception:
        pass
