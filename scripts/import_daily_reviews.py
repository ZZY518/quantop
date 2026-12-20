#!/usr/bin/env python3
"""把整理好的每日复盘清单导入 quantop 数据库和本地图片目录。

用法：
  python scripts/import_daily_reviews.py --manifest D:\\Code\\_trade_review\\review_manifest.json

manifest 里的 image_root 指向“按日期整理”目录，内部为 <date>/images/NN_源文件名。
这是一次性导入快照：重复执行时会整体替换 daily_review_* 三张表和 data/reviews/images。
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import delete  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.models.daily_review import DailyReviewDay, DailyReviewImage, DailyReviewItem  # noqa: E402
from app.services.daily_review_service import REVIEW_IMAGE_ROOT  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    args = parser.parse_args()
    manifest_path = Path(args.manifest).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source_root = Path(manifest["image_root"])
    days = sorted(manifest["days"], key=lambda d: d["date"])

    # 先校验所有源图片，避免删到一半才发现缺文件
    for day in days:
        day_root = Path(day.get("image_root") or source_root)
        for item in day["items"]:
            for image in item["images"]:
                name = image["filename"]
                source = day_root / day["date"] / "images" / name
                if not source.is_file():
                    raise FileNotFoundError(f"source screenshot missing: {source}")

    db = SessionLocal()
    try:
        db.execute(delete(DailyReviewImage))
        db.execute(delete(DailyReviewItem))
        db.execute(delete(DailyReviewDay))
        db.flush()

        if REVIEW_IMAGE_ROOT.exists():
            shutil.rmtree(REVIEW_IMAGE_ROOT)
        REVIEW_IMAGE_ROOT.mkdir(parents=True, exist_ok=True)

        image_total = 0
        item_total = 0
        for day_data in days:
            day_root = Path(day_data.get("image_root") or source_root)
            day = DailyReviewDay(
                review_date=date.fromisoformat(day_data["date"]),
                weekday=day_data["weekday"],
                image_count=int(day_data["image_count"]),
                logic_count=int(day_data["logic_count"]),
                image_only_count=int(day_data["image_only_count"]),
            )
            db.add(day)
            db.flush()
            for item_data in day_data["items"]:
                item = DailyReviewItem(
                    day_id=day.id,
                    position=int(item_data["position"]),
                    order_no=int(item_data["order_no"]),
                    kind=item_data["kind"],
                    title=item_data.get("title"),
                    published_time=item_data.get("published_time"),
                    category=item_data.get("category"),
                    paragraphs_json=json.dumps(item_data.get("paragraphs", []), ensure_ascii=False),
                    notes_json=json.dumps(item_data.get("notes", []), ensure_ascii=False),
                )
                db.add(item)
                db.flush()
                item_total += 1
                for image_data in item_data["images"]:
                    filename = image_data["filename"]
                    source = day_root / day_data["date"] / "images" / filename
                    target = REVIEW_IMAGE_ROOT / day_data["date"] / filename
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
                    db.add(
                        DailyReviewImage(
                            day_id=day.id,
                            item_id=item.id,
                            order_no=int(image_data["order_no"]),
                            filename=f"{day_data['date']}/{filename}",
                            original_name=image_data["original_name"],
                            caption=image_data.get("caption") or "",
                            times_json=json.dumps(image_data.get("times", []), ensure_ascii=False),
                            source_mtime=datetime.strptime(image_data["mtime"], "%Y-%m-%d %H:%M:%S"),
                        )
                    )
                    image_total += 1
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    print(f"imported days={len(days)} items={item_total} images={image_total} -> {REVIEW_IMAGE_ROOT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
