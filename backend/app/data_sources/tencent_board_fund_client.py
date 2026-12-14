from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation

import requests

logger = logging.getLogger(__name__)

SHANGHAI_TZ = timezone(timedelta(hours=8))

QT_URL = "https://qt.gtimg.cn/q="
FUND_URL = "https://proxy.finance.qq.com/cgi/cgi-bin/fundflow/hsfundtab"
PLATE_URL = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/stockinfo/plateNew"

# 腾讯板块代码（pt + 8 位）分区段
BOARD_RANGES: dict[str, tuple[str, int, int]] = {
    "industry": ("0180", 0, 2000),
    "concept": ("0200", 0, 4500),
    "area": ("0300", 0, 2000),
}

SCAN_BATCH = 60

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
    ),
    "Referer": "https://gu.qq.com/",
    "Accept": "*/*",
}

_LINE_RE = re.compile(r'v_pt(\d+)="([^"]*)"')

_MINUTE_FIELDS = {
    "MainNetInflow": "main_net",
    "SuperNetInflow": "super_net",
    "BigNetInflow": "big_net",
    "NormalNetInflow": "normal_net",
    "SmallNetInflow": "small_net",
    "MainInflow": "main_in",
    "MainOutflow": "main_out",
}


def _to_decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text in {"-", "--"}:
        return None
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


class TencentBoardFundClient:
    """腾讯板块行情 + 板块资金流（主力/超大单/大单/中单/小单）。"""

    source = "tencent"

    def __init__(self, timeout: float = 12.0, workers: int = 8) -> None:
        self.timeout = timeout
        self.workers = workers
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update(HEADERS)

    # ------------------------------------------------------------------ 板块列表

    def scan_boards(self) -> list[dict]:
        """扫描腾讯 pt 代码，返回板块字典：code/name/type/price/pre_close/pct。"""
        boards: list[dict] = []
        for board_type, (prefix, low, high) in BOARD_RANGES.items():
            codes = [f"pt{prefix}{index:04d}" for index in range(low, high)]
            chunks = [codes[i : i + SCAN_BATCH] for i in range(0, len(codes), SCAN_BATCH)]
            with ThreadPoolExecutor(max_workers=min(self.workers, 6)) as pool:
                for text in pool.map(self._fetch_quotes, chunks):
                    boards.extend(self._parse_quotes(text, board_type))
        return boards

    def _fetch_quotes(self, codes: list[str]) -> str:
        for attempt in range(2):
            try:
                response = self.session.get(QT_URL + ",".join(codes), timeout=self.timeout)
                response.encoding = "gbk"
                if response.status_code == 200:
                    return response.text
            except requests.RequestException as exc:
                if attempt == 1:
                    logger.warning("qt quote fetch failed: %s", exc)
        return ""

    @staticmethod
    def _parse_quotes(text: str, board_type: str) -> list[dict]:
        boards: list[dict] = []
        for match in _LINE_RE.finditer(text):
            fields = match.group(2).split("~")
            if len(fields) < 6 or not fields[1]:
                continue
            date_field = fields[30] if len(fields) > 30 else ""
            boards.append(
                {
                    "board_code": match.group(1),
                    "board_name": fields[1].strip(),
                    "board_type": board_type,
                    "price": _to_decimal(fields[3]),
                    "pre_close": _to_decimal(fields[4]),
                    "pct_change": _to_decimal(fields[32]) if len(fields) > 32 else None,
                    "source_time": date_field[:14] or None,
                }
            )
        return boards

    def get_quotes(self, board_codes: list[str]) -> dict[str, dict]:
        """已知板块代码 → 实时行情（现价 / 昨收 / 涨跌幅 / 名称）。"""
        result: dict[str, dict] = {}
        codes = [code if code.startswith("pt") else f"pt{code}" for code in board_codes]
        chunks = [codes[i : i + SCAN_BATCH] for i in range(0, len(codes), SCAN_BATCH)]
        for text in (self._fetch_quotes(chunk) for chunk in chunks):
            for item in self._parse_quotes(text, ""):
                result[item["board_code"]] = item
        return result


    def scan_boards_from_stocks(self, stock_codes: list[str]) -> list[dict]:
        """用个股所属板块反查腾讯板块字典（覆盖 0204xxxx / 02GNxxxx 这类非连续编码）。"""
        boards: dict[str, dict] = {}
        if not stock_codes:
            return []
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            for items in pool.map(self._boards_of_stock, stock_codes):
                for board_code, board_name, board_type in items:
                    if board_code in boards:
                        continue
                    boards[board_code] = {
                        "board_code": board_code,
                        "board_name": board_name,
                        "board_type": board_type,
                    }
        return list(boards.values())

    def _boards_of_stock(self, stock_code: str) -> list[tuple[str, str, str]]:
        try:
            response = self.session.get(PLATE_URL, params={"code": stock_code}, timeout=self.timeout)
            if response.status_code != 200:
                return []
            data = response.json().get("data") or {}
        except (requests.RequestException, ValueError):
            return []
        result: list[tuple[str, str, str]] = []
        for key, board_type in (("concept", "concept"), ("plate", "industry"), ("area", "area")):
            for item in data.get(key) or []:
                board_code = str(item.get("id") or "")
                board_name = str(item.get("name") or "").strip()
                if board_code and board_name:
                    result.append((board_code, board_name, board_type))
        return result

    # ------------------------------------------------------------------ 分钟资金流

    def get_board_series(self, board_code: str) -> dict | None:
        """返回 {board_code, trade_date, points:[{minute, price, pct_change?...}]}"""
        payload = self._fetch_fund(board_code)
        if payload is None:
            return None
        trend = payload.get("todayFundTrend") or {}
        points_raw = trend.get("minList") or []
        points: list[dict] = []
        trade_date: date | None = None
        for item in points_raw:
            stamp = str(item.get("time") or "")
            if len(stamp) < 12:
                continue
            try:
                moment = datetime.strptime(stamp[:12], "%Y%m%d%H%M")
            except ValueError:
                continue
            trade_date = trade_date or moment.date()
            if moment.date() != trade_date:
                continue
            point = {
                "minute": moment.time().replace(second=0, microsecond=0),
                "price": _to_decimal(item.get("Price")),
            }
            for source_key, target_key in _MINUTE_FIELDS.items():
                point[target_key] = _to_decimal(item.get(source_key))
            points.append(point)
        if trade_date is None or not points:
            return None
        return {"board_code": board_code, "trade_date": trade_date, "points": points}

    def _fetch_fund(self, board_code: str) -> dict | None:
        params = {"code": board_code if board_code.startswith("pt") else f"pt{board_code}"}
        for attempt in range(2):
            try:
                response = self.session.get(FUND_URL, params=params, timeout=self.timeout)
                if response.status_code != 200:
                    continue
                payload = response.json()
                if payload.get("code") != 0:
                    logger.warning("fund flow unexpected payload for %s: %s", board_code, payload.get("msg"))
                    return None
                data = payload.get("data") or {}
                if not data.get("todayFundTrend"):
                    return None
                return data
            except (requests.RequestException, ValueError) as exc:
                if attempt == 1:
                    logger.warning("fund flow fetch failed for %s: %s", board_code, exc)
        return None

    def get_boards_series(self, board_codes: list[str]) -> dict[str, dict]:
        """并发抓取多个板块的分钟资金流。"""
        result: dict[str, dict] = {}
        if not board_codes:
            return result
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            for item in pool.map(self.get_board_series, board_codes):
                if item is not None:
                    result[item["board_code"]] = item
        return result


def current_session_minute(now: datetime | None = None) -> time | None:
    """校验当前是否处于连续竞价时段（09:30-11:30 / 13:00-15:00）。"""
    local = (now or datetime.now(SHANGHAI_TZ)).astimezone(SHANGHAI_TZ)
    if local.weekday() >= 5:
        return None
    clock = local.time().replace(second=0, microsecond=0)
    if time(9, 30) <= clock <= time(11, 30):
        return clock
    if time(13, 0) <= clock <= time(15, 0):
        return clock
    return None
