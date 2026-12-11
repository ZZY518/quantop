from __future__ import annotations

import re
import time
from datetime import datetime

import requests

from app.core.datasources import chain_for
from app.data_sources import em_fx_client, quote_health
from app.data_sources.factory import DataSourceUnavailable
from app.data_sources.tencent_us_quote_client import TencentUsQuoteClient

BATCH_SIZE = 40
# 之前设 3 秒是为了快速跳过失效域名，但云服务器读响应经常超过 3 秒，
# 会误判成不可用并熔断 10 分钟。连接仍然 3 秒快失败，读取放宽到 12 秒。
SINA_TIMEOUT = (3, 12)
SINA_URL = "https://hq.sinajs.cn/list={codes}"
LINE_RE = re.compile(r'var hq_str_gb_([a-z0-9.\-]+)="(.*)";')


class SinaUsQuoteClient:
    """新浪美股行情。返回字段同时包含收盘与盘后（暗盘）两段价格。

    字段位置（实测 NVDA，38 项）：
      1 收盘价  2 收盘涨跌幅(%)  3 北京时间戳  4 涨跌额  5 开盘  6 最高  7 最低
      21 盘后价  22 盘后涨跌幅(%)  23 盘后涨跌额  24 盘后时间(EST)  26 昨收
    注意 22/23 的顺序：22 是百分比、23 是金额，容易搞反。
    """

    source = "sina"

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://finance.sina.com.cn",
            }
        )

    def get_quotes(self, symbols: list[str] | tuple[str, ...]) -> dict[str, dict]:
        normalized = [str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()]
        if not normalized:
            return {}
        fetchers = {
            "sina": lambda: self._sina_quotes(normalized),
            "tencent": lambda: TencentUsQuoteClient().get_quotes(normalized),
        }
        for source in chain_for("us_quote"):
            name = quote_health.key("us_quote", source)
            if not quote_health.is_available(name):
                continue
            started = time.time()
            try:
                quotes = fetchers[source]()
            except DataSourceUnavailable as exc:
                quote_health.mark_down(name, str(exc))
                continue
            if quotes:
                quote_health.mark_up(name, (time.time() - started) * 1000)
                return quotes
        return {}

    def _sina_quotes(self, symbols: list[str]) -> dict[str, dict]:
        quotes: dict[str, dict] = {}
        for start in range(0, len(symbols), BATCH_SIZE):
            chunk = symbols[start : start + BATCH_SIZE]
            quotes.update(self._fetch_chunk(chunk))
        return quotes

    def _fetch_chunk(self, symbols: list[str]) -> dict[str, dict]:
        codes = ",".join(f"gb_{symbol.lower()}" for symbol in symbols)
        last_error: Exception | None = None
        # 云服务器到新浪偶尔会慢一拍，读超时重试一次再判死刑
        for _ in range(2):
            try:
                response = self.session.get(
                    SINA_URL.format(codes=codes),
                    # (连接超时, 读超时)：连接要快失败，读完允许慢一些
                    timeout=SINA_TIMEOUT,
                )
                response.raise_for_status()
                break
            except requests.RequestException as exc:
                last_error = exc
                time.sleep(0.3)
        else:
            raise DataSourceUnavailable(f"Sina US quote request failed: {last_error}") from last_error

        text = response.content.decode("gbk", errors="ignore")
        quotes: dict[str, dict] = {}
        for line in text.splitlines():
            match = LINE_RE.search(line)
            if not match:
                continue
            symbol = match.group(1).upper()
            body = match.group(2).strip()
            if not body:
                continue
            parsed = self._parse(symbol, body.split(","))
            if parsed:
                quotes[symbol] = parsed
        return quotes

    def _parse(self, symbol: str, fields: list[str]) -> dict | None:
        if len(fields) < 27:
            return None
        close = _to_float(fields[1])
        prev_close = _to_float(fields[26])
        if not close or close <= 0:
            return None

        after_price = _to_float(fields[21])
        after_pct = _to_float(fields[22])
        regular_pct = _to_float(fields[2])
        # 用报价里的北京时间换算出美东时间，再判断身处哪一段：
        # 04:00-09:30 盘前、09:30-16:00 盘中、16:00-20:00 盘后、其余为已收盘
        stamp_bj = fields[3].strip()
        session = _session_of_beijing(stamp_bj)
        has_after = after_price is not None and after_price > 0 and prev_close and prev_close > 0
        if has_after and session in ("pre_market", "after_hours"):
            price = after_price
            # 涨跌幅直接用数据源的 [22]（相对最近一次常规收盘），不自己拿价格换算
            session_pct = after_pct
            if session_pct is None:
                session_pct = (after_price / close - 1) * 100
            stamp = fields[24].strip() or stamp_bj
        else:
            session = "regular" if session == "regular" else "closed"
            price = close
            session_pct = regular_pct
            stamp = stamp_bj

        return {
            "symbol": symbol,
            "name": fields[0].strip(),
            "price": round(price, 4),
            "close": close,
            "prev_close": prev_close,
            "change_amount": round(_to_float(fields[4]), 4) if _to_float(fields[4]) is not None else None,
            "regular_pct": round(regular_pct or 0.0, 4),
            "after_pct": round(after_pct, 4) if after_pct is not None else None,
            "session_pct": round(session_pct, 4) if session_pct is not None else None,
            "session": session,
            "stamp": stamp,
        }


    def get_usdcny(self) -> dict:
        """USD/CNY，实际走 fx 那组链路（新浪 → 东财 → ECB）。"""
        return em_fx_client.get_usdcny()


def _session_of_beijing(stamp: str) -> str:
    """把报价里的北京时间换算成美东时间，判断处在盘前/盘中/盘后/已收盘。"""
    try:
        dt = datetime.strptime(stamp.strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return "closed"
    try:
        from zoneinfo import ZoneInfo

        et = dt.replace(tzinfo=ZoneInfo("Asia/Shanghai")).astimezone(ZoneInfo("America/New_York"))
    except Exception:
        # 没装 tzdata 时退化成固定 12 小时差（冬令时是 13 小时，误差可接受）
        shifted = dt.hour - 12
        et = dt.replace(hour=shifted % 24)

    minutes = et.hour * 60 + et.minute
    if 4 * 60 <= minutes < 9 * 60 + 30:
        return "pre_market"
    if 9 * 60 + 30 <= minutes < 16 * 60:
        return "regular"
    if 16 * 60 <= minutes < 20 * 60:
        return "after_hours"
    return "closed"


def _to_float(value: str) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None
