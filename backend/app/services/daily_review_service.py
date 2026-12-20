from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.daily_review import DailyReviewDay, DailyReviewImage, DailyReviewItem

ROOT = Path(__file__).resolve().parents[3]
REVIEW_IMAGE_ROOT = ROOT / "data" / "reviews" / "images"


def _utc_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat(timespec="seconds") + "Z"


def _json_list(value: str | None) -> list[Any]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return []
    return parsed if isinstance(parsed, list) else []


def _serialize_image(row: DailyReviewImage, api_prefix: str) -> dict:
    return {
        "id": row.id,
        "order_no": row.order_no,
        "url": f"{api_prefix}/reviews/images/{row.id}",
        "original_name": row.original_name,
        "caption": row.caption or "",
        "times": _json_list(row.times_json),
        "source_mtime": row.source_mtime.strftime("%Y-%m-%d %H:%M:%S") if row.source_mtime else None,
    }


def _serialize_item(row: DailyReviewItem, images: list[DailyReviewImage], api_prefix: str) -> dict:
    return {
        "id": row.id,
        "position": row.position,
        "order_no": row.order_no,
        "kind": row.kind,
        "title": row.title,
        "published_time": row.published_time,
        "category": row.category,
        "paragraphs": _json_list(row.paragraphs_json),
        "notes": _json_list(row.notes_json),
        "images": [_serialize_image(image, api_prefix) for image in images],
    }


def get_review_overview(db: Session) -> dict:
    days = db.scalars(
        select(DailyReviewDay).order_by(DailyReviewDay.review_date.desc())
    ).all()
    api_prefix = get_settings().api_prefix.rstrip("/")
    day_rows = [
        {
            "id": day.id,
            "date": day.review_date.isoformat(),
            "weekday": day.weekday,
            "image_count": day.image_count,
            "logic_count": day.logic_count,
            "image_only_count": day.image_only_count,
            "updated_at": _utc_iso(day.updated_at),
        }
        for day in days
    ]
    return {
        "total_days": len(days),
        "total_images": sum(day.image_count for day in days),
        "total_logic": sum(day.logic_count for day in days),
        "total_image_only": sum(day.image_only_count for day in days),
        "date_start": days[-1].review_date.isoformat() if days else None,
        "date_end": days[0].review_date.isoformat() if days else None,
        "api_prefix": api_prefix,
        "days": day_rows,
    }


def get_review_day(db: Session, review_date: date) -> dict | None:
    day = db.scalar(select(DailyReviewDay).where(DailyReviewDay.review_date == review_date))
    if day is None:
        return None
    api_prefix = get_settings().api_prefix.rstrip("/")
    items = db.scalars(
        select(DailyReviewItem)
        .where(DailyReviewItem.day_id == day.id)
        .order_by(DailyReviewItem.position)
    ).all()
    images = db.scalars(
        select(DailyReviewImage)
        .where(DailyReviewImage.day_id == day.id)
        .order_by(DailyReviewImage.order_no)
    ).all()
    images_by_item: dict[int, list[DailyReviewImage]] = {}
    for image in images:
        images_by_item.setdefault(image.item_id, []).append(image)
    return {
        "date": day.review_date.isoformat(),
        "weekday": day.weekday,
        "image_count": day.image_count,
        "logic_count": day.logic_count,
        "image_only_count": day.image_only_count,
        "updated_at": _utc_iso(day.updated_at),
        "items": [
            _serialize_item(item, images_by_item.get(item.id, []), api_prefix) for item in items
        ],
    }
