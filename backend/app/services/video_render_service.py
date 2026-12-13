from __future__ import annotations

import base64
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.core.ws_logs import publish_progress
from app.models.domain import Job

ROOT = Path(__file__).resolve().parents[3]
VIDEO_ROOT = ROOT / "data" / "videos"

DEFAULT_FRONTEND_URL = "http://127.0.0.1:3000"


def _update_progress(db: Session, job_id: int, done: int, total: int, message: str) -> None:
    job = db.get(Job, job_id)
    if job is None:
        return
    job.progress_done = done
    job.progress_total = total
    job.progress_message = message[:255]
    job.updated_at = datetime.utcnow()
    db.commit()
    publish_progress("video_render", done, total, message, job_id=job_id)


def render_video_job(db: Session, job_id: int, payload: dict) -> dict:
    kind = str(payload.get("kind") or "stock")
    symbol = str(payload.get("symbol") or "").strip()
    buy_date = str(payload.get("buy_date") or "").strip()
    video_seconds = max(5, min(120, int(payload.get("video_seconds") or 30)))
    quality = str(payload.get("quality") or "1080")
    theme = str(payload.get("theme") or "dark")
    initial_capital = int(payload.get("initial_capital") or 1000000)
    price_mode = str(payload.get("price_mode") or "close")

    if kind == "text":
        text_value = str(payload.get("text") or "").strip()
        if len(text_value) < 5:
            raise ValueError("text payload requires text")
    elif kind == "ranking":
        items = payload.get("items") or []
        if not items:
            raise ValueError("ranking payload requires items")
    elif not symbol or not buy_date:
        raise ValueError("render_video payload requires symbol and buy_date")
    if quality not in {"1080", "2k", "4k"}:
        raise ValueError(f"unsupported video quality: {quality}")
    # 个股视频用 dark/warm/tech，心法视频用纸张主题，各自校验
    if kind == "text":
        if theme not in {"paper", "ink", "mint"}:
            raise ValueError(f"unsupported text theme: {theme}")
    elif theme not in {"dark", "warm", "tech"}:
        raise ValueError(f"unsupported video theme: {theme}")
    if price_mode not in {"open", "close"}:
        raise ValueError(f"unsupported price_mode: {price_mode}")

    try:
        import playwright  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("playwright is not installed; run: pip install playwright && playwright install chromium") from exc

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception as exc:
            raise RuntimeError("ffmpeg is not installed or not on PATH") from exc

    frontend_url = os.getenv("QUANTOP_FRONTEND_URL", DEFAULT_FRONTEND_URL).rstrip("/")
    if kind == "text":
        text_value = str(payload.get("text") or "").strip()
        if len(text_value) < 5:
            raise ValueError("text payload requires text")
        page = "/text-render"
        query = urlencode(
            {
                "render": "1",
                "kind": "text",
                "title": str(payload.get("title") or ""),
                "text": text_value,
                "signature": str(payload.get("signature") or ""),
                "theme": theme,
                "video_seconds": video_seconds,
                "quality": quality,
            }
        )
    elif kind == "ranking":
        page = "/rank-video"
        query = urlencode(
            {
                "render": "1",
                "kind": "ranking",
                "title": str(payload.get("title") or "创新高"),
                "as_of": str(payload.get("as_of") or ""),
                "video_seconds": video_seconds,
                "quality": quality,
                "theme": theme,
                "reveal": str(payload.get("reveal") or "countdown"),
                "style": str(payload.get("style") or "classic"),
                "items": ";".join(
                    f"{item['symbol']}|{item['name']}|{item['pct']}|{item.get('break_pct') or ''}"
                    for item in payload.get("items") or []
                ),
            }
        )
    else:
        page = "/video"
        query_data = {
            "render": "1",
            "symbol": symbol,
            "buy_date": buy_date,
            "video_seconds": video_seconds,
            "quality": quality,
            "theme": theme,
            "initial_capital": initial_capital,
            "price_mode": price_mode,
        }
        for phase_key in ("intro_pct", "line_pct", "stats_pct", "end_pct"):
            phase_value = payload.get(phase_key)
            if phase_value is not None:
                query_data[phase_key] = phase_value
        badge_value = payload.get("badge")
        if badge_value:
            query_data["badge"] = str(badge_value)[:12]
        offset_value = payload.get("content_offset")
        if offset_value is not None:
            query_data["content_offset"] = offset_value
        query = urlencode(query_data)
    page_url = f"{frontend_url}{page}?{query}"

    VIDEO_ROOT.mkdir(parents=True, exist_ok=True)
    job_dir = VIDEO_ROOT / f"job-{job_id}"
    if job_dir.exists():
        shutil.rmtree(job_dir, ignore_errors=True)
    frames_dir = job_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    output_path = job_dir / "output.mp4"

    total_frames = max(30, round(video_seconds * 30))
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                )
            except Exception:
                browser = playwright.chromium.launch(
                    channel=os.getenv("QUANTOP_PLAYWRIGHT_CHANNEL", "msedge"),
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage"],
                )
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_function(
                    'typeof window.__renderVideoFrame === "function" && window.__videoRendererReady === true',
                    timeout=60000,
                )
                _update_progress(db, job_id, 0, total_frames, "渲染帧")

                for index in range(total_frames):
                    data_url = page.evaluate(
                        "([frameIndex, total]) => window.__renderVideoFrame(frameIndex, total)",
                        [index, total_frames],
                    )
                    if not isinstance(data_url, str) or not data_url.startswith("data:image/"):
                        raise RuntimeError(f"render page returned invalid frame at {index}")
                    frame_path = frames_dir / f"frame-{index:05d}.png"
                    frame_path.write_bytes(base64.b64decode(data_url.split(",", 1)[1]))
                    if index % 30 == 0 or index == total_frames - 1:
                        _update_progress(db, job_id, index + 1, total_frames, f"渲染帧 {index + 1}/{total_frames}")

                _update_progress(db, job_id, total_frames, total_frames, "ffmpeg 编码中")
                subprocess.run(
                    [
                        str(ffmpeg),
                        "-y",
                        "-framerate",
                        "30",
                        "-i",
                        str(frames_dir / "frame-%05d.png"),
                        "-c:v",
                        "libx264",
                        "-preset",
                        "slow",
                        "-crf",
                        "18",
                        "-pix_fmt",
                        "yuv420p",
                        "-profile:v",
                        "high",
                        "-movflags",
                        "+faststart",
                        str(output_path),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=1800,
                )
            finally:
                browser.close()
    except Exception as exc:
        raise RuntimeError(f"video render failed: {exc}") from exc

    shutil.rmtree(frames_dir, ignore_errors=True)
    _update_progress(db, job_id, total_frames, total_frames, "服务端视频已生成")
    return {
        "job_id": job_id,
        "video_path": str(output_path),
        "frames": total_frames,
    }
