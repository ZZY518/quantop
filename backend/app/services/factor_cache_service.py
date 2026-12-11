from __future__ import annotations

import time
from copy import deepcopy
from threading import RLock
from typing import Any


_lock = RLock()
_hot_rank_cache: dict[tuple[int], list[dict]] = {}
_hot_rank_cached_at: dict[int, float] = {}
_hot_trend_candidates_cache: dict[tuple[int, int], list[dict]] = {}
_hot_trend_scored_candidates_cache: dict[tuple[int, int, int], list[dict]] = {}
_ma5_pullback_backtest_cache: dict[tuple[int, int, int, int, int], dict] = {}


def get_hot_rank_cache(limit: int) -> list[dict] | None:
    return _get(_hot_rank_cache, (limit,))


def hot_rank_cache_age(limit: int) -> float | None:
    with _lock:
        cached_at = _hot_rank_cached_at.get(limit)
        return None if cached_at is None else time.monotonic() - cached_at


def set_hot_rank_cache(limit: int, rows: list[dict]) -> list[dict]:
    with _lock:
        _hot_rank_cache[(limit,)] = deepcopy(rows)
        _hot_rank_cached_at[limit] = time.monotonic()
        return deepcopy(rows)


def get_hot_trend_candidates_cache(amount_limit: int, hot_limit: int) -> list[dict] | None:
    return _get(_hot_trend_candidates_cache, (amount_limit, hot_limit))


def set_hot_trend_candidates_cache(amount_limit: int, hot_limit: int, rows: list[dict]) -> list[dict]:
    return _set(_hot_trend_candidates_cache, (amount_limit, hot_limit), rows)


def get_hot_trend_scored_candidates_cache(amount_limit: int, hot_limit: int, limit: int) -> list[dict] | None:
    return _get(_hot_trend_scored_candidates_cache, (amount_limit, hot_limit, limit))


def set_hot_trend_scored_candidates_cache(amount_limit: int, hot_limit: int, limit: int, rows: list[dict]) -> list[dict]:
    return _set(_hot_trend_scored_candidates_cache, (amount_limit, hot_limit, limit), rows)


def get_ma5_pullback_backtest_cache(
    amount_limit: int,
    hot_limit: int,
    hold_days: int,
    recent_limit: int,
    lookback_days: int,
) -> dict | None:
    return _get(_ma5_pullback_backtest_cache, (amount_limit, hot_limit, hold_days, recent_limit, lookback_days))


def set_ma5_pullback_backtest_cache(
    amount_limit: int,
    hot_limit: int,
    hold_days: int,
    recent_limit: int,
    lookback_days: int,
    result: dict,
) -> dict:
    return _set(_ma5_pullback_backtest_cache, (amount_limit, hot_limit, hold_days, recent_limit, lookback_days), result)


def clear_factor_analysis_cache() -> None:
    with _lock:
        _hot_rank_cache.clear()
        _hot_rank_cached_at.clear()
        _hot_trend_candidates_cache.clear()
        _hot_trend_scored_candidates_cache.clear()
        _ma5_pullback_backtest_cache.clear()


def clear_derived_factor_analysis_cache() -> None:
    with _lock:
        _hot_trend_candidates_cache.clear()
        _hot_trend_scored_candidates_cache.clear()
        _ma5_pullback_backtest_cache.clear()


def _get(cache: dict[tuple, Any], key: tuple) -> Any | None:
    with _lock:
        value = cache.get(key)
        return deepcopy(value) if value is not None else None


def _set(cache: dict[tuple, Any], key: tuple, value: Any) -> Any:
    with _lock:
        cache[key] = deepcopy(value)
        return deepcopy(value)
