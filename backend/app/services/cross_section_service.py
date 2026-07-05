from __future__ import annotations

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.factors.calculator import FACTOR_VERSION
from app.models.bar_factor import FactorStockBar
from app.models.factor_score import FactorScoreBar

SCORE_VERSION = "v1"


class CrossSectionService:
    def __init__(self, db: Session):
        self.db = db

    def calculate_bar_scores(self, period: str, trade_dates: list | None = None) -> int:
        query = select(FactorStockBar).where(
            FactorStockBar.period == period,
            FactorStockBar.factor_version == FACTOR_VERSION,
        )
        if trade_dates:
            query = query.where(FactorStockBar.trade_date.in_(trade_dates))

        rows = list(self.db.scalars(query).all())
        if not rows:
            return 0

        total = 0
        df = pd.DataFrame([self._factor_to_dict(row) for row in rows])
        for trade_date, group in df.groupby("trade_date"):
            scored = self._score_trade_date(group)
            total += len(scored)
            for record in scored:
                self.db.merge(
                    FactorScoreBar(
                        symbol=record["symbol"],
                        period=period,
                        trade_date=trade_date,
                        score_version=SCORE_VERSION,
                        score_trend=record["score_trend"],
                        score_momentum=record["score_momentum"],
                        score_liquidity=record["score_liquidity"],
                        score_risk=record["score_risk"],
                        total_score=record["total_score"],
                        rank_total=record["rank_total"],
                    )
                )
        return total

    def _score_trade_date(self, df: pd.DataFrame) -> list[dict]:
        scored = df.copy()
        scored["score_trend"] = (
            _rank_pct(scored["ma20_slope"], higher_is_better=True) * 0.35
            + _rank_pct(scored["high_60d_dist"], higher_is_better=True) * 0.25
            + _rank_pct(scored["high_120d_dist"], higher_is_better=True) * 0.15
            + _rank_pct(scored["return_60d"], higher_is_better=True) * 0.25
        )
        scored["score_momentum"] = (
            _rank_pct(scored["return_20d"], higher_is_better=True) * 0.35
            + _rank_pct(scored["return_60d"], higher_is_better=True) * 0.35
            + _rank_pct(scored["return_120d"], higher_is_better=True) * 0.2
            + _rank_pct(scored["amount_ratio_20d"], higher_is_better=True) * 0.1
        )
        scored["score_liquidity"] = (
            _rank_pct(scored["amount_ma20"], higher_is_better=True) * 0.75
            + _rank_pct(scored["amount_ratio_20d"], higher_is_better=True) * 0.25
        )
        scored["score_risk"] = (
            _rank_pct(scored["volatility_60d"], higher_is_better=False) * 0.55
            + _rank_pct(scored["max_drawdown_60d"], higher_is_better=True) * 0.45
        )
        scored["total_score"] = (
            scored["score_trend"].fillna(0) * 0.35
            + scored["score_momentum"].fillna(0) * 0.35
            + scored["score_liquidity"].fillna(0) * 0.15
            + scored["score_risk"].fillna(0) * 0.15
        )
        scored["rank_total"] = scored["total_score"].rank(method="first", ascending=False).astype(int)

        records = []
        for row in scored.to_dict(orient="records"):
            records.append(
                {
                    "symbol": row["symbol"],
                    "score_trend": _clean(row.get("score_trend")),
                    "score_momentum": _clean(row.get("score_momentum")),
                    "score_liquidity": _clean(row.get("score_liquidity")),
                    "score_risk": _clean(row.get("score_risk")),
                    "total_score": _clean(row.get("total_score")),
                    "rank_total": int(row["rank_total"]),
                }
            )
        return records

    def _factor_to_dict(self, row: FactorStockBar) -> dict:
        return {
            "symbol": row.symbol,
            "trade_date": row.trade_date,
            "return_20d": row.return_20d,
            "return_60d": row.return_60d,
            "return_120d": row.return_120d,
            "volatility_60d": row.volatility_60d,
            "ma20_slope": row.ma20_slope,
            "high_60d_dist": row.high_60d_dist,
            "high_120d_dist": row.high_120d_dist,
            "amount_ma20": row.amount_ma20,
            "amount_ratio_20d": row.amount_ratio_20d,
            "max_drawdown_60d": row.max_drawdown_60d,
        }


def _rank_pct(series: pd.Series, higher_is_better: bool) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().sum() == 0:
        return pd.Series([50.0] * len(series), index=series.index)
    pct = numeric.rank(pct=True, ascending=higher_is_better)
    return pct.fillna(0.5) * 100


def _clean(value):
    if pd.isna(value):
        return None
    return round(float(value), 6)

