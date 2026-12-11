from __future__ import annotations

import re
import time
from datetime import date

import requests

from app.data_sources.factory import DataSourceUnavailable

F10_URL = "https://fundf10.eastmoney.com/FundArchivesDatas.aspx"
ROW_RE = re.compile(r"<tr>(.*?)</tr>", re.S)
CODE_RE = re.compile(r"<a href='[^']*?' >([A-Z0-9.\-]+)</a>")
NAME_RE = re.compile(r"<a href='[^']*?'>(.*?)</a>")
WEIGHT_RE = re.compile(r"<td class='toc'>([\d.]+)%</td>")
QUARTER_RE = re.compile(r"(20\d\d)年(\d)季度")
ASOF_RE = re.compile(r"<font class='px12'>([\d-]+)</font>")


class FundHoldingsClient:
    """天天基金 F10 持仓。季报只披露前十大，年报/半年报披露全部持仓。"""

    source = "eastmoney_fund"

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://fundf10.eastmoney.com/",
            }
        )

    def get_quarters(self, code: str, year: int) -> list[dict]:
        params = {
            "type": "jjcc",
            "code": code,
            "topline": 100,
            "year": year,
            "month": "",
        }
        text = ""
        for attempt in range(3):
            try:
                response = self.session.get(F10_URL, params=params, timeout=20)
                if response.status_code in (429, 514):
                    # 天天基金会按频率限流，退避后重试
                    time.sleep(2 + attempt * 3)
                    continue
                response.raise_for_status()
                text = response.content.decode("utf-8", errors="ignore")
                break
            except requests.RequestException as exc:
                if attempt == 2:
                    raise DataSourceUnavailable(f"fund holdings request failed for {code}: {exc}") from exc
                time.sleep(2 + attempt * 2)

        if not text:
            return []
        quarters: list[dict] = []
        segments = text.split("<h4 class='t'")
        for segment in segments[1:]:
            quarter_match = QUARTER_RE.search(segment)
            table = segment.split("<tbody>")[1].split("</tbody>")[0] if "<tbody>" in segment else ""
            rows = self._parse_rows(table)
            if not rows:
                continue
            asof_match = ASOF_RE.search(segment)
            quarters.append(
                {
                    "year": int(quarter_match.group(1)) if quarter_match else year,
                    "quarter": int(quarter_match.group(2)) if quarter_match else 0,
                    "as_of": asof_match.group(1) if asof_match else None,
                    "rows": rows,
                }
            )
        return quarters

    def _parse_rows(self, table: str) -> list[dict]:
        rows: list[dict] = []
        for raw in ROW_RE.findall(table):
            code = CODE_RE.search(raw)
            name = NAME_RE.search(raw)
            weight = WEIGHT_RE.search(raw)
            if not code or not weight:
                continue
            rows.append(
                {
                    "symbol": code.group(1).strip().upper(),
                    "name": _clean(name.group(1)) if name else "",
                    "weight": float(weight.group(1)),
                }
            )
        return rows


def build_holdings(client: FundHoldingsClient, code: str) -> dict:
    """以最近一期年报的全量持仓为底稿，用最新季报的前十大覆盖对应权重。

    季报只披露前十大（约 60~70% 权重），年报才有全部持仓，
    两者结合可以在"时效"和"覆盖度"之间取得平衡。
    """
    today = date.today()
    latest_quarters = client.get_quarters(code, today.year)
    previous_quarters = client.get_quarters(code, today.year - 1)

    all_quarters = sorted(
        latest_quarters + previous_quarters,
        key=lambda item: (item["year"], item["quarter"]),
        reverse=True,
    )
    if not all_quarters:
        return {"holdings": [], "as_of": None, "covered": 0.0, "base_as_of": None}

    latest = all_quarters[0]
    # 半年报/年报才披露全部持仓（季报只有前十大），取最近一期"非前十"的披露当底稿
    base = next((item for item in all_quarters if len(item["rows"]) > 12), None)

    if base is None or base is latest:
        holdings = sorted(latest["rows"], key=lambda item: item["weight"], reverse=True)
        covered = round(sum(item["weight"] for item in holdings), 2)
        return {
            "holdings": holdings,
            "as_of": latest["as_of"],
            "quarter": f"{latest['year']}Q{latest['quarter']}",
            "base_as_of": base["as_of"] if base else None,
            "covered": covered,
            "filled": covered,
        }

    # 季报权重直接采用；剩余仓位用半年报里"未进入季报前十"的标的按原比例填满，
    # 避免两期数据直接相加导致总权重超过 100%。
    latest_symbols = {row["symbol"] for row in latest["rows"]}
    latest_sum = sum(row["weight"] for row in latest["rows"])
    rest = [row for row in base["rows"] if row["symbol"] not in latest_symbols]
    rest_sum = sum(row["weight"] for row in rest)
    budget = max(0.0, 100.0 - latest_sum)
    scale = (budget / rest_sum) if rest_sum else 0.0

    holdings = [dict(row) for row in latest["rows"]]
    holdings += [
        {"symbol": row["symbol"], "name": row["name"], "weight": round(row["weight"] * scale, 4)}
        for row in rest
    ]
    holdings.sort(key=lambda item: item["weight"], reverse=True)
    # covered 表示"实际披露覆盖"的比例（半年报全量合计），不是填充后的 100%
    covered = round(min(100.0, sum(row["weight"] for row in base["rows"])), 2)
    return {
        "holdings": holdings,
        "as_of": latest["as_of"],
        "quarter": f"{latest['year']}Q{latest['quarter']}",
        "base_as_of": base["as_of"],
        "covered": covered,
        "filled": round(sum(row["weight"] for row in holdings), 2),
    }


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
