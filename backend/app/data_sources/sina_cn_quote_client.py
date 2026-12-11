from __future__ import annotations

import re
import time

import requests

from app.core.datasources import chain_for
from app.data_sources import quote_health
from app.data_sources.factory import DataSourceUnavailable
from app.data_sources.tencent_cn_quote_client import TencentCnQuoteClient

BATCH_SIZE = 40
# 同 sina_us：连接 3 秒快失败，读取放宽到 12 秒
SINA_TIMEOUT = (3, 12)
SINA_URL = "https://hq.sinajs.cn/list={codes}"
LINE_RE = re.compile(r'var hq_str_([a-z]{2}\d{6})="(.*)";')
# 新浪行情域名时不时整段 TCP 连不上，所以腾讯做主源、新浪做备用。


class SinaCnQuoteClient:
    """A 股实时行情。主源腾讯，新浪备用，两边的返回结构一致。

    新浪字段：0 名称、1 今开、2 昨收、3 现价、4 最高、5 最低、8 成交量(股)、9 成交额(元)、30 日期、31 时间。
    """

    source = "tencent+sina"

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
            "tencent": lambda: TencentCnQuoteClient().get_quotes(normalized),
            "sina": lambda: self._sina_quotes(normalized),
        }
        for source in chain_for("cn_quote"):
            name = quote_health.key("cn_quote", source)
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
            quotes.update(self._fetch(chunk))
        return quotes

    def _fetch(self, symbols: list[str]) -> dict[str, dict]:
        codes = ",".join(_sina_code(symbol) for symbol in symbols)
        try:
            response = self.session.get(SINA_URL.format(codes=codes), timeout=SINA_TIMEOUT)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise DataSourceUnavailable(f"Sina CN quote request failed: {exc}") from exc

        text = response.content.decode("gbk", errors="ignore")
        quotes: dict[str, dict] = {}
        for line in text.splitlines():
            match = LINE_RE.search(line)
            if not match:
                continue
            body = match.group(2).strip()
            if not body:
                continue
            fields = body.split(",")
            parsed = _parse(match.group(1), fields)
            if parsed:
                quotes[parsed["symbol"]] = parsed
        return quotes


def _sina_code(symbol: str) -> str:
    if symbol.startswith(("SH", "SZ")):
        return symbol.lower()
    code, _, exchange = symbol.partition(".")
    return f"{exchange.lower()}{code}" if exchange else f"sz{code}"


def _parse(raw_code: str, fields: list[str]) -> dict | None:
    if len(fields) < 32:
        return None
    try:
        price = float(fields[3] or 0)
        prev_close = float(fields[2] or 0)
    except ValueError:
        return None
    if not price or price <= 0 or not prev_close:
        return None

    exchange = "SH" if raw_code.startswith("sh") else "SZ"
    code = raw_code[2:]

    return {
        "symbol": f"{code}.{exchange}",
        "code": code,
        "name": fields[0].strip(),
        "price": round(price, 2),
        "prev_close": round(prev_close, 2),
        "pct_chg": round((price / prev_close - 1) * 100, 2),
        "open": round(float(fields[1] or 0), 2),
        "high": round(float(fields[4] or 0), 2),
        "low": round(float(fields[5] or 0), 2),
        "amount": float(fields[9] or 0),
        "stamp": f"{fields[30]} {fields[31]}".strip(),
    }
