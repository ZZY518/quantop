from __future__ import annotations

import logging
import os
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.data_sources.tencent_board_fund_client import (
    SHANGHAI_TZ,
    TencentBoardFundClient,
    current_session_minute,
)
from app.models.sector_fund import SectorFundBoard, SectorFundHotBoard, SectorFundMinute

logger = logging.getLogger(__name__)

BOARD_TYPES = ("industry", "concept", "area")
BOARD_TYPE_LABELS = {"industry": "行业", "concept": "概念", "area": "地区"}

SESSION_CUTOFFS = {"am": time(11, 30), "pm": time(15, 0)}
BOARD_DICT_TTL_DAYS = 7

# 人气板块：东财个股人气榜 Top100 → 腾讯板块归属聚合
HOT_RANK_LIMIT = 100
HOT_BOARD_TOP = 5
HOT_FETCH_WORKERS = 10
TENCENT_PLATE_URL = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/stockinfo/plateNew"

THS_PLATE_HOT_URL = "https://dq.10jqka.com.cn/fuyao/hot_list_data/out/hot_list/v1/plate"
THS_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148"
    ),
    "Referer": "https://eq.10jqka.com.cn/",
    "Accept": "application/json,text/plain,*/*",
}



def keep_days() -> int:
    try:
        return max(1, int(os.getenv("QUANTOP_SECTOR_FUND_KEEP_DAYS", "30")))
    except ValueError:
        return 30


def collect_workers() -> int:
    """并发抓取线程数（保守默认 8，避免对腾讯造成压力；可用 env 调）。"""
    try:
        return max(1, min(32, int(os.getenv("QUANTOP_SECTOR_FUND_WORKERS", "8"))))
    except ValueError:
        return 8


def local_now(now: datetime | None = None) -> datetime:
    return (now or datetime.now(SHANGHAI_TZ)).astimezone(SHANGHAI_TZ)


def is_collection_time(now: datetime | None = None) -> bool:
    return current_session_minute(now) is not None


# --------------------------------------------------------------------- 采集


def ensure_board_dictionary(
    db: Session, client: TencentBoardFundClient, force: bool = False
) -> dict[str, SectorFundBoard]:
    """板块字典：为空或过期时全量扫描一次腾讯 pt 代码区段。"""
    boards = {board.board_code: board for board in db.scalars(select(SectorFundBoard)).all()}
    stale = True
    if boards:
        newest = max(board.updated_at for board in boards.values() if board.updated_at)
        stale = (datetime.utcnow() - newest) > timedelta(days=BOARD_DICT_TTL_DAYS)
    if boards and not force and not stale:
        return boards

    from app.models.domain import Asset
    from app.services.concept_tag_service import _is_noise

    scanned = client.scan_boards()
    # 个股反查补全：腾讯概念 id 有 0204xxxx / 02GNxxxx 这种非连续编码，只靠代码段扫描会漏
    try:
        stock_codes = [
            f"{symbol.split('.')[1].lower()}{symbol.split('.')[0]}"
            for symbol in db.scalars(select(Asset.symbol).where(Asset.market == "CN")).all()
            if "." in symbol
        ]
        extra = client.scan_boards_from_stocks(stock_codes)
        seen_codes = {item["board_code"] for item in scanned}
        scanned = [*scanned, *[item for item in extra if item["board_code"] not in seen_codes]]
        logger.info("board dictionary scan: %s from quotes + %s from stocks", len(seen_codes), len(extra))
    except Exception as exc:  # noqa: BLE001
        logger.warning("stock-based board scan failed: %s", exc)

    if not scanned:
        logger.warning("board dictionary scan returned nothing; keeping existing %s boards", len(boards))
        return boards
    # 风格/资金类噪声板块不采（融资融券、深股通、昨日高振幅…）
    scanned = [item for item in scanned if not _is_noise(item["board_name"])]

    scanned_codes = {item["board_code"] for item in scanned}
    for code, board in boards.items():
        if code not in scanned_codes and board.active:
            board.active = False

    created = 0
    for item in scanned:
        code = item["board_code"]
        board = boards.get(code)
        if board is None:
            board = SectorFundBoard(
                board_code=code,
                board_name=item["board_name"],
                board_type=item["board_type"],
                source=client.source,
                active=True,
            )
            db.add(board)
            boards[code] = board
            created += 1
        else:
            if item["board_name"] and board.board_name != item["board_name"]:
                board.board_name = item["board_name"]
            if item["board_type"] and board.board_type != item["board_type"]:
                board.board_type = item["board_type"]
            board.active = True
    db.commit()
    logger.info("board dictionary refreshed: %s boards (%s new)", len(scanned), created)
    return boards


def _ensure_ths_boards(db: Session, rows: list[dict]) -> dict[str, SectorFundBoard]:
    """同花顺板块（按名字建字典，code = THS-名字）。"""
    boards = {board.board_code: board for board in db.scalars(select(SectorFundBoard)).all()}
    created = 0
    for row in rows:
        board = boards.get(row["board_code"])
        if board is None:
            board = SectorFundBoard(
                board_code=row["board_code"],
                board_name=row["board_name"],
                board_type=row["board_type"],
                source="ths",
                active=True,
            )
            db.add(board)
            boards[row["board_code"]] = board
            created += 1
        else:
            if board.board_name != row["board_name"]:
                board.board_name = row["board_name"]
            if board.board_type != row["board_type"]:
                board.board_type = row["board_type"]
            if board.source != "ths":
                board.source = "ths"
            board.active = True
    if created:
        db.commit()
    return boards



def _collect_from_ths(db: Session, local: datetime, slot: time) -> dict:
    """腾讯不可用时的兜底：同花顺概念/行业资金流快照（净额口径）。"""
    try:
        from app.data_sources.ths_board_fund_client import ThsBoardFundClient

        rows = ThsBoardFundClient().get_board_fund_flow()
    except Exception as exc:  # noqa: BLE001
        logger.warning("ths board fund flow failed (%s)", exc)
        return {"status": "failed", "reason": f"tencent and ths both failed: {exc}"}
    if not rows:
        return {"status": "failed", "reason": "ths returned no rows"}

    _ensure_ths_boards(db, rows)
    for row in rows:
        row["source"] = "tencent"  # 同花顺兜底数据也归到主口径，避免出现两套排行
    inserted = _write_minute_rows(db, local.date(), slot, rows)
    return {
        "status": "collected",
        "source": "ths_fallback",
        "at": local.isoformat(),
        "trade_date": local.date().isoformat(),
        "boards": len(rows),
        "inserted": inserted,
    }


def _write_minute_rows(
    db: Session, trade_date: date, slot: time, rows: list[dict]
) -> int:
    existing = {
        (row[0], row[1])
        for row in db.execute(
            select(SectorFundMinute.board_code, SectorFundMinute.minute).where(
                SectorFundMinute.trade_date == trade_date, SectorFundMinute.minute == slot
            )
        ).all()
    }
    payload: list[dict] = []
    for row in rows:
        if (row["board_code"], slot) in existing:
            continue
        payload.append(
            {
                "board_code": row["board_code"],
                "board_name": row["board_name"],
                "board_type": row["board_type"],
                "trade_date": trade_date,
                "minute": slot,
                "price": row.get("price"),
                "pct_change": row.get("pct_change"),
                "main_net": row.get("main_net"),
                "super_net": row.get("super_net"),
                "big_net": row.get("big_net"),
                "normal_net": row.get("normal_net"),
                "small_net": row.get("small_net"),
                "main_in": row.get("main_in"),
                "main_out": row.get("main_out"),
                "source": row.get("source", "ths"),
                "created_at": datetime.utcnow(),
            }
        )
    if not payload:
        return 0
    for start in range(0, len(payload), 2000):
        db.bulk_insert_mappings(SectorFundMinute, payload[start : start + 2000])
    db.commit()
    return len(payload)


def collect_intraday(
    now: datetime | None = None,
    force: bool = False,
    client: TencentBoardFundClient | None = None,
) -> dict:
    """板块分钟资金流：优先腾讯（五档，数值与App同量级），失败回退同花顺快照。"""
    local = local_now(now)
    slot = current_session_minute(local)
    if slot is None and not force:
        return {"status": "skipped", "reason": "outside trading session", "at": local.isoformat()}
    if slot is None:
        slot = local.time().replace(second=0, microsecond=0)

    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        # ---- 1) 腾讯（主源：五档 + 全天分钟序列，数值与同花顺App/东财同量级）----
        client = client or TencentBoardFundClient(workers=collect_workers())
        boards = ensure_board_dictionary(db, client)
        if not boards:
            return {"status": "failed", "reason": "empty board dictionary"}

        codes = [board.board_code for board in boards.values() if board.active and not board.board_code.startswith("THS-")]
        quotes = client.get_quotes(codes)
        pre_closes = {code: item["pre_close"] for code, item in quotes.items() if item.get("pre_close")}
        name_map = {code: item["board_name"] for code, item in quotes.items() if item.get("board_name")}

        series_map = client.get_boards_series(codes)
        if not series_map:
            return _collect_from_ths(db, local, slot)

        trade_date = max(item["trade_date"] for item in series_map.values())

        rows_out: list[dict] = []
        for code, payload_series in series_map.items():
            board = boards.get(code)
            if board is None:
                continue
            name = name_map.get(code) or board.board_name
            # 腾讯为主源：一律存在腾讯自己的板块 code 下，不再映射到同花顺 code
            target_code = code
            pre_close = pre_closes.get(code)
            for point in payload_series["points"]:
                if slot is not None and point["minute"] > slot:
                    continue
                price = point.get("price")
                pct_change = None
                if price is not None and pre_close:
                    pct_change = (price / pre_close - 1) * 100
                rows_out.append(
                    {
                        "board_code": target_code,
                        "board_name": name,
                        "board_type": board.board_type,
                        "minute": point["minute"],
                        "price": price,
                        "pct_change": pct_change,
                        "main_net": point.get("main_net"),
                        "super_net": point.get("super_net"),
                        "big_net": point.get("big_net"),
                        "normal_net": point.get("normal_net"),
                        "small_net": point.get("small_net"),
                        "main_in": point.get("main_in"),
                        "main_out": point.get("main_out"),
                        "source": "tencent",
                    }
                )

        inserted = 0
        updated = 0
        if rows_out:
            existing_rows = db.execute(
                select(
                    SectorFundMinute.id,
                    SectorFundMinute.board_code,
                    SectorFundMinute.minute,
                    SectorFundMinute.price,
                    SectorFundMinute.pct_change,
                    SectorFundMinute.main_net,
                    SectorFundMinute.super_net,
                    SectorFundMinute.big_net,
                    SectorFundMinute.normal_net,
                    SectorFundMinute.small_net,
                    SectorFundMinute.main_in,
                    SectorFundMinute.main_out,
                ).where(SectorFundMinute.trade_date == trade_date)
            ).all()
            existing = {(row[1], row[2]): row for row in existing_rows}

            def _num(value):
                return None if value is None else float(value)

            new_rows: list[dict] = []
            updates: list[dict] = []
            for row in rows_out:
                key = (row["board_code"], row["minute"])
                fresh = (
                    row["price"],
                    row["pct_change"],
                    row["main_net"],
                    row["super_net"],
                    row["big_net"],
                    row["normal_net"],
                    row["small_net"],
                    row["main_in"],
                    row["main_out"],
                )
                old_row = existing.get(key)
                if old_row is None:
                    new_rows.append(
                        {
                            "board_code": row["board_code"],
                            "board_name": row["board_name"],
                            "board_type": row["board_type"],
                            "trade_date": trade_date,
                            "minute": row["minute"],
                            "price": row["price"],
                            "pct_change": row["pct_change"],
                            "main_net": row["main_net"],
                            "super_net": row["super_net"],
                            "big_net": row["big_net"],
                            "normal_net": row["normal_net"],
                            "small_net": row["small_net"],
                            "main_in": row["main_in"],
                            "main_out": row["main_out"],
                            "source": "tencent",
                            "created_at": datetime.utcnow(),
                        }
                    )
                    continue
                old_values = tuple(_num(value) for value in old_row[3:])
                fresh_values = tuple(_num(value) for value in fresh)
                if old_values == fresh_values:
                    continue
                # 上游会先给全 0、稍后补上细项（或修正数值）→ 已有行按新值覆盖
                updates.append(
                    {
                        "id": old_row[0],
                        "price": row["price"],
                        "pct_change": row["pct_change"],
                        "main_net": row["main_net"],
                        "super_net": row["super_net"],
                        "big_net": row["big_net"],
                        "normal_net": row["normal_net"],
                        "small_net": row["small_net"],
                        "main_in": row["main_in"],
                        "main_out": row["main_out"],
                    }
                )

            if new_rows:
                for index in range(0, len(new_rows), 2000):
                    db.bulk_insert_mappings(SectorFundMinute, new_rows[index : index + 2000])
                inserted = len(new_rows)
            if updates:
                for index in range(0, len(updates), 2000):
                    db.bulk_update_mappings(SectorFundMinute, updates[index : index + 2000])
                updated = len(updates)
            if inserted or updated:
                db.commit()

        return {
            "status": "collected",
            "source": "tencent",
            "at": local.isoformat(),
            "trade_date": trade_date.isoformat(),
            "boards": len(series_map),
            "inserted": inserted,
            "updated": updated,
        }
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.exception("sector fund intraday collection failed")
        return {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}
    finally:
        db.close()


def purge_old_data(db: Session | None = None, days: int | None = None) -> dict:
    """清理超过保留期的分钟数据。"""
    owned = db is None
    if db is None:
        from app.core.database import SessionLocal

        db = SessionLocal()
    try:
        cutoff = date.today() - timedelta(days=days if days is not None else keep_days())
        result = db.execute(delete(SectorFundMinute).where(SectorFundMinute.trade_date < cutoff))
        db.commit()
        return {"status": "purged", "before": cutoff.isoformat(), "deleted": result.rowcount or 0}
    finally:
        if owned:
            db.close()



# --------------------------------------------------------------------- 人气板块


def _tencent_code(symbol: str) -> str:
    """000158.SZ -> sz000158"""
    parts = str(symbol or "").split(".")
    if len(parts) != 2:
        return str(symbol or "").lower()
    return f"{parts[1].lower()}{parts[0]}"



def fetch_ths_hot_boards(limit: int = 20) -> list[dict]:
    """同花顺板块人气榜（概念 + 行业），返回 [{name, rate, order, tag, board_type}]。"""
    import requests

    http = requests.Session()
    http.trust_env = False
    http.headers.update(THS_HEADERS)
    result: list[dict] = []
    for plate_type, board_type in (("concept", "concept"), ("industry", "industry")):
        try:
            response = http.get(
                THS_PLATE_HOT_URL,
                params={"type": plate_type, "list_type": "normal", "stock_type": "a"},
                timeout=12,
            )
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            logger.warning("ths hot plate fetch failed (%s): %s", plate_type, exc)
            continue
        if payload.get("status_code") != 0:
            continue
        for item in ((payload.get("data") or {}).get("plate_list") or [])[:limit]:
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            try:
                rate = float(item.get("rate") or 0)
            except (TypeError, ValueError):
                rate = 0.0
            result.append(
                {
                    "name": name,
                    "board_type": board_type,
                    "rate": rate,
                    "order": int(item.get("order") or 0),
                    "tag": str(item.get("tag") or ""),
                    "hot_tag": str(item.get("hot_tag") or ""),
                    "pct_change": item.get("rise_and_fall"),
                }
            )
    return result


def _boards_of_stock(session: "object", code: str) -> list[tuple[str, str, str]]:
    try:
        response = session.get(TENCENT_PLATE_URL, params={"code": code}, timeout=10)  # type: ignore[attr-defined]
        if response.status_code != 200:
            return []
        data = response.json().get("data") or {}
    except Exception:  # noqa: BLE001
        return []
    result: list[tuple[str, str, str]] = []
    for key, board_type in (("concept", "concept"), ("plate", "industry"), ("area", "area")):
        for item in data.get(key) or []:
            board_id = str(item.get("id") or "")
            name = str(item.get("name") or "")
            if board_id and name:
                result.append((board_id, name, board_type))
    return result


def _hot_boards_from_eastmoney(known: dict[str, tuple[str, str]], rank_limit: int) -> list[tuple[str, int]]:
    """兜底：东财个股人气榜 Top100 → 腾讯板块归属计数。"""
    from concurrent.futures import ThreadPoolExecutor

    import requests

    from app.data_sources.eastmoney_hot_rank_client import EastmoneyHotRankClient
    from app.services.concept_tag_service import _is_noise

    rows = EastmoneyHotRankClient().get_hot_rank(limit=rank_limit)
    codes = [_tencent_code(row["symbol"]) for row in rows]

    http = requests.Session()
    http.trust_env = False
    http.headers.update(
        {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124 Safari/537.36",
            "Referer": "https://gu.qq.com/",
        }
    )
    with ThreadPoolExecutor(max_workers=HOT_FETCH_WORKERS) as pool:
        boards_per_stock = list(pool.map(lambda code: _boards_of_stock(http, code), codes))

    counts: dict[str, int] = {}
    for boards in boards_per_stock:
        seen: set[str] = set()
        for board_id, name, _board_type in boards:
            if board_id in seen or _is_noise(name) or board_id not in known:
                continue
            seen.add(board_id)
            counts[board_id] = counts.get(board_id, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def collect_hot_boards(
    session_name: str = "pm",
    top: int = HOT_BOARD_TOP,
    rank_limit: int = HOT_RANK_LIMIT,
    now: datetime | None = None,
) -> dict:
    """当日人气板块：优先同花顺板块人气榜（概念/行业），不足时用东财个股人气聚合兜底。"""
    local = local_now(now)
    trade_date = local.date()

    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        boards = db.scalars(select(SectorFundBoard)).all()
        known = {board.board_code: (board.board_name, board.board_type) for board in boards}
        by_name: dict[str, str] = {}
        for board in sorted(boards, key=lambda item: (item.board_type != "concept", item.board_code)):
            by_name.setdefault(board.board_name, board.board_code)

        ranked: list[tuple[str, int]] = []
        sources: list[str] = []
        seen: set[str] = set()

        ths_rows = fetch_ths_hot_boards(limit=30)
        for row in ths_rows:
            code = by_name.get(row["name"])
            if code is None or code in seen:
                continue
            seen.add(code)
            ranked.append((code, int(row["rate"])))
            sources.append(f"ths:{row['board_type']}:{row['order']}:{row['tag']}")
            if len(ranked) >= top:
                break

        if len(ranked) < top:
            try:
                for code, hits in _hot_boards_from_eastmoney(known, rank_limit):
                    if code in seen:
                        continue
                    seen.add(code)
                    ranked.append((code, hits))
                    sources.append("em_stock_rank")
                    if len(ranked) >= top:
                        break
            except Exception as exc:  # noqa: BLE001
                logger.warning("eastmoney hot fallback failed: %s", exc)

        db.execute(
            delete(SectorFundHotBoard).where(
                SectorFundHotBoard.trade_date == trade_date,
                SectorFundHotBoard.session == session_name,
            )
        )
        for index, (board_code, hits) in enumerate(ranked, start=1):
            board_name, board_type = known.get(board_code, (board_code, "concept"))
            db.add(
                SectorFundHotBoard(
                    trade_date=trade_date,
                    session=session_name,
                    rank=index,
                    board_code=board_code,
                    board_name=board_name,
                    board_type=board_type,
                    hit_count=int(hits),
                )
            )
        db.commit()
        return {
            "status": "collected",
            "trade_date": trade_date.isoformat(),
            "session": session_name,
            "ths_candidates": len(ths_rows),
            "boards": [
                {
                    "rank": index,
                    "board_code": code,
                    "board_name": known.get(code, (code, ""))[0],
                    "score": hits,
                    "source": sources[index - 1] if index - 1 < len(sources) else "",
                }
                for index, (code, hits) in enumerate(ranked, start=1)
            ],
        }
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.exception("hot board collection failed")
        return {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}
    finally:
        db.close()


def latest_hot_boards(db: Session, trade_date: date, session_name: str, limit: int = HOT_BOARD_TOP) -> list[dict]:
    rows = db.scalars(
        select(SectorFundHotBoard)
        .where(
            SectorFundHotBoard.trade_date == trade_date,
            SectorFundHotBoard.session == session_name,
        )
        .order_by(SectorFundHotBoard.rank)
        .limit(limit)
    ).all()
    return [
        {
            "rank": row.rank,
            "board_code": row.board_code,
            "board_name": row.board_name,
            "board_type": row.board_type,
            "hit_count": row.hit_count,
        }
        for row in rows
    ]



def purge_inactive_boards(db: Session | None = None) -> dict:
    """删掉已下线（噪声/消失）板块的分钟数据。"""
    owned = db is None
    if db is None:
        from app.core.database import SessionLocal

        db = SessionLocal()
    try:
        active_codes = list(db.scalars(select(SectorFundBoard.board_code).where(SectorFundBoard.active)).all())
        if not active_codes:
            return {"status": "skipped", "reason": "no active boards"}
        result = db.execute(
            delete(SectorFundMinute).where(SectorFundMinute.board_code.not_in(active_codes))
        )
        db.commit()
        return {"status": "purged_inactive", "deleted": result.rowcount or 0}
    finally:
        if owned:
            db.close()


# --------------------------------------------------------------------- 查询



def primary_source(db: Session, trade_date: date | None) -> str:
    """同一交易日以覆盖分钟数更多的口径为准（腾讯优先，同花顺兜底）。"""
    if trade_date is None:
        return "ths"
    counts = {row[0]: row[1] for row in db.execute(
        select(SectorFundMinute.source, func.count(func.distinct(SectorFundMinute.minute)))
        .where(SectorFundMinute.trade_date == trade_date)
        .group_by(SectorFundMinute.source)
    ).all()}
    ths_minutes = counts.get("ths", 0)
    tx_minutes = counts.get("tencent", 0)
    if ths_minutes == 0 and tx_minutes == 0:
        return "tencent"
    return "tencent" if tx_minutes >= ths_minutes else "ths"




DEFAULT_ALIASES = {
    "存储器": "存储",
    "人工智能": "AI 应用",
    "共封装光模块(CPO）": "CPO",
    "共封装光模块(CPO)": "CPO",
    "共封装光学(CPO)": "CPO",
}


def display_board_name(name: str) -> str:
    """展示用板块名（太长的官方名换成短名）。env: QUANTOP_SECTOR_FUND_ALIASES="原名=显示名,原名2=显示名2" """
    aliases = dict(DEFAULT_ALIASES)
    raw = os.getenv("QUANTOP_SECTOR_FUND_ALIASES", "")
    for pair in raw.split(","):
        if "=" in pair:
            key, value = pair.split("=", 1)
            if key.strip() and value.strip():
                aliases[key.strip()] = value.strip()
    return aliases.get(name, name)


def watch_keywords() -> list[str]:
    """常驻关注板块（不管排名都画）：env 逗号分隔关键词。"""
    raw = os.getenv("QUANTOP_SECTOR_FUND_WATCH", "CPO,存储,国产算力")
    return [item.strip() for item in raw.split(",") if item.strip()]


def watch_boards_per_keyword() -> int:
    try:
        return max(1, min(5, int(os.getenv("QUANTOP_SECTOR_FUND_WATCH_PER_KEYWORD", "1"))))
    except ValueError:
        return 1


def resolve_watch_codes(db: Session, trade_date: date, source: str, cutoff: time) -> list[str]:
    """按关键词找板块；取每个关键词当前净额绝对值最大的若干个。"""
    keywords = watch_keywords()
    if not keywords:
        return []
    minute = _latest_minute(db, trade_date, None, cutoff, source)
    if minute is None:
        return []
    rows = db.execute(
        select(SectorFundMinute.board_code, SectorFundMinute.board_name, SectorFundMinute.main_net).where(
            SectorFundMinute.trade_date == trade_date,
            SectorFundMinute.source == source,
            SectorFundMinute.minute == minute,
        )
    ).all()
    catalogue = [
        (code, name, float(value))
        for code, name, value in rows
        if value is not None and name
    ]

    per_keyword = watch_boards_per_keyword()
    picked: list[str] = []
    for keyword in keywords:
        matches = [item for item in catalogue if keyword in item[1]]
        if not matches and len(keyword) >= 4:
            tokens = [keyword[index : index + 2] for index in range(0, len(keyword), 2)]
            matches = [item for item in catalogue if any(token and token in item[1] for token in tokens)]
        matches.sort(key=lambda item: -abs(item[2]))
        for code, _name, _value in matches[:per_keyword]:
            if code not in picked:
                picked.append(code)
    return picked


def available_dates(db: Session, limit: int = 20) -> list[date]:
    rows = db.scalars(
        select(SectorFundMinute.trade_date)
        .distinct()
        .order_by(SectorFundMinute.trade_date.desc())
        .limit(limit)
    ).all()
    return list(rows)


def recent_date_options(days_back: int = 7, today: date | None = None) -> list[date]:
    """板块资金日期选项：当前日期及往前 days_back 个自然日，新的在前。"""
    if days_back < 0:
        raise ValueError("days_back must not be negative")
    base = today or local_now().date()
    return [base - timedelta(days=offset) for offset in range(days_back + 1)]


def _latest_minute(
    db: Session, trade_date: date, board_type: str | None, cutoff: time | None, source: str | None = None
) -> time | None:
    stmt = select(func.max(SectorFundMinute.minute)).where(SectorFundMinute.trade_date == trade_date)
    if source:
        stmt = stmt.where(SectorFundMinute.source == source)
    if board_type:
        stmt = stmt.where(SectorFundMinute.board_type == board_type)
    if cutoff is not None:
        stmt = stmt.where(SectorFundMinute.minute <= cutoff)
    return db.scalar(stmt)


def latest_rank(
    db: Session,
    trade_date: date | None = None,
    board_type: str | None = None,
    cutoff: time | None = None,
    limit: int = 10,
) -> dict:
    """某一分钟的主力净额排行（默认取最新一分钟）。"""
    if trade_date is None:
        trade_date = db.scalar(select(func.max(SectorFundMinute.trade_date)))
    if trade_date is None:
        return {"trade_date": None, "minute": None, "inflow": [], "outflow": []}

    source = primary_source(db, trade_date)
    minute = _latest_minute(db, trade_date, board_type, cutoff, source)
    if minute is None:
        return {"trade_date": trade_date.isoformat(), "minute": None, "inflow": [], "outflow": []}

    stmt = select(SectorFundMinute).where(
        SectorFundMinute.trade_date == trade_date,
        SectorFundMinute.minute == minute,
        SectorFundMinute.source == source,
    )
    if board_type:
        stmt = stmt.where(SectorFundMinute.board_type == board_type)
    rows = db.scalars(stmt).all()
    rows.sort(key=lambda row: row.main_net if row.main_net is not None else Decimal(0), reverse=True)

    def serialize(row: SectorFundMinute) -> dict:
        return {
            "board_code": row.board_code,
            "board_name": display_board_name(row.board_name),
            "board_type": row.board_type,
            "minute": row.minute.strftime("%H:%M"),
            "pct_change": float(row.pct_change) if row.pct_change is not None else None,
            "main_net": float(row.main_net) if row.main_net is not None else None,
            "super_net": float(row.super_net) if row.super_net is not None else None,
            "big_net": float(row.big_net) if row.big_net is not None else None,
            "normal_net": float(row.normal_net) if row.normal_net is not None else None,
            "small_net": float(row.small_net) if row.small_net is not None else None,
        }

    inflow = [serialize(row) for row in rows[:limit]]
    outflow = [serialize(row) for row in rows[-limit:][::-1]]
    return {
        "trade_date": trade_date.isoformat(),
        "minute": minute.strftime("%H:%M"),
        "inflow": inflow,
        "outflow": outflow,
    }


def trading_slots() -> list[time]:
    """全天分钟刻度：09:30-11:30 + 13:00-15:00（固定 242 个槽位，不随已采集数据伸缩）。"""
    slots: list[time] = []
    cursor = datetime.combine(date.today(), time(9, 30))
    end_am = datetime.combine(date.today(), time(11, 30))
    while cursor <= end_am:
        slots.append(cursor.time())
        cursor += timedelta(minutes=1)
    cursor = datetime.combine(date.today(), time(13, 0))
    end_pm = datetime.combine(date.today(), time(15, 0))
    while cursor <= end_pm:
        slots.append(cursor.time())
        cursor += timedelta(minutes=1)
    return slots


def _board_slots(db: Session, trade_date: date, cutoff: time | None, source: str | None = None, full_day: bool = False) -> list[time]:
    if full_day:
        slots = trading_slots()
        if cutoff is not None:
            slots = [slot for slot in slots if slot <= cutoff]
        return slots
    stmt = select(SectorFundMinute.minute).where(SectorFundMinute.trade_date == trade_date)
    if source:
        stmt = stmt.where(SectorFundMinute.source == source)
    stmt = stmt.distinct()
    if cutoff is not None:
        stmt = stmt.where(SectorFundMinute.minute <= cutoff)
    return sorted(db.scalars(stmt).all())


def intraday_series(
    db: Session,
    trade_date: date | None = None,
    board_type: str | None = None,
    codes: list[str] | None = None,
    cutoff: time | None = None,
    limit: int = 10,
    include_codes: list[str] | None = None,
    full_day: bool = False,
) -> dict:
    """日内资金曲线：默认取最新一分钟净额 Top N（流入 + 流出），include_codes 里的板块一定包含。"""
    if trade_date is None:
        trade_date = db.scalar(select(func.max(SectorFundMinute.trade_date)))
    if trade_date is None:
        return {"trade_date": None, "minute": None, "slots": [], "series": [], "rank": None}

    source = primary_source(db, trade_date)
    rank = latest_rank(db, trade_date, board_type, cutoff, limit)
    selected = [row["board_code"] for row in rank["inflow"] + rank["outflow"]]
    if codes:
        selected = list(dict.fromkeys([*codes, *selected]))
    if include_codes:
        selected = list(dict.fromkeys([*selected, *include_codes]))

    slots = _board_slots(db, trade_date, cutoff, source, full_day=full_day)
    slot_labels = [slot.strftime("%H:%M") for slot in slots]
    index_of = {slot: idx for idx, slot in enumerate(slots)}

    stmt = select(SectorFundMinute).where(
        SectorFundMinute.trade_date == trade_date,
        SectorFundMinute.board_code.in_(selected),
        SectorFundMinute.source == source,
    )
    if cutoff is not None:
        stmt = stmt.where(SectorFundMinute.minute <= cutoff)
    rows = db.scalars(stmt).all()

    grouped: dict[str, dict] = {}
    for row in rows:
        bucket = grouped.setdefault(
            row.board_code,
            {
                "board_code": row.board_code,
                "board_name": display_board_name(row.board_name),
                "board_type": row.board_type,
                "points": [None] * len(slots),
            },
        )
        position = index_of.get(row.minute)
        if position is None:
            continue
        bucket["points"][position] = {
            "main_net": float(row.main_net) if row.main_net is not None else None,
            "super_net": float(row.super_net) if row.super_net is not None else None,
            "big_net": float(row.big_net) if row.big_net is not None else None,
            "price": float(row.price) if row.price is not None else None,
            "pct_change": float(row.pct_change) if row.pct_change is not None else None,
        }

    inflow_codes = [row["board_code"] for row in rank["inflow"]]
    outflow_codes = [row["board_code"] for row in rank["outflow"]]
    ordered = [code for code in [*inflow_codes, *outflow_codes, *selected] if code in grouped]
    series = []
    for code in dict.fromkeys(ordered):
        bucket = grouped[code]
        bucket["direction"] = "inflow" if code in inflow_codes else "outflow"
        series.append(bucket)

    return {
        "trade_date": trade_date.isoformat(),
        "minute": rank["minute"],
        "slots": slot_labels,
        "series": series,
        "rank": rank,
    }


def video_payload(
    db: Session,
    trade_date: date | None,
    session: str = "pm",
    top: int = 10,
    board_type: str | None = None,
) -> dict:
    """给渲染页用的数据：时间刻度按全天，午盘只画到 11:30，收盘接着 11:30 往下走。"""
    cutoff = SESSION_CUTOFFS.get(session, SESSION_CUTOFFS["pm"])
    if trade_date is None:
        trade_date = db.scalar(select(func.max(SectorFundMinute.trade_date)))
    empty = {
        "trade_date": trade_date.isoformat() if trade_date else None,
        "session": session,
        "minute": None,
        "slots": [],
        "inflow": [],
        "outflow": [],
        "hot": [],
        "animate_from": "09:30",
        "board_type": board_type,
    }
    if trade_date is None:
        return empty

    # Query path must stay read-only. Hot-board snapshots are archived by the
    # scheduled collector; a missing snapshot is simply an empty decoration,
    # never a reason to fetch today's live ranking into a historical date.
    hot_rows = latest_hot_boards(db, trade_date, session)
    if board_type:
        hot_rows = [row for row in hot_rows if row["board_type"] == board_type]

    source = primary_source(db, trade_date)
    name_stmt = select(SectorFundMinute.board_name, SectorFundMinute.board_code).where(
        SectorFundMinute.trade_date == trade_date, SectorFundMinute.source == source
    )
    if board_type:
        name_stmt = name_stmt.where(SectorFundMinute.board_type == board_type)
    name_to_code = {row[0]: row[1] for row in db.execute(name_stmt.distinct()).all()}
    hot_codes = [name_to_code[row["board_name"]] for row in hot_rows if row["board_name"] in name_to_code]
    watch_codes = [code for code in resolve_watch_codes(db, trade_date, source, cutoff) if code in name_to_code.values()]

    # 截止时刻的全量主力净额：定 Top 榜方向 + 人气/关注并入后的两侧条数对齐
    cutoff_minute = _latest_minute(db, trade_date, board_type, cutoff, source)
    cutoff_values: dict[str, float] = {}
    if cutoff_minute is not None:
        cutoff_values = {
            code: float(value)
            for code, value in db.execute(
                select(SectorFundMinute.board_code, SectorFundMinute.main_net).where(
                    SectorFundMinute.trade_date == trade_date,
                    SectorFundMinute.source == source,
                    SectorFundMinute.minute == cutoff_minute,
                    SectorFundMinute.main_net.is_not(None),
                )
            ).all()
        }

    # 只保留当天有分钟序列的板块，避免补齐时挑到没有曲线的空板块
    known_stmt = select(SectorFundMinute.board_code).where(
        SectorFundMinute.trade_date == trade_date, SectorFundMinute.source == source
    )
    if board_type:
        known_stmt = known_stmt.where(SectorFundMinute.board_type == board_type)
    known_codes = {code for (code,) in db.execute(known_stmt.distinct()).all()}
    cutoff_values = {code: value for code, value in cutoff_values.items() if code in known_codes}
    ranked_desc = sorted(cutoff_values, key=lambda code: -cutoff_values[code])
    positives = [code for code in ranked_desc if cutoff_values[code] >= 0]
    negatives = [code for code in ranked_desc if cutoff_values[code] < 0]
    inflow_list = positives[:top]
    outflow_list = negatives[-top:][::-1]

    # 人气/关注板块按当前净额正负并入对应面板（不都压在某一侧）
    for code in [*hot_codes, *watch_codes]:
        if code not in cutoff_values:
            continue
        if cutoff_values[code] >= 0:
            if code not in inflow_list:
                inflow_list.append(code)
        elif code not in outflow_list:
            outflow_list.append(code)

    # 两侧条数对齐：短的一侧用后续排名补齐，避免「人气/关注全在流出」导致 14 vs 10
    target = max(len(inflow_list), len(outflow_list))
    used = set(inflow_list) | set(outflow_list)
    for code in positives:
        if len(inflow_list) >= target:
            break
        if code not in used:
            inflow_list.append(code)
            used.add(code)
    for code in reversed(negatives):
        if len(outflow_list) >= target:
            break
        if code not in used:
            outflow_list.append(code)
            used.add(code)
    inflow_list.sort(key=lambda code: -cutoff_values[code])
    outflow_list.sort(key=lambda code: cutoff_values[code])
    include_codes = list(dict.fromkeys([*inflow_list, *outflow_list]))

    # 全天分钟刻度 + 全天曲线
    full = intraday_series(
        db,
        trade_date,
        board_type=board_type,
        cutoff=None,
        limit=top,
        include_codes=include_codes,
        full_day=True,
    )
    # 截止 11:30 / 15:00 的排行（用来定 Top 榜和人气的方向）；刻度固定全天，午盘只走到 11:30
    stopped = intraday_series(
        db,
        trade_date,
        board_type=board_type,
        cutoff=cutoff,
        limit=top,
        include_codes=include_codes,
        full_day=True,
    )
    if not full["series"] or not stopped["series"]:
        return empty

    slots = full["slots"]
    cut_index = len(slots) - 1
    cut_label = cutoff.strftime("%H:%M")
    for index, label in enumerate(slots):
        if label > cut_label:
            cut_index = max(0, index - 1)
            break

    series_by_code = {item["board_code"]: item for item in full["series"]}

    def value_at(item: dict, index: int) -> float:
        for position in range(min(index, len(item["points"]) - 1), -1, -1):
            point = item["points"][position]
            if point and point.get("main_net") is not None:
                return float(point["main_net"])
        return 0.0

    def pack(code: str) -> dict:
        item = series_by_code[code]
        points = [point["main_net"] if point else None for point in item["points"]]
        if session == "am":
            # 午盘：11:30 之后不画
            points = [value if index <= cut_index else None for index, value in enumerate(points)]
        return {
            "board_code": code,
            "board_name": display_board_name(item["board_name"]),
            "board_type": item["board_type"],
            "main_net": value_at(item, cut_index),
            "hot": code in hot_codes,
            "watch": code in watch_codes,
            "points": points,
        }

    inflow_codes = [code for code in inflow_list if code in series_by_code]
    outflow_codes = [code for code in outflow_list if code in series_by_code]

    return {
        "trade_date": full["trade_date"],
        "session": session,
        "minute": stopped["minute"],
        "slots": slots,
        "inflow": [pack(code) for code in inflow_codes],
        "outflow": [pack(code) for code in outflow_codes],
        "hot": [
            {"rank": row["rank"], "board_code": row["board_code"], "board_name": row["board_name"], "hit_count": row["hit_count"]}
            for row in hot_rows
        ],
        # 收盘版也从 09:30 开始画（全天 20s）
        "animate_from": "09:30",
        "board_type": board_type,
    }


def collect_and_report(now: datetime | None = None) -> dict:
    """调度入口：交易时段采集 + 收盘后清理。"""
    result = collect_intraday(now)
    local = local_now(now)
    if local.hour == 15 and local.minute >= 5:
        result["purge"] = purge_old_data()
    return result


CARD_ACCOUNT = "资金流研习社"
CARD_DISCLAIMER = (
    "主力净流入 = 超大单 + 大单（板块口径，公开数据整理）。"
    "盘中数据会变，收盘以最终快照为准。仅为数据记录，不构成投资建议。"
)


def _yi(value: float) -> str:
    return f"{value / 1e8:+.1f} 亿"


def deliverable_caption(payload: dict, session: str, top: int = 5) -> str:
    """和 scripts/sector_fund_card.py 同一套口径的发布文案（网页端兜底用）。"""
    inflow = [row for row in payload.get("inflow", []) if row.get("board_type") != "area"][:top]
    outflow = [row for row in payload.get("outflow", []) if row.get("board_type") != "area"][:top]
    day = str(payload.get("trade_date") or "")
    label = "午盘" if session == "am" else "收盘"
    minute = payload.get("minute") or ("11:30" if session == "am" else "15:00")
    in_sum = sum(row["main_net"] for row in inflow)
    out_sum = sum(row["main_net"] for row in outflow)
    top_in = "、".join(row["board_name"] for row in inflow[:2]) or "—"
    top_out = "、".join(row["board_name"] for row in outflow[:2]) or "—"
    word = "上午" if session == "am" else "全天"
    head = f"{word}主力：钱在往 {top_in} 挤，{top_out} 这条线在被卖"
    detail = (
        f"净流入 Top{len(inflow)} 合计 {in_sum / 1e8:+.0f} 亿，"
        f"净流出 Top{len(outflow)} 合计 {out_sum / 1e8:+.0f} 亿。"
    )
    ins = "、".join(f"{row['board_name']} {_yi(row['main_net'])}" for row in inflow)
    outs = "、".join(f"{row['board_name']} {_yi(row['main_net'])}" for row in outflow)
    return (
        f"{day[5:]} {label}资金｜{day} {minute} 快照\n\n"
        f"{head}\n{detail}\n\n"
        f"净流入：{ins}\n"
        f"净流出：{outs}\n\n"
        f"口径：{CARD_DISCLAIMER}\n"
        f"@{CARD_ACCOUNT}｜每天 11:35 / 15:10 更新"
    )
