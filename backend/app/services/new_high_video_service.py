from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import Job
from app.models.sync_log import SyncTaskLog
from app.services.new_high_service import list_new_highs, resolve_buy_date


def run_new_high_video_task(db: Session, log_id: int, payload: dict) -> dict:
    """每日新高 → 批量建视频任务。payload 控制筛选与出片参数。"""
    raw_days = int(payload.get("days") if payload.get("days") is not None else 20)
    days = 0 if raw_days <= 0 else max(2, min(250, raw_days))
    basis = str(payload.get("basis") or "close")
    max_videos = max(1, min(20, int(payload.get("max_videos") or 5)))
    min_break = float(payload.get("min_break_pct") or 0.0)
    lookback = max(5, min(250, int(payload.get("lookback_trading_days") or 60)))
    video_seconds = max(5, min(120, int(payload.get("video_seconds") or 30)))
    quality = str(payload.get("quality") or "1080")
    theme = str(payload.get("theme") or "dark")

    _progress(db, log_id, 0, 1, f"筛 {days} 日新高（{basis} 口径）")
    screen = list_new_highs(db, days=days, basis=basis, limit=max_videos * 4)
    as_of = screen.get("as_of")
    if not as_of:
        _finish(db, log_id, "库里没有日线数据，先跑一次同步任务")
        return {"created": 0, "reason": "no bars"}

    # 同一天、同一只票不要重复出片
    created_symbols = _symbols_with_jobs_since(db, date.today() - timedelta(days=1))
    picked = [
        hit
        for hit in screen["hits"]
        if hit["symbol"] not in created_symbols and float(hit.get("break_pct") or 0) >= min_break
    ][:max_videos]

    if not picked:
        _finish(db, log_id, f"{as_of} 新高 {screen['count']} 只，均已生成过视频或无满足条件的标的")
        return {"created": 0, "as_of": as_of, "hits": screen["count"]}

    from app.services.job_service import create_job

    jobs: list[dict] = []
    for index, hit in enumerate(picked, start=1):
        buy_date = resolve_buy_date(db, hit["symbol"], lookback)
        if buy_date is None:
            continue
        job = create_job(
            db,
            "render_video",
            {
                "symbol": hit["symbol"],
                "buy_date": str(buy_date),
                "video_seconds": video_seconds,
                "quality": quality,
                "theme": theme,
                "source": "new_high",
                "badge": _badge_for(days),
                "as_of": as_of,
                "break_pct": hit.get("break_pct"),
            },
        )
        jobs.append({"id": job.id, "symbol": hit["symbol"], "buy_date": str(buy_date)})
        _progress(db, log_id, index, len(picked), f"已建任务 {index}/{len(picked)}：{hit['symbol']}")

    _finish(db, log_id, f"{as_of} 新高 {screen['count']} 只，已提交 {len(jobs)} 个视频任务")
    return {"created": len(jobs), "as_of": as_of, "hits": screen["count"], "jobs": jobs}


def _badge_for(days: int) -> str:
    if days <= 0:
        return "历史新高"
    if days <= 22:
        return "创月新高"
    if days <= 66:
        return "创季新高"
    if days <= 130:
        return "创半年新高"
    return f"创{days}日新高"


def _symbols_with_jobs_since(db: Session, since: date) -> set[str]:
    import json

    rows = db.scalars(
        select(Job).where(Job.type == "render_video", Job.created_at >= datetime.combine(since, datetime.min.time()))
    ).all()
    symbols: set[str] = set()
    for job in rows:
        try:
            payload = json.loads(job.payload_json or "{}")
        except ValueError:
            continue
        symbol = str(payload.get("symbol") or "").strip()
        if symbol:
            symbols.add(symbol)
    return symbols


def _progress(db: Session, log_id: int, done: int, total: int, message: str) -> None:
    log = db.get(SyncTaskLog, log_id)
    if log is None:
        return
    log.progress_done = done
    log.progress_total = total
    log.progress_message = message[:255]
    db.commit()


def _finish(db: Session, log_id: int, message: str) -> None:
    log = db.get(SyncTaskLog, log_id)
    if log is None:
        return
    log.status = "success"
    log.progress_message = message[:255]
    log.end_time = datetime.utcnow()
    db.commit()
