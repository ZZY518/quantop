from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import Job
from app.models.sync_log import SyncTaskLog
from app.services.institution_service import list_institution_flows


def run_institution_video_task(db: Session, log_id: int, payload: dict) -> dict:
    """每日龙虎榜机构数据 → 自动出一条机构动向视频。"""
    days = max(1, min(30, int(payload.get("days") or 10)))
    top = max(1, min(10, int(payload.get("top") or 5)))
    video_seconds = max(5, min(120, int(payload.get("video_seconds") or 10)))
    style = str(payload.get("style") or "light")
    music = str(payload.get("music") or "")

    _progress(db, log_id, 0, 1, f"拉取最近 {days} 天龙虎榜机构数据")
    data = list_institution_flows(days=days, top=top, refresh=True)
    as_of = data.get("as_of")
    if not as_of or (not data["buy"] and not data["sell"]):
        _finish(db, log_id, "最近没有龙虎榜机构数据（可能休市或尚未披露）")
        return {"created": 0, "reason": "no data"}

    if _already_rendered(db, as_of):
        _finish(db, log_id, f"{as_of} 的机构动向视频已经生成过，跳过")
        return {"created": 0, "as_of": as_of, "reason": "duplicate"}

    from app.services.job_service import create_job

    job = create_job(
        db,
        "render_video",
        {
            "kind": "inst",
            "as_of": as_of,
            "buy": data["buy"],
            "sell": data["sell"],
            "video_seconds": video_seconds,
            "quality": "1080",
            "style": style,
            "music": music,
            "source": "institution",
        },
    )
    _finish(
        db,
        log_id,
        f"{as_of} 机构动向视频已入队（买入 {len(data['buy'])} / 卖出 {len(data['sell'])}，任务 #{job.id}）",
    )
    return {"created": 1, "as_of": as_of, "job_id": job.id}


def _already_rendered(db: Session, as_of: str) -> bool:
    """同一天的机构视频已经出过就不再重复，除非上次失败了。"""
    since = datetime.utcnow() - timedelta(days=3)
    rows = db.scalars(
        select(Job)
        .where(Job.type == "render_video", Job.created_at >= since)
        .order_by(Job.id.desc())
        .limit(50)
    ).all()
    for job in rows:
        if job.status == "failed":
            continue
        try:
            payload = json.loads(job.payload_json or "{}")
        except (TypeError, ValueError):
            continue
        if payload.get("kind") == "inst" and str(payload.get("as_of") or "") == as_of:
            return True
    return False


def _progress(db: Session, log_id: int, done: int, total: int, message: str) -> None:
    log = db.get(SyncTaskLog, log_id)
    if log is None:
        return
    log.progress_done = done
    log.progress_total = total
    log.progress_message = message
    db.commit()


def _finish(db: Session, log_id: int, message: str) -> None:
    log = db.get(SyncTaskLog, log_id)
    if log is None:
        return
    log.status = "succeeded"
    log.progress_done = 1
    log.progress_total = 1
    log.progress_message = message
    log.end_time = datetime.utcnow()
    db.commit()
