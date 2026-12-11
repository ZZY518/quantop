from __future__ import annotations

import re

import requests

from app.data_sources.factory import DataSourceUnavailable

BATCH_SIZE = 40
TENCENT_URL = "https://qt.gtimg.cn/q={codes}"
LINE_RE = re.compile(r'v_us([A-Za-z0-9.\-]+)="(.*)";')


class TencentUsQuoteClient:
    """腾讯美股行情，新浪美股不可用时的备用源。

    字段位置（实测 AAPL，73 项）：
      1 中文名  2 代码.交易所  3 现价  4 昨收  5 今开
      30 时间戳(北京时间)  32 涨跌幅(%)  33 最高  34 最低  37 成交额
    注意：腾讯这份快照**没有盘后段**，所以 after_pct 恒为 None，session 固定 close。
    """

    source = "tencent"

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://gu.qq.com/",
            }
        )

    def get_quotes(self, symbols: list[str] | tuple[str, ...]) -> dict[str, dict]:
        quotes: dict[str, dict] = {}
        normalized = [str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()]
        for start in range(0, len(normalized), BATCH_SIZE):
            quotes.update(self._fetch(normalized[start : start + BATCH_SIZE]))
        return quotes

    def _fetch(self, symbols: list[str]) -> dict[str, dict]:
        # 腾讯的代码大小写敏感：usaapl 返回 v_pv_none_match，必须 usAAPL
        codes = ",".join(f"us{symbol}" for symbol in symbols)
        try:
            response = self.session.get(TENCENT_URL.format(codes=codes), timeout=8)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise DataSourceUnavailable(f"Tencent US quote request failed: {exc}") from exc

        text = response.content.decode("gbk", errors="ignore")
        quotes: dict[str, dict] = {}
        for line in text.splitlines():
            match = LINE_RE.search(line)
            if not match:
                continue
            parsed = _parse(match.group(1).upper(), match.group(2).split("~"))
            if parsed:
                quotes[parsed["symbol"]] = parsed
        return quotes


def _parse(symbol: str, fields: list[str]) -> dict | None:
    if len(fields) < 38:
        return None
    close = _to_float(fields[3])
    prev_close = _to_float(fields[4])
    if not close or close <= 0 or not prev_close or prev_close <= 0:
        return None

    pct = _to_float(fields[32])
    change_amount = _to_float(fields[31])

    return {
        "symbol": symbol,
        "name": fields[1].strip(),
        "price": round(close, 4),
        "close": close,
        "prev_close": prev_close,
        "change_amount": round(change_amount, 4) if change_amount is not None else None,
        "regular_pct": round(pct, 4) if pct is not None else None,
        "after_pct": None,
        "session_pct": round(pct, 4) if pct is not None else None,
        "session": "close",
        "stamp": fields[30].strip(),
    }


def _to_float(value: str) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None
