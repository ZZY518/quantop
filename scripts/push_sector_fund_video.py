#!/usr/bin/env python3
"""把「板块资金流向」成片 + 封面图 + 发布文案 一起推到微信。

用法：
  python scripts/push_sector_fund_video.py --session am|pm [--theme dark|light] [--date 2026-12-16] [--video path]

行为：
  1. 找当天该场次、该主题的成片（data/videos/job-N/output.mp4）
  2. ffmpeg 截一帧做封面（data/daily_cards/<date>_<session>_cover.jpg）
  3. 用 sector_fund_card.py 的同一套口径生成文案
  4. 依次推送：成片（带文案）→ 封面图
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "quantop.db"
CARDS = ROOT / "data" / "daily_cards"
sys.path.insert(0, str(ROOT / "scripts"))

from sector_fund_card import caption, fetch, summarize  # noqa: E402

CHANNEL = ["--channel", "openclaw-weixin", "--account", "cebc2304dd30-im-bot",
           "--target", "o9cq805UBDYrWnTO6ukIEsXhsNQ8@im.wechat"]


def latest_video(day: str, session: str, theme: str) -> Path | None:
    conn = sqlite3.connect(DB)
    rows = conn.execute(
        "select id, payload_json, status from job where type='render_video' order by id desc limit 200"
    ).fetchall()
    conn.close()
    for job_id, payload_json, status in rows:
        payload = json.loads(payload_json or "{}")
        if payload.get("kind") != "sectorfund":
            continue
        if payload.get("trade_date") != day or payload.get("session") != session:
            continue
        if theme and payload.get("theme") != theme:
            continue
        if status not in {"succeeded", "done"}:
            continue
        path = ROOT / "data" / "videos" / f"job-{job_id}" / "output.mp4"
        if path.is_file():
            return path
    return None


def send(media: Path, text: str) -> None:
    subprocess.run(
        ["openclaw", "message", "send", *CHANNEL, "--message", text, "--media", str(media)],
        check=True,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", choices=["am", "pm"], default="pm")
    ap.add_argument("--theme", default="light")
    ap.add_argument("--date", default=None)
    ap.add_argument("--video", default=None)
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--no-push", action="store_true")
    args = ap.parse_args()

    data = fetch(args.session, args.date, args.top)
    day = data.get("trade_date") or args.date
    head, detail = summarize(data, args.session, args.top)
    text = caption(data, args.session, head, detail, args.top)

    video = Path(args.video) if args.video else latest_video(day, args.session, args.theme)
    if video is None or not video.is_file():
        raise SystemExit(f"找不到成片：{day} {args.session} theme={args.theme}")

    CARDS.mkdir(parents=True, exist_ok=True)
    cover = CARDS / f"{day}_{args.session}_cover.jpg"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", "1.2", "-i", str(video), "-frames:v", "1", "-q:v", "2", str(cover)],
        check=True,
    )

    print("video", video)
    print("cover", cover)
    print(text)

    if args.no_push:
        return
    # 1) 成片 + 文案
    send(video, text)
    # 2) 封面图
    send(cover, "封面图（可直接当封面 / 图文用）")
    print("pushed")


if __name__ == "__main__":
    main()
