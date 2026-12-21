#!/usr/bin/env python3
"""把数据库里的每日复盘导出为可随仓库携带的 JSON 种子。

用法：
  python scripts/export_daily_reviews_seed.py

图片仍位于 data/reviews/images/<date>/<filename>，种子只保存元数据和文字。
新环境启动后端时会自动把种子导入空的 daily_review_* 三张表。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.models.daily_review import DailyReviewDay, DailyReviewImage, DailyReviewItem  # noqa: E402

DEFAULT_OUTPUT = ROOT / "data" / "reviews" / "reviews_seed.json"


def _json_list(value: str | None) -> list:
    if not value:
        return []
    parsed = json.loads(value)
    return parsed if isinstance(parsed, list) else []


def _dt(value) -> str | None:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value is not None else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    output = Path(args.output).resolve()

    db = SessionLocal()
    try:
        days = db.scalars(select(DailyReviewDay).order_by(DailyReviewDay.review_date)).all()
        payload_days = []
        for day in days:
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
            payload_items = []
            for item in items:
                payload_items.append(
                    {
                        "position": item.position,
                        "order_no": item.order_no,
                        "kind": item.kind,
                        "title": item.title,
                        "published_time": item.published_time,
                        "category": item.category,
                        "paragraphs": _json_list(item.paragraphs_json),
                        "notes": _json_list(item.notes_json),
                        "images": [
                            {
                                "order_no": image.order_no,
                                "filename": image.filename,
                                "original_name": image.original_name,
                                "caption": image.caption or "",
                                "times": _json_list(image.times_json),
                                "source_mtime": _dt(image.source_mtime),
                            }
                            for image in images_by_item.get(item.id, [])
                        ],
                    }
                )
            payload_days.append(
                {
                    "date": day.review_date.isoformat(),
                    "weekday": day.weekday,
                    "image_count": day.image_count,
                    "logic_count": day.logic_count,
                    "image_only_count": day.image_only_count,
                    "items": payload_items,
                }
            )
    finally:
        db.close()

    payload = {
        "version": 1,
        "totals": {
            "days": len(payload_days),
            "images": sum(day["image_count"] for day in payload_days),
            "logic": sum(day["logic_count"] for day in payload_days),
            "image_only": sum(day["image_only_count"] for day in payload_days),
        },
        "days": payload_days,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"exported {payload['totals']} -> {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
