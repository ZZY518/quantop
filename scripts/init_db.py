from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

sys.path.insert(0, str(BACKEND))


if __name__ == "__main__":
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    from app.core.database import init_db  # noqa: E402

    init_db()
    print(f"database migrated: {ROOT / 'data' / 'quantop.db'}")
