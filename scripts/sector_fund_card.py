#!/usr/bin/env python3
"""午盘 / 收盘「主力资金流向」竖版图文卡 + 可直接发布的文案。

用法：
  python scripts/sector_fund_card.py --session am|pm [--date 2026-12-16] [--top 5]

输出到 data/daily_cards/：
  2026-12-16_am.png / 2026-12-16_am.txt   （同名 .txt 是发布文案）
"""
from __future__ import annotations

import argparse
import json
import urllib.request
from datetime import date, datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "daily_cards"
API = "http://127.0.0.1:8000/api"
ACCOUNT = "资金流研习社"
DISCLAIMER = "主力净流入 = 超大单 + 大单（板块口径，公开数据整理）。盘中数据会变，收盘以最终快照为准。仅为数据记录，不构成投资建议。"


def yi(v: float) -> str:
    return f"{v / 1e8:+.1f} 亿"


def fetch(session: str, day: str | None, top: int) -> dict:
    url = f"{API}/market/sector-funds/video-data?session={session}&top={top}"
    if day:
        url += f"&trade_date={day}"
    with urllib.request.urlopen(url, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    for side in ("inflow", "outflow"):
        data[side] = [row for row in data.get(side, []) if row.get("board_type") != "area"]
    return data


def summarize(data: dict, session: str, top: int) -> tuple[str, str]:
    inflow = data.get("inflow", [])[:top]
    outflow = data.get("outflow", [])[:top]
    in_sum = sum(r["main_net"] for r in inflow)
    out_sum = sum(r["main_net"] for r in outflow)
    top_in = "、".join(r["board_name"] for r in inflow[:2]) or "—"
    top_out = "、".join(r["board_name"] for r in outflow[:2]) or "—"
    word = "上午" if session == "am" else "全天"
    head = f"{word}主力：钱在往 {top_in} 挤，{top_out} 这条线在被卖"
    detail = (
        f"净流入 Top{len(inflow)} 合计 {in_sum / 1e8:+.0f} 亿，"
        f"净流出 Top{len(outflow)} 合计 {out_sum / 1e8:+.0f} 亿。"
    )
    return head, detail


def build_html(data: dict, session: str, head: str, detail: str, top: int) -> str:
    day = data.get("trade_date") or date.today().isoformat()
    minute = data.get("minute") or ("11:30" if session == "am" else "15:00")
    label = "午盘" if session == "am" else "收盘"
    inflow = data.get("inflow", [])[:top]
    outflow = data.get("outflow", [])[:top]
    scale = max([abs(r["main_net"]) for r in inflow + outflow] or [1])

    def rows(items: list[dict], positive: bool) -> str:
        out = []
        for i, r in enumerate(items, 1):
            val = r["main_net"]
            width = max(4, abs(val) / scale * 100)
            color = "#FF5A5F" if positive else "#23B26D"
            out.append(
                f"""
        <div class="row">
          <span class="idx">{i}</span>
          <span class="name">{r['board_name']}</span>
          <span class="val" style="color:{color}">{yi(val)}</span>
          <span class="bar"><i style="width:{width:.1f}%;background:{color}"></i></span>
        </div>"""
            )
        return "".join(out)

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin:0; width:1080px; height:1920px; font-family:"Noto Sans CJK SC","Microsoft YaHei",sans-serif;
         background:#F2F6FC; color:#1F2A44; padding:56px 56px 44px; display:flex; flex-direction:column; }}
  .top {{ display:flex; align-items:baseline; justify-content:space-between; }}
  .title {{ font-size:64px; font-weight:900; letter-spacing:-1px; }}
  .date {{ font-size:34px; font-weight:800; color:#3B7BFF; }}
  .sub {{ margin-top:14px; font-size:30px; color:#5A6A85; font-weight:700; }}
  .head {{ margin-top:28px; font-size:44px; font-weight:900; line-height:1.35; }}
  .detail {{ margin-top:12px; font-size:30px; color:#5A6A85; font-weight:700; }}
  .block {{ margin-top:36px; background:#fff; border:8px solid #1F2A44; border-radius:44px; padding:28px 32px 30px;
            box-shadow: 12px 14px 0 rgba(31,42,68,0.14); }}
  .block h2 {{ margin:0 0 18px; font-size:40px; font-weight:900; display:flex; align-items:center; gap:14px; }}
  .dot {{ width:24px; height:24px; border-radius:50%; display:inline-block; }}
  .row {{ display:grid; grid-template-columns:52px 1fr 210px; align-items:center; gap:10px; padding:10px 0; }}
  .idx {{ font-size:28px; font-weight:900; color:#98A2B3; }}
  .name {{ font-size:38px; font-weight:800; }}
  .val {{ font-size:36px; font-weight:900; text-align:right; font-variant-numeric:tabular-nums; }}
  .bar {{ grid-column:1 / -1; height:18px; background:#EEF2F6; border-radius:9px; overflow:hidden; margin-top:2px; }}
  .bar i {{ display:block; height:100%; border-radius:9px; }}
  .foot {{ margin-top:auto; font-size:24px; color:#7C8AA1; line-height:1.55; }}
  .acct {{ margin-top:18px; font-size:32px; font-weight:900; color:#3B7BFF; }}
</style></head>
<body>
  <div class="top">
    <div class="title">{label}主力资金流向</div>
    <div class="date">{day[5:]} {minute}</div>
  </div>
  <div class="sub">{day} · 板块口径 · 前 {top} 名</div>
  <div class="head">{head}</div>
  <div class="detail">{detail}</div>

  <div class="block">
    <h2><span class="dot" style="background:#FF5A5F"></span>净流入 Top {top}</h2>
    {rows(inflow, True)}
  </div>

  <div class="block">
    <h2><span class="dot" style="background:#23B26D"></span>净流出 Top {top}</h2>
    {rows(outflow, False)}
  </div>

  <div class="foot">{DISCLAIMER}</div>
  <div class="acct">@{ACCOUNT}</div>
</body></html>"""


def caption(data: dict, session: str, head: str, detail: str, top: int) -> str:
    day = data.get("trade_date") or date.today().isoformat()
    label = "午盘" if session == "am" else "收盘"
    minute = data.get("minute") or ("11:30" if session == "am" else "15:00")
    inflow = data.get("inflow", [])[:top]
    outflow = data.get("outflow", [])[:top]
    ins = "、".join(f"{r['board_name']} {yi(r['main_net'])}" for r in inflow)
    outs = "、".join(f"{r['board_name']} {yi(r['main_net'])}" for r in outflow)
    return (
        f"{day[5:]} {label}资金｜{day} {minute} 快照\n\n"
        f"{head}\n{detail}\n\n"
        f"净流入：{ins}\n"
        f"净流出：{outs}\n\n"
        f"口径：{DISCLAIMER}\n"
        f"@{ACCOUNT}｜每天 11:35 / 15:10 更新"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", choices=["am", "pm"], default="pm")
    ap.add_argument("--date", default=None)
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--no-shot", action="store_true")
    ap.add_argument("--push", action="store_true", help="生成后推送到微信（openclaw message send）")
    args = ap.parse_args()

    data = fetch(args.session, args.date, args.top)
    head, detail = summarize(data, args.session, args.top)
    day = data.get("trade_date") or datetime.now().date().isoformat()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    base = OUT_DIR / f"{day}_{args.session}"

    html = build_html(data, args.session, head, detail, args.top)
    (base.with_suffix(".html")).write_text(html, encoding="utf-8")
    (base.with_suffix(".txt")).write_text(caption(data, args.session, head, detail, args.top), encoding="utf-8")

    if not args.no_shot:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
            page.goto(base.with_suffix(".html").as_uri())
            page.wait_for_timeout(400)
            page.screenshot(path=str(base.with_suffix(".png")))
            browser.close()
    print(base.with_suffix(".png"))
    text = (base.with_suffix(".txt")).read_text(encoding="utf-8")
    print(text)

    if args.push:
        import subprocess

        subprocess.run(
            [
                "openclaw", "message", "send",
                "--channel", "openclaw-weixin",
                "--account", "cebc2304dd30-im-bot",
                "--target", "o9cq805UBDYrWnTO6ukIEsXhsNQ8@im.wechat",
                "--message", text,
                "--media", str(base.with_suffix(".png")),
            ],
            check=True,
        )
        print("pushed")


if __name__ == "__main__":
    main()
