#!/usr/bin/env python3
"""MACD 金叉回测快照：默认全市场，可指定几只票（--symbols）。

输出 data/backtest/<out>.json（默认 macd_cross）
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics
from collections import defaultdict
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "data" / "quantop.db"
OUT = Path(__file__).resolve().parents[1] / "data" / "backtest" / "macd_cross.json"
SINCE = "2014-01-01"
MIN_BARS = 300


def ema(values: list[float], k: int) -> list[float]:
    a = 2 / (k + 1)
    out = [values[0]]
    for x in values[1:]:
        out.append(out[-1] + a * (x - out[-1]))
    return out


def ma(closes: list[float], i: int, k: int) -> float | None:
    if i + 1 < k:
        return None
    return sum(closes[i - k + 1 : i + 1]) / k


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="", help="逗号分隔，留空=全市场")
    ap.add_argument("--out", default="macd_cross")
    ap.add_argument("--since", default=SINCE)
    args = ap.parse_args()
    wanted = [x.strip() for x in args.symbols.split(",") if x.strip()]
    out_path = OUT.parent / f"{args.out}.json"

    conn = sqlite3.connect(DB)
    names = {sym: nm for sym, nm in conn.execute("select symbol, name from asset")}
    by_symbol: dict[str, list[tuple[str, float, float]]] = defaultdict(list)
    sql = (
        "select symbol, trade_date, close, volume from market_bar "
        "where period='1d' and trade_date>=? and close>0 order by symbol, trade_date"
    )
    for sym, dt, close, volume in conn.execute(sql, (args.since,)):
        if wanted and sym not in wanted:
            continue
        by_symbol[sym].append((dt, close, volume))
    conn.close()

    base: list[tuple[str, float, str]] = []  # (date, f10, sym)
    base_prior5: list[float] = []
    for sym, arr in by_symbol.items():
        if len(arr) < MIN_BARS:
            continue
        closes = [x[1] for x in arr]
        for i in range(60, len(arr) - 20):
            if closes[i] > 0 and closes[i + 10] > 0:
                base.append((arr[i][0], (closes[i + 10] / closes[i] - 1) * 100, sym))
                if i >= 5:
                    base_prior5.append((closes[i] / closes[i - 5] - 1) * 100)

    day_mean: dict[str, list[float]] = defaultdict(list)
    for dt, f10, _ in base:
        day_mean[dt].append(f10)
    daily_avg = {k: statistics.mean(v) for k, v in day_mean.items()}

    symbols = 0
    crosses: list[dict] = []
    per_symbol: list[dict] = []
    for sym, arr in by_symbol.items():
        if len(arr) < MIN_BARS:
            continue
        symbols += 1
        closes = [x[1] for x in arr]
        vols = [x[2] for x in arr]
        dif = [a - b for a, b in zip(ema(closes, 12), ema(closes, 26))]
        dea = ema(dif, 9)
        sym_rows = []
        for i in range(60, len(arr) - 20):
            if not (dif[i] > dea[i] and dif[i - 1] <= dea[i - 1]):
                continue
            if closes[i] <= 0 or closes[i + 10] <= 0:
                continue
            dt = arr[i][0]
            avg = sum(vols[i - 5 : i]) / 5 if i >= 6 else 0
            prior5 = (closes[i] / closes[i - 5] - 1) * 100 if i >= 5 else None
            crosses.append(
                dict(
                    date=dt,
                    f10=(closes[i + 10] / closes[i] - 1) * 100,
                    prior5=prior5,
                    excess10=(closes[i + 10] / closes[i] - 1) * 100 - daily_avg.get(dt, 0.0),
                    above=bool(dif[i] > 0 and dea[i] > 0),
                    vr=(vols[i] / avg) if avg > 0 else None,
                    above60=bool(ma(closes, i, 60) and closes[i] > ma(closes, i, 60)),
                    m20up=bool(
                        ma(closes, i, 20) and ma(closes, i - 5, 20) and ma(closes, i, 20) > ma(closes, i - 5, 20)
                    ),
                )
            )
            sym_rows.append(crosses[-1])
        if sym_rows:
            vals = [r["f10"] for r in sym_rows]
            per_symbol.append(
                dict(
                    symbol=sym,
                    name=names.get(sym, sym),
                    n=len(sym_rows),
                    win10=round(100 * sum(1 for v in vals if v > 0) / len(vals), 1),
                    mean10=round(statistics.mean(vals), 2),
                    excess10=round(statistics.mean(r["excess10"] for r in sym_rows), 2),
                )
            )

    def win(vals: list[float]) -> float:
        return round(100 * sum(1 for v in vals if v > 0) / len(vals), 1) if vals else 0.0

    def pack(name: str, rows: list[dict], base_rows: list[tuple[str, float, str]] | None = None) -> dict:
        vals = [r["f10"] for r in rows]
        ex = [r["excess10"] for r in rows]
        out = dict(
            name=name,
            n=len(rows),
            win10=win(vals),
            mean10=round(statistics.mean(vals), 2) if vals else 0,
            excess10=round(statistics.mean(ex), 2) if ex else 0,
        )
        if base_rows is not None:
            bvals = [b[1] for b in base_rows]
            out.update(
                n=len(bvals),
                win10=win(bvals),
                mean10=round(statistics.mean(bvals), 2),
                excess10=0.0,
            )
        return out

    groups = [
        pack("基准：随机一天", [], base),
        pack("MACD 金叉 · 全部", crosses),
        pack("金叉 + 零轴上方", [r for r in crosses if r["above"]]),
        pack("金叉 + 量比 ≥ 1.2", [r for r in crosses if r["vr"] and r["vr"] >= 1.2]),
        pack("金叉 + 站上 60 日线", [r for r in crosses if r["above60"]]),
        pack("金叉 + MA20 上行", [r for r in crosses if r["m20up"]]),
        pack("金叉 + 零轴上方 + 放量", [r for r in crosses if r["above"] and r["vr"] and r["vr"] >= 1.2]),
    ]

    if per_symbol:
        per_symbol.sort(key=lambda x: -x["n"])

    years = sorted({r["date"][:4] for r in crosses})
    base_by_year: dict[str, list[float]] = defaultdict(list)
    for dt, f10, _ in base:
        base_by_year[dt[:4]].append(f10)
    yearly = []
    for y in years:
        vals = [r["f10"] for r in crosses if r["date"][:4] == y]
        bvals = base_by_year.get(y, [])
        yearly.append(
            dict(
                year=y,
                n=len(vals),
                cross_win=win(vals),
                base_win=win(bvals),
                cross_mean=round(statistics.mean(vals), 2) if vals else 0,
                base_mean=round(statistics.mean(bvals), 2) if bvals else 0,
            )
        )

    prior5_vals = [r["prior5"] for r in crosses if r.get("prior5") is not None]

    def pctile(vals: list[float], q: float) -> float:
        if not vals:
            return 0.0
        ordered = sorted(vals)
        return round(ordered[min(int(len(ordered) * q), len(ordered) - 1)], 2)

    buckets = [(-999, -5, "跌超 5%"), (-5, 0, "-5% ~ 0%"), (0, 5, "0% ~ 5%"), (5, 10, "5% ~ 10%"), (10, 999, "涨超 10%")]
    prior5_buckets = []
    for lo, hi, label in buckets:
        rows_in = [r for r in crosses if r.get("prior5") is not None and lo <= r["prior5"] < hi]
        if not rows_in:
            continue
        prior5_buckets.append(
            dict(
                label=label,
                n=len(rows_in),
                share=round(100 * len(rows_in) / max(1, len(prior5_vals)), 1),
                win10=win([r["f10"] for r in rows_in]),
                mean10=round(statistics.mean(r["f10"] for r in rows_in), 2),
            )
        )

    prior5_summary = dict(
        n=len(prior5_vals),
        mean=round(statistics.mean(prior5_vals), 2) if prior5_vals else 0,
        median=round(statistics.median(prior5_vals), 2) if prior5_vals else 0,
        positive=round(100 * sum(1 for v in prior5_vals if v > 0) / len(prior5_vals), 1) if prior5_vals else 0,
        p25=pctile(prior5_vals, 0.25),
        p75=pctile(prior5_vals, 0.75),
        base_mean=round(statistics.mean(base_prior5), 2) if base_prior5 else 0,
        base_positive=round(100 * sum(1 for v in base_prior5 if v > 0) / len(base_prior5), 1) if base_prior5 else 0,
        buckets=prior5_buckets,
    )

    out = dict(
        title="MACD 金叉 全市场回测",
        rule="DIF 上穿 DEA（12/26/9），金叉日收盘入场，持有 10 个交易日",
        since=SINCE,
        until=max(dt for dt, _, _ in base),
        scope=("指定标的" if wanted else "全市场"),
        symbols=symbols,
        cross_count=len(crosses),
        base_count=len(base),
        groups=groups,
        yearly=yearly,
        by_symbol=per_symbol,
        prior5=prior5_summary,
        notes=[
            "基准 = 同期所有股票的所有交易日，同样持有 10 个交易日",
            "超额 = 个股 10 日收益 − 当日全市场平均 10 日收益",
            "样本：前复权日线，剔除上市不足 300 个交易日的标的",
        ],
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["groups"], ensure_ascii=False, indent=1))
    print("by_symbol", json.dumps(per_symbol, ensure_ascii=False))
    print("written", out_path)


if __name__ == "__main__":
    main()
