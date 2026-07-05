import json
from pathlib import Path

from app.core.config import get_settings

SUPPORTED_DATA_SOURCES = ("akshare", "baostock")

_data_source: str | None = None


def _state_path() -> Path:
    root = Path(__file__).resolve().parents[3]
    path = root / "data" / "runtime_state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_data_source() -> str:
    global _data_source
    if _data_source:
        return _data_source
    try:
        data = json.loads(_state_path().read_text(encoding="utf-8"))
        value = data.get("data_source")
        if value in SUPPORTED_DATA_SOURCES:
            _data_source = value
            return value
    except (OSError, json.JSONDecodeError):
        pass
    return get_settings().data_source


def set_data_source(value: str) -> str:
    if value not in SUPPORTED_DATA_SOURCES:
        raise ValueError(f"Unsupported data source: {value}")
    global _data_source
    _data_source = value
    try:
        _state_path().write_text(json.dumps({"data_source": value}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return _data_source
