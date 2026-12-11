from __future__ import annotations

from datetime import datetime, timedelta, timezone
from threading import Lock

from app.core.us_concepts import US_CONCEPTS, US_CONCEPT_SYMBOLS
from app.data_sources.sina_us_quote_client import SinaUsQuoteClient

CACHE_TTL_SECONDS = 30

_lock = Lock()
_cache_payload: dict | None = None
_cache_at: float | None = None
_cache_quotes: dict[str, dict] = {}


def list_us_concepts(force: bool = False) -> dict:
    global _cache_payload, _cache_at, _cache_quotes

    with _lock:
        fresh = (
            _cache_payload is not None
            and _cache_at is not None
            and (datetime.now(timezone.utc) - _cache_at).total_seconds() < CACHE_TTL_SECONDS
        )
        if fresh and not force:
            return _cache_payload
        payload = _build()
        _cache_payload = payload
        _cache_at = datetime.now(timezone.utc)
        return payload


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

