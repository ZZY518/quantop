from __future__ import annotations

import time
from threading import Lock

# 行情源整体不可用（DNS 通但 TCP 连不上）时先熔断一段时间，
# 否则每个请求都要白等一轮超时才会走备用源。
COOLDOWN_SECONDS = 600.0

_lock = Lock()
# key 形如 "cn_quote/tencent"，一个源在同一组数据里的健康和别的组互不影响
_down_until: dict[str, float] = {}
_stats: dict[str, dict] = {}


def key(group: str, source: str) -> str:
    return f"{group}/{source}"


def is_available(name: str) -> bool:
    with _lock:
        until = _down_until.get(name)
        if until is None:
            return True
        if time.time() >= until:
            del _down_until[name]
            return True
        return False


def mark_down(name: str, error: str | None = None) -> None:
    now = time.time()
    with _lock:
        _down_until[name] = now + COOLDOWN_SECONDS
        stat = _stats.setdefault(name, _empty_stat())
        stat["fails"] += 1
        stat["last_error"] = (error or "unavailable")[:120]
        stat["last_fail_at"] = now


def mark_up(name: str, latency_ms: float | None = None) -> None:
    now = time.time()
    with _lock:
        _down_until.pop(name, None)
        stat = _stats.setdefault(name, _empty_stat())
        stat["oks"] += 1
        stat["last_ok_at"] = now
        if latency_ms is not None:
            stat["latency_ms"] = round(latency_ms, 1)


def record_latency(name: str, latency_ms: float) -> None:
    with _lock:
        _stats.setdefault(name, _empty_stat())["latency_ms"] = round(latency_ms, 1)


def snapshot(group: str, sources: tuple[str, ...] | list[str]) -> list[dict]:
    """某一组每个源的当前状态，给 /api/datasources 用。"""
    now = time.time()
    result = []
    with _lock:
        for source in sources:
            name = key(group, source)
            stat = _stats.get(name, _empty_stat())
            until = _down_until.get(name, 0.0)
            cooling = until > now
            if cooling:
                state = "cooldown"
            elif stat["last_ok_at"]:
                state = "ok"
            elif stat["last_fail_at"]:
                state = "failed"
            else:
                state = "idle"
            result.append(
                {
                    "source": source,
                    "state": state,
                    "cooldown_s": round(until - now, 0) if cooling else 0,
                    "latency_ms": stat["latency_ms"],
                    "oks": stat["oks"],
                    "fails": stat["fails"],
                    "last_ok": _iso(stat["last_ok_at"]),
                    "last_fail": _iso(stat["last_fail_at"]),
                    "last_error": stat["last_error"],
                }
            )
    return result


def status() -> dict[str, float]:
    """剩余熔断秒数，调试用。"""
    now = time.time()
    with _lock:
        return {name: round(until - now, 1) for name, until in _down_until.items() if until > now}


def _empty_stat() -> dict:
    return {
        "oks": 0,
        "fails": 0,
        "latency_ms": None,
        "last_ok_at": 0.0,
        "last_fail_at": 0.0,
        "last_error": "",
    }


def _iso(ts: float) -> str | None:
    if not ts:
        return None
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
