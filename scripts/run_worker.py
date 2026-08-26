from pathlib import Path
import json
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from app.core.database import SessionLocal  # noqa: E402
from app.services.v1_job_service import add_event, claim_next_job  # noqa: E402
from app.services.v1_fast_pipeline_service import generate_signals_fast, recompute_factors_fast, recompute_scores_fast, run_fast_pipeline  # noqa: E402
from app.services.v1_pipeline_service import run_backtest  # noqa: E402


def main() -> None:
    while True:
        processed = run_once()
        if not processed:
            time.sleep(2)


def run_once() -> bool:
    db = SessionLocal()
    try:
        job = claim_next_job(db, "render_video") or claim_next_job(db)
        if job is None:
            return False
        try:
            if job.type == "recompute_factors":
                result = {"factors": recompute_factors_fast(db)}
            elif job.type == "recompute_scores":
                result = {"scores": recompute_scores_fast(db)}
            elif job.type == "generate_signals":
                result = {"signals": generate_signals_fast(db)}
            elif job.type == "run_backtest":
                result = {"backtest_id": run_backtest(db)}
            elif job.type == "render_video":
                from app.services.video_render_service import render_video_job
                result = render_video_job(db, job.id, json.loads(job.payload_json))
            elif job.type in {"sync_assets", "sync_bars"}:
                result = run_fast_pipeline(db)
            else:
                raise ValueError(f"unsupported job type: {job.type}")
            job.status = "succeeded"
            job.progress_total = 1
            job.progress_done = 1
            job.progress_message = str(result)
            add_event(db, job.id, "info", "job succeeded", commit=False)
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)
            add_event(db, job.id, "error", str(exc), commit=False)
        finally:
            from datetime import datetime

            job.finished_at = datetime.utcnow()
            job.updated_at = datetime.utcnow()
            db.commit()
        return True
    finally:
        db.close()


if __name__ == "__main__":
    main()
