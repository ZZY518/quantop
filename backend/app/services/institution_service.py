from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from app.data_sources.factory import DataSourceUnavailable

CACHE: dict[tuple[int, int], tuple[float, dict]] = {}
CACHE_SECONDS = 600


def list_institution_flows(days: int = 7, top: int = 5, refresh: bool = False) -> dict:
    """龙虎榜机构买卖统计，取最近一个有数据的交易日，按机构净买入排序。"""
    import time

    key = (days, top)
    entry = CACHE.get(key)
    if entry and not refresh and time.time() - entry[0] < CACHE_SECONDS:
        return entry[1]

    end = date.today()
    start = end - timedelta(days=max(1, min(30, days)))
    try:
        import akshare as ak

        frame = ak.stock_lhb_jgmmtj_em(
            start_date=start.strftime("%Y%m%d"),
            end_date=end.strftime("%Y%m%d"),
        )
    except Exception as exc:  # noqa: BLE001
        raise DataSourceUnavailable(f"龙虎榜机构数据获取失败: {exc}") from exc

    if frame is None or frame.empty:
        return _empty()

    frame = frame.copy()
    frame["上榜日期"] = pd.to_datetime(frame["上榜日期"], errors="coerce").dt.date
    latest = frame["上榜日期"].max()
    today_rows = frame[frame["上榜日期"] == latest]

    # 同一只票当天可能因多个原因多次上榜，净额按代码汇总
    grouped = (
        today_rows.groupby("代码", as_index=False)
        .agg(
            {
                "名称": "first",
                "收盘价": "last",
                "涨跌幅": "last",
                "机构买入总额": "sum",
                "机构卖出总额": "sum",
                "机构买入净额": "sum",
                "机构净买额占总成交额比": "first",
                "上榜原因": "first",
            }
        )
    )
    grouped["机构买入净额"] = pd.to_numeric(grouped["机构买入净额"], errors="coerce").fillna(0.0)
    grouped["涨跌幅"] = pd.to_numeric(grouped["涨跌幅"], errors="coerce")
    grouped["机构净买额占总成交额比"] = pd.to_numeric(
        grouped["机构净买额占总成交额比"], errors="coerce"
    )

    # 连续上榜天数：从最新交易日往前数，直到某天没上榜
    dates = sorted(frame["上榜日期"].dropna().unique())
    streak_map: dict[str, int] = {}
    for code, _ in grouped.iterrows():
        pass
    by_date: dict[object, set[str]] = {}
    for trade_date, code in zip(frame["上榜日期"], frame["代码"]):
        if trade_date is None:
            continue
        by_date.setdefault(trade_date, set()).add(str(code).zfill(6))
    for code in grouped["代码"]:
        symbol_code = str(code).zfill(6)
        streak = 0
        for trade_date in reversed(dates):
            if symbol_code in by_date.get(trade_date, set()):
                streak += 1
            else:
                break
        streak_map[symbol_code] = streak

    def to_item(row) -> dict:
        return {
            "symbol": str(row["代码"]).zfill(6),
            "name": str(row["名称"]),
            "close": float(row["收盘价"]) if pd.notna(row["收盘价"]) else None,
            "pct": round(float(row["涨跌幅"]), 2) if pd.notna(row["涨跌幅"]) else None,
            "net": float(row["机构买入净额"]),
            "buy": float(row["机构买入总额"]),
            "sell": float(row["机构卖出总额"]),
            "reason": str(row["上榜原因"] or ""),
            "ratio": round(float(row["机构净买额占总成交额比"]), 2)
            if pd.notna(row["机构净买额占总成交额比"])
            else None,
            "streak": streak_map.get(str(row["代码"]).zfill(6), 1),
        }

    buys = grouped[grouped["机构买入净额"] > 0].sort_values("机构买入净额", ascending=False).head(top)
    sells = grouped[grouped["机构买入净额"] < 0].sort_values("机构买入净额").head(top)

    payload = {
        "as_of": latest.isoformat() if latest else None,
        "total": int(len(grouped)),
        "buy": [to_item(row) for _, row in buys.iterrows()],
        "sell": [to_item(row) for _, row in sells.iterrows()],
    }
    CACHE[key] = (time.time(), payload)
    return payload


def pack_items(items: list[dict]) -> str:
    """压成 URL 参数：代码|名称|净额(亿)|涨幅|概念|占成交比|连续上榜"""
    return ";".join(
        f"{item['symbol']}|{item['name']}|{item['net'] / 1e8:.2f}|"
        f"{item['pct'] if item['pct'] is not None else 0}|{item.get('concept') or ''}|"
        f"{item.get('ratio') if item.get('ratio') is not None else ''}|{item.get('streak') or ''}"
        for item in items
    )


def _empty() -> dict:
    return {"as_of": None, "total": 0, "buy": [], "sell": []}
