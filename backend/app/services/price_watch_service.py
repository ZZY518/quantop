from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.data_sources.sina_cn_quote_client import SinaCnQuoteClient
from app.services.query_service import list_hot_trend_candidates

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")

# Fixed definition of the monitoring state machine.
# pending: quote is not newer than the signal's completed daily bar (for example after today's close).
# waiting: live price has not touched MA5.
# triggered: intraday high/low range crossed MA5 while price is still above MA20.
# invalidated: price is below MA20, the trend-invalidation line.
# below_watch: price has already fallen below MA5 without crossing it during this forward session.
WATCH_STATUSES = ("pending", "stale_signal", "waiting", "triggered", "invalidated", "below_watch", "no_quote")


def _float(value: object) -> float | None:
    try:
        result = float(value)  # type: ignore[arg-type]
        return result if result == result else None
    except (TypeError, ValueError):
        return None


def _quote_date(stamp: object) -> str:
    text = str(stamp or "").strip()
    return text[:10] if len(text) >= 10 else ""


def _weekdays_between(signal_date: str, quote_date: str) -> int:
    """Count weekdays strictly between the two dates (conservative holiday handling)."""
    try:
        cursor = date.fromisoformat(signal_date)
        target = date.fromisoformat(quote_date)
    except ValueError:
        return 0
    count = 0
    cursor = date.fromordinal(cursor.toordinal() + 1)
    while cursor < target:
        if cursor.weekday() < 5:
            count += 1
        cursor = date.fromordinal(cursor.toordinal() + 1)
    return count


def _classify_forward_quote(price: float, low: float, high: float, trigger: float, invalidate: float) -> str:
    """Status for a quote belonging to a session after the signal's daily bar."""
    if price < invalidate:
        return "invalidated"
    # Same price-range condition as the historical test: the tape actually crossed MA5.
    if low <= trigger <= high:
        return "triggered"
    if price < trigger:
        return "below_watch"
    return "waiting"


def build_price_watchlist(
    db: Session,
    amount_limit: int = 100,
    hot_limit: int = 100,
    now: datetime | None = None,
    quote_client: object | None = None,
) -> dict:
    """Build the next-session MA5 price watch pool from the current trend-hot candidates.

    MA5/MA20 come from the latest completed daily bars. A quote is only used to
    evaluate a trigger when its timestamp is *after* that signal date, which
    prevents the same-day finished candle from being used as a same-day forecast.
    """
    generated_at = now or datetime.now(SHANGHAI_TZ)
    candidates = list_hot_trend_candidates(db, amount_limit=amount_limit, hot_limit=hot_limit)
    if not candidates:
        return {
            "generated_at": generated_at.isoformat(),
            "signal_date": None,
            "candidate_count": 0,
            "quote_time": None,
            "quote_date": None,
            "quote_error": None,
            "counts": {status: 0 for status in WATCH_STATUSES},
            "items": [],
        }

    signal_date = max(str(item.get("trade_date") or "") for item in candidates)
    symbols = [str(item["symbol"]) for item in candidates]
    quotes: dict[str, dict] = {}
    quote_error: str | None = None
    try:
        quotes = (quote_client or SinaCnQuoteClient()).get_quotes(symbols)  # type: ignore[union-attr]
    except Exception as exc:  # live quote outages must not hide the candidate pool
        quote_error = f"{type(exc).__name__}: {exc}"
    if not quotes and quote_error is None:
        quote_error = "实时行情暂不可用"

    items: list[dict] = []
    counts = {status: 0 for status in WATCH_STATUSES}
    quote_times: list[str] = []
    quote_dates: list[str] = []
    for candidate in candidates:
        symbol = str(candidate["symbol"])
        trigger = _float(candidate.get("ma5"))
        invalidate = _float(candidate.get("ma20"))
        quote = quotes.get(symbol) or {}
        price = _float(quote.get("price"))
        low = _float(quote.get("low"))
        high = _float(quote.get("high"))
        qdate = _quote_date(quote.get("stamp"))
        qtime = str(quote.get("stamp") or "") or None
        if qtime:
            quote_times.append(qtime)
        if qdate:
            quote_dates.append(qdate)

        if not quote or price is None or trigger is None or invalidate is None:
            status = "no_quote"
        elif not qdate or qdate <= signal_date:
            status = "pending"
        elif _weekdays_between(signal_date, qdate) > 0:
            # A weekday session happened between the daily bar and this quote:
            # the candidate pool itself is stale and must not be treated as today's watchlist.
            status = "stale_signal"
        elif low is None or high is None:
            status = "no_quote"
        else:
            status = _classify_forward_quote(price, low, high, trigger, invalidate)

        counts[status] += 1
        distance_pct = ((price / trigger - 1) * 100) if price is not None and trigger not in (None, 0) else None
        items.append(
            {
                "symbol": symbol,
                "name": candidate.get("name") or quote.get("name") or symbol,
                "signal_date": str(candidate.get("trade_date") or signal_date),
                "amount_rank": candidate.get("amount_rank"),
                "hot_rank": candidate.get("hot_rank"),
                "signal_close": _float(candidate.get("close")),
                "ma5": trigger,
                "ma20": invalidate,
                "trigger_price": trigger,
                "invalidate_price": invalidate,
                "price": price,
                "pct_chg": _float(quote.get("pct_chg")),
                "open": _float(quote.get("open")),
                "high": high,
                "low": low,
                "prev_close": _float(quote.get("prev_close")),
                "quote_time": qtime,
                "quote_date": qdate or None,
                "status": status,
                # positive = price is above the MA5 watch level; negative = already below it.
                "distance_pct": round(distance_pct, 4) if distance_pct is not None else None,
            }
        )

    return {
        "generated_at": generated_at.isoformat(),
        "signal_date": signal_date,
        "candidate_count": len(items),
        "quote_time": max(quote_times) if quote_times else None,
        "quote_date": max(quote_dates) if quote_dates else None,
        "quote_error": quote_error,
        "amount_limit": amount_limit,
        "hot_limit": hot_limit,
        "counts": counts,
        "items": items,
    }
