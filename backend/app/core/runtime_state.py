import json
from pathlib import Path

from app.core.config import get_settings

SUPPORTED_DATA_SOURCES = ("akshare", "baostock")

_data_source: str | None = None


class SyncCancelledError(Exception):
    pass


_stop_requested: bool = False


def request_stop() -> None:
    global _stop_requested
    _stop_requested = True


def is_stop_requested() -> bool:
    return _stop_requested


def clear_stop_request() -> None:
    global _stop_requested
    _stop_requested = False


def _state_path() -> Path:
    root = Path(__file__).resolve().parents[3]
    path = root / "data" / "runtime_state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _read_state() -> dict:
    try:
        return json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _write_state(data: dict) -> None:
    try:
        _state_path().write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def get_data_source() -> str:
    global _data_source
    if _data_source:
        return _data_source
    value = _read_state().get("data_source")
    if value in SUPPORTED_DATA_SOURCES:
        _data_source = value
        return value
    return get_settings().data_source


def set_data_source(value: str) -> str:
    if value not in SUPPORTED_DATA_SOURCES:
        raise ValueError(f"Unsupported data source: {value}")
    global _data_source
    _data_source = value
    data = _read_state()
    data["data_source"] = value
    _write_state(data)
    return _data_source
