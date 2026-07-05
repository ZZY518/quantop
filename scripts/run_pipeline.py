from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from app.core.database import SessionLocal  # noqa: E402
from app.services.v1_fast_pipeline_service import run_fast_pipeline  # noqa: E402


if __name__ == "__main__":
    db = SessionLocal()
    try:
        print(run_fast_pipeline(db))
    finally:
        db.close()
