from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock, Thread

from app.core.us_concepts import US_CONCEPTS, US_CONCEPT_SYMBOLS
from app.data_sources.sina_us_quote_client import SinaUsQuoteClient

CACHE_TTL_SECONDS = 30
# 服务器上新浪不通时，一次冷构建要等 7 批超时（可能 80 秒），
# 所以缓存过期后先返回旧数据、后台再重建；结果也落盘，重启后首个请求不用重头等。
SNAPSHOT_FILE = Path(__file__).resolve().parents[3] / "data" / "us_concepts_snapshot.json"

_lock = Lock()
_build_lock = Lock()
_cache_payload: dict | None = None
_cache_at: datetime | None = None
_cache_quotes: dict[str, dict] = {}
_refreshing = False


def list_us_concepts(force: bool = False) -> dict:
    global _cache_payload, _cache_at

    if force:
        payload = _build_guarded()
        _store(payload)
        return payload

    with _lock:
        cached = _cache_payload
        age = (datetime.now(timezone.utc) - _cache_at).total_seconds() if _cache_at else None

    if cached is None:
        snapshot = _load_snapshot()
        if snapshot is not None:
            with _lock:
                _cache_payload = snapshot
                _cache_at = datetime.now(timezone.utc)
            cached = snapshot
            age = 0.0

    if cached is None:
        payload = _build_guarded()
        _store(payload)
        return payload

    if age is None or age >= CACHE_TTL_SECONDS:
        _refresh_in_background()
    return cached


def _store(payload: dict) -> None:
    global _cache_payload, _cache_at

    with _lock:
        _cache_payload = payload
        _cache_at = datetime.now(timezone.utc)
    try:
        SNAPSHOT_FILE.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT_FILE.write_text(
            json.dumps({"saved_at": _cache_at.isoformat(), "payload": payload}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass


def _load_snapshot() -> dict | None:
    if not SNAPSHOT_FILE.exists():
        return None
    try:
        data = json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    payload = data.get("payload")
    return payload if isinstance(payload, dict) else None


def _build_guarded() -> dict:
    with _build_lock:
        return _build()


def _refresh_in_background() -> None:
    global _refreshing

    with _lock:
        if _refreshing:
            return
        _refreshing = True

    def run() -> None:
        global _refreshing
        try:
            _store(_build_guarded())
        except Exception:
            pass
        finally:
            with _lock:
                _refreshing = False

    Thread(target=run, daemon=True, name="us-concepts-refresh").start()


def _build() -> dict:
    global _cache_quotes

    client = SinaUsQuoteClient()
    quotes = client.get_quotes(US_CONCEPT_SYMBOLS)
    _cache_quotes = quotes

    concepts: list[dict] = []
    for concept in US_CONCEPTS:
        members = [quotes[symbol] for symbol in concept["symbols"] if symbol in quotes]
        changes = [member["session_pct"] for member in members if member.get("session_pct") is not None]
        if not changes:
            concepts.append(
                {
                    "name": concept["name"],
                    "emoji": concept["emoji"],
                    "pct_chg": None,
                    "count": 0,
                    "up": 0,
                    "down": 0,
                    "session": "unknown",
                    "leaders": [],
                    "constituents": [],
                    "unlisted": list(concept.get("unlisted", ())),
                }
            )
            continue

        leaders = sorted(
            [member for member in members if member.get("session_pct") is not None],
            key=lambda item: item["session_pct"],
            reverse=True,
        )
        constituents = [
            {
                "symbol": item["symbol"],
                "name": item["name"],
                "pct_chg": round(item["session_pct"], 4),
                "price": round(item["price"], 2),
                "regular_pct": round(item["regular_pct"], 4),
            }
            for item in leaders
        ]
        concepts.append(
            {
                "name": concept["name"],
                "emoji": concept["emoji"],
                "pct_chg": round(sum(changes) / len(changes), 4),
                "count": len(members),
                "up": sum(1 for value in changes if value > 0),
                "down": sum(1 for value in changes if value < 0),
                "session": _dominant_session(members),
                "leaders": constituents[:3],
                "constituents": constituents,
                "unlisted": list(concept.get("unlisted", ())),
            }
        )

    concepts.sort(key=lambda item: item["pct_chg"] if item["pct_chg"] is not None else -999, reverse=True)
    session = next((item["session"] for item in concepts if item["session"] != "unknown"), "close")
    return {
        "session": session,
        "updated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "symbols": len(quotes),
        "concepts": concepts,
    }


def _dominant_session(members: list[dict]) -> str:
    """所有成分股处在同一时段，取第一个带时段标记的即可。"""
    for member in members:
        session = member.get("session")
        if session in ("pre_market", "regular", "after_hours", "closed"):
            return session
    return "closed"

