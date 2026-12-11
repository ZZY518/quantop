from __future__ import annotations

import time

import requests

from app.core.datasources import chain_for
from app.data_sources import quote_health

# 三家都能给 USD/CNY，精度和新鲜度依次下降
SINA_URL = "https://hq.sinajs.cn/list=fx_susdcny"
EM_URL = "https://push2.eastmoney.com/api/qt/stock/get"
EM_SECID = "133.USDCNH"
ECB_URL = "https://api.frankfurter.app/latest"

EMPTY = {"current": None, "prev_close": None, "pct": 0.0, "source": "none"}


# 腾讯云等机房到新浪的读取较慢，用 (连接, 读取) 分开控制
SINA_TIMEOUT = (3, 12)


def get_usdcny(timeout=8) -> dict:
    """USD/CNY。返回结构：current / prev_close / pct / source。"""
    fetchers = {
        "sina": _from_sina,
        "eastmoney": _from_eastmoney,
        "ecb": _from_ecb,
    }
    for source in chain_for("fx"):
        fetch = fetchers.get(source)
        if fetch is None:
            continue
        name = quote_health.key("fx", source)
        if not quote_health.is_available(name):
            continue
        started = time.time()
        try:
            value = fetch(timeout)
        except requests.RequestException as exc:
            quote_health.mark_down(name, str(exc))
            continue
        if value:
            quote_health.mark_up(name, (time.time() - started) * 1000)
            return value
    return dict(EMPTY)


def _from_sina(timeout) -> dict | None:
    """新浪即期。字段：3 昨收、8 现价、1 买入价。"""
    response = requests.get(
        SINA_URL,
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"},
        timeout=SINA_TIMEOUT,
    )
    response.raise_for_status()
    text = response.content.decode("gbk", errors="ignore")
    if '"' not in text:
        return None
    fields = text.split('"')[1].split(",")
    if len(fields) < 9:
        return None
    current = _to_float(fields[8]) or _to_float(fields[1])
    prev_close = _to_float(fields[3]) or current
    if not current:
        return None
    pct = (current / prev_close - 1) * 100 if prev_close else 0.0
    return {"current": current, "prev_close": prev_close, "pct": round(pct, 4), "source": "sina"}


def _from_eastmoney(timeout) -> dict | None:
    response = requests.get(
        EM_URL,
        params={"fltt": "2", "invt": "2", "fields": "f43,f60,f57,f58", "secid": EM_SECID},
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"},
        timeout=timeout,
    )
    response.raise_for_status()
    data = (response.json() or {}).get("data") or {}
    current = _to_float(data.get("f43"))
    prev_close = _to_float(data.get("f60")) or current
    if not current:
        return None
    pct = (current / prev_close - 1) * 100 if prev_close else 0.0
    return {
        "current": current,
        "prev_close": prev_close,
        "pct": round(pct, 4),
        "source": "eastmoney",
    }


def _from_ecb(timeout) -> dict | None:
    """ECB 每日参考汇率，一天一个值，只用于兜底显示。"""
    response = requests.get(
        ECB_URL,
        params={"from": "USD", "to": "CNY"},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json() or {}
    current = _to_float((payload.get("rates") or {}).get("CNY"))
    if not current:
        return None
    return {
        "current": current,
        "prev_close": current,
        "pct": 0.0,
        "source": f"ecb:{payload.get('date') or '-'}",
    }


def _to_float(value) -> float | None:
    if value in (None, "", "-"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
