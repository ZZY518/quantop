from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from threading import Lock, Thread
from zoneinfo import ZoneInfo

import requests

from app.data_sources import quote_health

BASE_URL = "https://api.nasdaq.com/api/quote/{symbol}/extended-trading"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0"

# 这个接口一个代码一次请求，且延迟抖动大（实测 0.6~13 秒），所以：
# 并发要够、超时要短、结果要缓存。
MAX_WORKERS = 12
REQUEST_TIMEOUT = 4.0
# 整批的硬截止：到这个时间还没回来的直接放弃，别把页面拖住
BATCH_DEADLINE = 4.0
CACHE_SECONDS = 300.0
# 抓失败的代码短时间别重试，避免每次刷新都重打一遍
NEGATIVE_TTL = 30.0

_NUMBER = re.compile(r"(-?\d+(?:\.\d+)?)")
_GROUP = "us_extended"

_lock = Lock()
_warm_lock = Lock()
_warming: set[str] = set()
_cache: dict[tuple[str, str], tuple[float, dict]] = {}


def current_us_session() -> str:
    """按美东时间判断现在处在盘前/盘中/盘后/收盘。"""
    now = datetime.now(ZoneInfo("America/New_York"))
    minutes = now.hour * 60 + now.minute
    if 4 * 60 <= minutes < 9 * 60 + 30:
        return "pre_market"
    if 9 * 60 + 30 <= minutes < 16 * 60:
        return "regular"
    if 16 * 60 <= minutes < 20 * 60:
        return "after_hours"
    return "closed"


def session_market() -> str | None:
    """扩展时段对应纳斯达克接口的 markettype 参数。"""
    session = current_us_session()
    if session == "pre_market":
        return "pre"
    if session == "after_hours":
        return "post"
    return None


class NasdaqExtendedClient:
    """纳斯达克官方扩展时段行情，只用于盘前/盘后。

    返回结构对齐 SinaUsQuoteClient：price / session_pct / change_amount / prev_close / stamp。
    一代码一请求，调用方一次别传太多。
    """

    source = "nasdaq"
    name = "nasdaq"

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})

    def get_quotes(
        self,
        symbols: list[str],
        assetclass: str = "stocks",
        market: str | None = None,
    ) -> dict[str, dict]:
        market = market or session_market()
        if market is None or not symbols:
            return {}

        pending = [symbol for symbol in symbols if self._cached(symbol, market) is None]
        if pending:
            pool = ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(pending)))
            futures = [pool.submit(self._fetch, symbol, assetclass, market) for symbol in pending]
            # 只等到截止时间，没回来的线程自生自灭，不阻塞请求
            wait(futures, timeout=BATCH_DEADLINE)
            pool.shutdown(wait=False)

        result: dict[str, dict] = {}
        for symbol in symbols:
            item = self._cached(symbol, market)
            if item:
                result[symbol] = item

        key = quote_health.key(_GROUP, "nasdaq")
        if result:
            quote_health.mark_up(key, getattr(self, "last_latency", None))
        elif pending:
            quote_health.mark_down(key, "no symbols returned")
        return result

    def coverage(self, symbols: list[str], market: str | None = None) -> int:
        market = market or session_market()
        if not market:
            return 0
        return sum(1 for symbol in symbols if self._cached(symbol, market))

    def warm_async(self, symbols: list[str], assetclass: str = "stocks", market: str | None = None) -> None:
        """后台把手上的代码抓一遍，页面先用别的源顶着。"""
        market = market or session_market()
        if not market:
            return
        with _warm_lock:
            if market in _warming:
                return
            _warming.add(market)

        def run() -> None:
            try:
                NasdaqExtendedClient().get_quotes(symbols, assetclass=assetclass, market=market)
            finally:
                with _warm_lock:
                    _warming.discard(market)

        Thread(target=run, daemon=True, name=f"nasdaq-warm-{market}").start()

    def _cached(self, symbol: str, market: str) -> dict | None:
        with _lock:
            entry = _cache.get((symbol, market))
        if not entry:
            return None
        ts, value = entry
        ttl = CACHE_SECONDS if value else NEGATIVE_TTL
        return value if time.time() - ts < ttl else None

    def _store(self, symbol: str, market: str, value: dict | None) -> None:
        with _lock:
            _cache[(symbol, market)] = (time.time(), value or {})

    def _fetch(self, symbol: str, assetclass: str, market: str) -> dict | None:
        key = quote_health.key(_GROUP, "nasdaq")
        if not quote_health.is_available(key):
            return None
        started = time.time()
        try:
            response = self.session.get(
                BASE_URL.format(symbol=symbol),
                params={"assetclass": assetclass, "markettype": market},
                timeout=(3, REQUEST_TIMEOUT),
            )
            response.raise_for_status()
            payload = (response.json() or {}).get("data") or {}
        except requests.RequestException:
            # 单只超时很常见（这个接口尾延迟能到十几秒），不能因此把整源熔断
            self._store(symbol, market, None)
            return None

        self.last_latency = (time.time() - started) * 1000
        parsed = _parse(symbol, payload, market)
        if parsed is None:
            # 没数据不熔断：常规时段这个接口本来就可能空
            self._store(symbol, market, None)
            return None
        self._store(symbol, market, parsed)
        return parsed


def _parse(symbol: str, payload: dict, market: str) -> dict | None:
    table = payload.get("infoTable") or {}
    rows = table.get("rows") or []
    if not rows:
        return None

    consolidated = str(rows[0].get("consolidated") or "")
    numbers = _NUMBER.findall(consolidated.replace(",", ""))
    if len(numbers) < 2:
        return None

    price = float(numbers[0])
    change = float(numbers[1])
    pct = float(numbers[2]) if len(numbers) >= 3 else None
    if pct is None:
        pct = (change / (price - change) * 100) if price - change else None

    prev_close = None
    previous_info = str(payload.get("previousInfo") or "")
    match = re.search(r"\$([\d.,]+)", previous_info)
    if match:
        prev_close = float(match.group(1).replace(",", ""))

    return {
        "symbol": symbol,
        "price": round(price, 4),
        "change_amount": round(change, 4),
        "session_pct": round(pct, 4) if pct is not None else None,
        "prev_close": prev_close,
        "session": "pre_market" if market == "pre" else "after_hours",
        "stamp": ", ".join(str(x) for x in (payload.get("lastUpdateInfo") or []))[:120],
        "source": "nasdaq",
    }
