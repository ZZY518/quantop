from __future__ import annotations

import re

import requests

from app.data_sources.factory import DataSourceUnavailable

BATCH_SIZE = 60
TENCENT_URL = "https://qt.gtimg.cn/q={codes}"
LINE_RE = re.compile(r'v_([a-z]{2}\d{6})="(.*)";')


class TencentCnQuoteClient:
    """腾讯 A 股行情，新浪行情不可用时的备用源。

    字段位置（实测 sh600410，88 项）：
      1 名称  3 现价  4 昨收  5 今开  30 时间戳(yyyymmddHHMMSS)
      32 涨跌幅(%)  33 最高  34 最低  37 成交额(万元)
    返回结构与 SinaCnQuoteClient 一致，服务层不用改。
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
        codes = ",".join(_tencent_code(symbol) for symbol in symbols)
        try:
            response = self.session.get(TENCENT_URL.format(codes=codes), timeout=8)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise DataSourceUnavailable(f"Tencent CN quote request failed: {exc}") from exc

        text = response.content.decode("gbk", errors="ignore")
        quotes: dict[str, dict] = {}
        for line in text.splitlines():
            match = LINE_RE.search(line)
            if not match:
                continue
            parsed = _parse(match.group(1), match.group(2).split("~"))
            if parsed:
                quotes[parsed["symbol"]] = parsed
        return quotes


def _tencent_code(symbol: str) -> str:
    code, _, exchange = symbol.partition(".")
    prefix = (exchange or "SH").lower()
    return f"{prefix}{code}"


def _parse(raw_code: str, fields: list[str]) -> dict | None:
    if len(fields) < 38:
        return None
    price = _to_float(fields[3])
    prev_close = _to_float(fields[4])
    if not price or price <= 0 or not prev_close or prev_close <= 0:
        return None

    exchange = raw_code[:2].upper()
    code = raw_code[2:]
    amount_wan = _to_float(fields[37]) or 0.0
    # [31] 涨跌额、[32] 涨跌幅都是数据源直接给的，不要自己拿现价/昨收算
    change_amount = _to_float(fields[31])
    pct_chg = _to_float(fields[32])

    return {
        "symbol": f"{code}.{exchange}",
        "code": code,
        "name": fields[1].strip(),
        "price": round(price, 2),
        "prev_close": round(prev_close, 2),
        "change_amount": round(change_amount, 2) if change_amount is not None else None,
        "pct_chg": round(pct_chg, 2) if pct_chg is not None else None,
        "open": round(_to_float(fields[5]) or 0.0, 2),
        "high": round(_to_float(fields[33]) or 0.0, 2),
        "low": round(_to_float(fields[34]) or 0.0, 2),
        "amount": round(amount_wan * 10000, 2),
        "stamp": _format_stamp(fields[30]),
    }


def _format_stamp(value: str) -> str:
    text = str(value or "").strip()
    if len(text) == 14 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:8]} {text[8:10]}:{text[10:12]}:{text[12:]}"
    return text


def _to_float(value: str) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None
