from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Lock

from app.data_sources.eastmoney_hot_rank_client import EastmoneyHotRankClient
from app.data_sources.em_board_client import HUAWEI_BOARDS, EastmoneyBoardClient, segment_of_industry
from app.data_sources.sina_cn_quote_client import SinaCnQuoteClient

QUOTE_CACHE_SECONDS = 30
# 东财人气榜接口 pageSize 上限就是 100，要不到更多
POPULAR_LIMIT = 100
POOL_TOP_N = 10

_lock = Lock()
_cache: dict[str, dict] = {}


def list_huawei_boards() -> list[dict]:
    """各华为生态板块的成分数量，用于页面的切换标签。"""
    client = EastmoneyBoardClient()
    result: list[dict] = []
    for name in HUAWEI_BOARDS:
        try:
            result.append({"board": name, "count": len(client.get_members(name))})
        except Exception:
            result.append({"board": name, "count": 0})
    return result


def _popular_ranks() -> dict[str, int]:
    """东财人气榜（全市场）前 100，按 6 位代码索引。拿不到就降级为空，不影响页面其余部分。"""
    try:
        rows = EastmoneyHotRankClient().get_hot_rank(limit=POPULAR_LIMIT)
    except Exception:
        return {}
    ranks: dict[str, int] = {}
    for row in rows:
        code = str(row.get("symbol") or "").split(".")[0]
        if code and row.get("rank"):
            ranks[code] = int(row["rank"])
    return ranks


def _build_hot_pool(rows: list[dict], top_n: int = POOL_TOP_N) -> dict:
    """自己定义的热门池：当日成交额前 N 与市场人气榜前 N 的并集，两边都在的算"共振"。"""
    amount_sorted = sorted(rows, key=lambda row: row.get("amount") or 0.0, reverse=True)
    amount_rank = {row["symbol"]: index for index, row in enumerate(amount_sorted, start=1)}
    amount_top = amount_sorted[:top_n]
    amount_top_symbols = {row["symbol"] for row in amount_top}

    popular_rows = sorted(
        (row for row in rows if row.get("hot_rank")),
        key=lambda row: row["hot_rank"],
    )
    popular_top = popular_rows[:top_n]
    popular_top_symbols = {row["symbol"] for row in popular_top}

    def pack(row: dict) -> dict:
        return {
            "symbol": row["symbol"],
            "code": row["code"],
            "name": row["name"],
            "segment": row["segment"],
            "industry": row["industry"],
            "price": row["price"],
            "pct_chg": row["pct_chg"],
            "amount": row["amount"],
            "amount_rank": amount_rank.get(row["symbol"]),
            "hot_rank": row.get("hot_rank"),
            "in_amount_top": row["symbol"] in amount_top_symbols,
            "in_popular_top": row["symbol"] in popular_top_symbols,
        }

    amount_items = [pack(row) for row in amount_top]
    popular_items = [pack(row) for row in popular_top]
    combo_items = [item for item in amount_items if item["in_popular_top"]]
    combo_items.sort(key=lambda item: (item["amount_rank"] or 999) + (item["hot_rank"] or 999))

    return {
        "popular_size": POPULAR_LIMIT,
        "popular_count": len(popular_rows),
        "amount_sum": round(sum(item["amount"] or 0.0 for item in amount_items), 2),
        "combo": combo_items,
        "amount_top": amount_items,
        "popular_top": popular_items,
    }


def get_huawei_board(board: str, force: bool = False) -> dict:
    if board not in HUAWEI_BOARDS:
        board = HUAWEI_BOARDS[0]

    with _lock:
        entry = _cache.get(board)
        if (
            entry
            and not force
            and (datetime.now(timezone.utc) - entry["at"]).total_seconds() < QUOTE_CACHE_SECONDS
        ):
            return entry["payload"]

    board_client = EastmoneyBoardClient()
    # force 只刷新行情，不重拉成分股：东财板块接口现在单次要 40 秒，
    # 成分股按 24 小时 TTL 在后台自己更新。
    members = board_client.get_members(board)

    # 行业分类要逐只查 F10，并发预热后走本地缓存
    secucodes = [item["secucode"] for item in members if item.get("secucode")]
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(board_client.get_industry, secucodes))

    quote_client = SinaCnQuoteClient()
    quotes = quote_client.get_quotes([item["secucode"] for item in members if item.get("secucode")])
    popular = _popular_ranks()

    rows = []
    stamp = ""
    for item in members:
        secucode = item.get("secucode") or ""
        if not secucode:
            continue
        symbol = f"{secucode[:6]}.{secucode[-2:]}"
        quote = quotes.get(symbol)
        if quote is None:
            continue
        stamp = stamp or quote.get("stamp", "")
        industry = board_client.get_industry(secucode)
        rows.append(
            {
                "symbol": quote["symbol"],
                "code": quote["code"],
                "name": quote["name"] or item.get("name"),
                "price": quote["price"],
                "pct_chg": quote["pct_chg"],
                "amount": quote["amount"],
                "high": quote["high"],
                "low": quote["low"],
                "industry": industry,
                "segment": segment_of_industry(industry),
                "hot_rank": popular.get(quote["code"]),
            }
        )

    rows.sort(key=lambda row: row["pct_chg"], reverse=True)
    changes = [row["pct_chg"] for row in rows]

    segments: dict[str, list[float]] = {}
    for row in rows:
        segments.setdefault(row["segment"], []).append(row["pct_chg"])
    segment_stats = [
        {
            "segment": name,
            "pct_chg": round(sum(values) / len(values), 2),
            "count": len(values),
            "up": sum(1 for value in values if value > 0),
            "down": sum(1 for value in values if value < 0),
        }
        for name, values in segments.items()
    ]
    segment_stats.sort(key=lambda item: item["pct_chg"], reverse=True)

    payload = {
        "board": board,
        "count": len(rows),
        "up": sum(1 for value in changes if value > 0),
        "down": sum(1 for value in changes if value < 0),
        "pct_chg": round(sum(changes) / len(changes), 2) if changes else None,
        "updated_at": stamp,
        "segments": segment_stats,
        "hot_pool": _build_hot_pool(rows),
        "members": rows,
    }

    with _lock:
        _cache[board] = {"at": datetime.now(timezone.utc), "payload": payload}
    return payload
