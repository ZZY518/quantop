from __future__ import annotations

import time
import math
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation

import requests

from app.data_sources.factory import DataSourceUnavailable

SHANGHAI_TZ = timezone(timedelta(hours=8))

SECTOR_TYPE_CODES = {"industry": "2", "concept": "3"}
WINDOW_FIELDS = {
    "today": {
        "sort": "f62",
        "stat": "1",
        "pct": "f3",
        "main": "f62",
        "ratio": "f184",
        "top_name": "f204",
        "top_code": "f205",
    },
    "5d": {
        "sort": "f164",
        "stat": "5",
        "pct": "f109",
        "main": "f164",
        "ratio": "f165",
        "top_name": "f257",
        "top_code": "f258",
    },
    "10d": {
        "sort": "f174",
        "stat": "10",
        "pct": "f160",
        "main": "f174",
        "ratio": "f175",
        "top_name": "f260",
        "top_code": "f261",
    },
}


class EastmoneySectorFundClient:
    source = "eastmoney"
    urls = (
        "https://push2.eastmoney.com/api/qt/clist/get",
        "https://push2delay.eastmoney.com/api/qt/clist/get",
    )

    def __init__(self) -> None:
        self._preferred_url: str | None = None
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
                ),
                "Referer": "https://data.eastmoney.com/bkzj/hy.html",
                "Accept": "application/json,text/plain,*/*",
            }
        )

    def get_rank(self, sector_type: str, window: str = "today") -> tuple[list[dict], datetime]:
        if sector_type not in SECTOR_TYPE_CODES:
            raise ValueError(f"unsupported sector type: {sector_type}")
        if window not in WINDOW_FIELDS:
            raise ValueError(f"unsupported window: {window}")

        config = WINDOW_FIELDS[window]
        fields = {
            "f12",
            "f14",
            "f124",
            config["pct"],
            config["main"],
            config["ratio"],
            config["top_name"],
            config["top_code"],
        }
        params = {
            "pn": 1,
            "pz": 500,
            "po": 1,
            "np": 1,
            "ut": "b2884a393a59ad64002292a3e90d46a5",
            "fltt": 2,
            "invt": 2,
            "fid0": config["sort"],
            "fid": config["sort"],
            "fs": f"m:90+t:{SECTOR_TYPE_CODES[sector_type]}",
            "stat": config["stat"],
            "fields": ",".join(sorted(fields)),
            "_": int(time.time() * 1000),
        }
        payload = self._request(params)
        data = payload.get("data") or {}
        diff = self._diff_rows(data.get("diff"))
        if not diff:
            raise DataSourceUnavailable(f"Eastmoney returned no {sector_type} {window} sector fund rows")
        total = int(data.get("total") or len(diff))
        page_size = len(diff)
        for page in range(2, math.ceil(total / page_size) + 1):
            page_params = {**params, "pn": page, "_": int(time.time() * 1000)}
            page_payload = self._request(page_params)
            page_rows = self._diff_rows((page_payload.get("data") or {}).get("diff"))
            if not page_rows:
                break
            diff.extend(page_rows)

        rows = []
        source_times = []
        for position, item in enumerate(diff, start=1):
            source_time = self._source_time(item.get("f124"))
            if source_time is not None:
                source_times.append(source_time)
            code = str(item.get("f12") or "").strip()
            name = str(item.get("f14") or "").strip()
            if not code or not name:
                continue
            rows.append(
                {
                    "rank": position,
                    "sector_code": code,
                    "sector_name": name,
                    "pct_change": self._decimal(item.get(config["pct"])),
                    "main_net_inflow": self._decimal(item.get(config["main"])),
                    "main_net_ratio": self._decimal(item.get(config["ratio"])),
                    "top_stock_name": self._text_or_none(item.get(config["top_name"])),
                    "top_stock_code": self._text_or_none(item.get(config["top_code"])),
                }
            )
        if not rows:
            raise DataSourceUnavailable(f"Eastmoney returned no usable {sector_type} {window} sector fund rows")
        if not source_times:
            raise DataSourceUnavailable("Eastmoney sector fund response has no source timestamp")
        return rows, max(source_times)

    def _request(self, params: dict) -> dict:
        last_error: Exception | None = None
        urls = self.urls
        if self._preferred_url is not None:
            urls = (self._preferred_url,) + tuple(url for url in self.urls if url != self._preferred_url)
        for url in urls:
            for attempt in range(2):
                try:
                    response = self.session.get(url, params=params, timeout=(5, 20))
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise ValueError("response is not an object")
                    self._preferred_url = url
                    return payload
                except (requests.RequestException, ValueError) as exc:
                    last_error = exc
                    if attempt == 0:
                        time.sleep(1)
        raise DataSourceUnavailable(f"Eastmoney sector fund request failed: {last_error}") from last_error

    @staticmethod
    def _decimal(value) -> Decimal | None:
        if value in (None, "", "-"):
            return None
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError):
            return None

    @staticmethod
    def _text_or_none(value) -> str | None:
        text = str(value or "").strip()
        return text if text and text != "-" else None

    @staticmethod
    def _source_time(value) -> datetime | None:
        try:
            timestamp = int(value)
        except (TypeError, ValueError):
            return None
        if timestamp <= 0:
            return None
        return datetime.fromtimestamp(timestamp, SHANGHAI_TZ)

    @staticmethod
    def _diff_rows(value) -> list[dict]:
        if isinstance(value, dict):
            return list(value.values())
        if isinstance(value, list):
            return value
        return []
