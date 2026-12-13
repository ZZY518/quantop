from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests

F10_URL = "https://datacenter.eastmoney.com/securities/api/data/v1/get"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://emweb.securities.eastmoney.com/"}
TIMEOUT = 8

# 东财把风格/资金/指数/财务特征类板块也塞进同一张表，这些都不算题材
NOISE_WORDS = (
    "龙虎榜", "减持", "解禁", "回购", "增持", "股权", "市盈率", "市净率", "题材", "趋势",
    "小盘", "中盘", "大盘", "百元", "破净", "昨日", "近期", "最近", "新高", "新低",
    "融资", "融券", "沪股通", "深股通", "富时", "MSCI", "标准普尔", "标普", "中证", "上证",
    "深成", "创业板综", "成分", "加权", "基金", "社保", "QFII", "券商", "机构", "重仓",
    "减仓", "增仓", "预增", "预减", "扭亏", "首亏", "中报", "三季报", "年报", "季报",
    "业绩", "定增", "转债", "摘帽", "次新", "新股", "北交", "新三板", "做市",
    "海外业务", "外资背景", "AB股", "H股", "AH股", "长期", "分红", "送转", "填权",
    "总市值", "流通市值", "融资余额", "高价股", "低价股", "热股", "风格", "概念股",
    "成长", "绩优", "白马", "蓝筹", "龙头", "超跌", "妖股", "破增发", "增发", "配股", "举牌", "化债",
    "养老金", "年金", "保险", "险资", "信托", "外资", "北向", "陆股通", "国家队", "汇金", "证金",
    "打新", "网下", "配售", "战略投资", "员工持股", "限制性股票", "股权激励",
)


def _is_noise(name: str) -> bool:
    if name.endswith("板块"):
        return True
    return any(word in name for word in NOISE_WORDS)


_CACHE: dict[str, tuple[float, list[str]]] = {}
_TTL = 12 * 3600


def _secucode(symbol: str) -> str | None:
    code = symbol.split(".")[0]
    if not code.isdigit() or len(code) != 6:
        return None
    if symbol.endswith((".SH", ".SZ", ".BJ")):
        return symbol
    return f"{code}.SH" if code[0] in "69" else f"{code}.SZ"


def _fetch(symbol: str) -> list[str]:
    secucode = _secucode(symbol)
    if secucode is None:
        return []
    for attempt in range(2):
        try:
            response = requests.get(
                F10_URL,
                params={
                    "reportName": "RPT_F10_CORETHEME_BOARDTYPE",
                    "columns": "SECUCODE,BOARD_CODE,BOARD_NAME,BOARD_TYPE,BOARD_RANK",
                    "filter": f'(SECUCODE="{secucode}")',
                    "pageNumber": 1,
                    "pageSize": 60,
                    "sortTypes": 1,
                    "sortColumns": "BOARD_RANK",
                    "source": "HSF10",
                    "client": "PC",
                },
                timeout=TIMEOUT,
                headers=HEADERS,
            )
            rows = (response.json().get("result") or {}).get("data") or []
            break
        except (requests.RequestException, ValueError):
            rows = []
            if attempt == 0:
                time.sleep(0.5)
    tags: list[tuple[int, str]] = []
    for row in rows:
        name = str(row.get("BOARD_NAME") or "").strip()
        if not name or _is_noise(name):
            continue
        if str(row.get("BOARD_TYPE") or "") in {"行业", "板块"}:
            continue
        tags.append((int(row.get("BOARD_RANK") or 999), name))
    tags.sort()
    return [name for _, name in tags]


_NAME_CACHE: dict[str, str] = {}


def resolve_symbol_by_name(name: str) -> str:
    """中文名 → 代码（腾讯 smartbox），用于手工输入只写了名字的场景。"""
    key = name.strip()
    if not key:
        return ""
    if key in _NAME_CACHE:
        return _NAME_CACHE[key]
    try:
        response = requests.get(
            "https://smartbox.gtimg.cn/s3/",
            params={"q": key, "t": "all"},
            timeout=TIMEOUT,
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"},
        )
        response.encoding = "gbk"
        text = response.text
    except (requests.RequestException, ValueError):
        return ""

    # 形如 v_hint="sh~603991~领先股份~lxgf~GP-A"
    match = re.search(r'v_hint="([^"]+)"', text)
    if not match:
        return ""
    for entry in match.group(1).split("^"):
        parts = entry.split("~")
        if len(parts) < 3 or parts[4:5] and parts[4] != "GP-A":
            continue
        market, code = parts[0], parts[1]
        if not code.isdigit() or len(code) != 6:
            continue
        symbol = f"{code}.{market.upper()}"
        _NAME_CACHE[key] = symbol
        return symbol
    return ""


def tags_for(symbols: list[str], limit: int = 2) -> dict[str, list[str]]:
    """个股概念标签，取东财核心题材里排名靠前的概念（已剔除行业/地区/风格板块）。"""
    unique = [symbol for symbol in dict.fromkeys(symbols) if symbol]
    if not unique:
        return {}

    pending = [
        symbol
        for symbol in unique
        if symbol not in _CACHE or time.time() - _CACHE[symbol][0] >= _TTL
    ]
    if pending:
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(_fetch, pending))
        for symbol, tags in zip(pending, results):
            if tags:
                _CACHE[symbol] = (time.time(), tags)

    return {symbol: list(_CACHE.get(symbol, (0, []))[1])[:limit] for symbol in unique}
