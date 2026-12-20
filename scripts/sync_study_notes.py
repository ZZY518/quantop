#!/usr/bin/env python3
"""把学习专区里的截图整理稿同步进 quantop（SQLite + data/study 本地截图）。

用法：
  python scripts/sync_study_notes.py

学习专区地址默认 http://1.12.208.7:8888/study/，可用环境变量
QUANTOP_STUDY_SOURCE_URL 覆盖。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.database import SessionLocal  # noqa: E402
from app.services.study_service import StudySyncError, sync_study_notes  # noqa: E402


def main() -> int:
    db = SessionLocal()
    try:
        result = sync_study_notes(db)
    except StudySyncError as exc:
        print(f"同步失败：{exc}", file=sys.stderr)
        return 1
    finally:
        db.close()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
