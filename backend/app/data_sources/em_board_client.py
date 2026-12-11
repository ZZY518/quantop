from __future__ import annotations

import json
import time
import urllib.parse
from pathlib import Path
from threading import Lock, Thread

import requests

from app.data_sources.factory import DataSourceUnavailable

BASE_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
REPORT_NAME = "RPT_F10_CORETHEME_BOARDTYPE"
PAGE_SIZE = 200
CACHE_FILE = Path(__file__).resolve().parents[3] / "data" / "em_board_cache.json"
CACHE_TTL_SECONDS = 24 * 3600
# 股票的二级行业基本不会变，缓存放长一点，少打那个慢接口
INDUSTRY_TTL_SECONDS = 7 * 24 * 3600

# 东财这个接口有时候 40 秒才响应，过期后先用旧数据、后台再悄悄更新
_refresh_lock = Lock()
_refreshing: set[str] = set()

# 东方财富"核心题材"板块。华为未上市，这里用其生态板块的成分股。
HUAWEI_BOARDS: tuple[str, ...] = (
    "华为昇腾",
    "华为鲲鹏",
    "华为海思",
    "华为欧拉",
    "鸿蒙概念",
)


class EastmoneyBoardClient:
    """东方财富 F10 板块成分。按板块名查询，返回该板块的全部 A 股。"""

    source = "eastmoney_board"

    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0",
                "Referer": "https://data.eastmoney.com/",
            }
        )

    def get_members(self, board_name: str, force: bool = False) -> list[dict]:
        cache = _load_cache()
        entry = cache.get(board_name)
        if entry and not force:
            if time.time() - entry.get("ts", 0) < CACHE_TTL_SECONDS:
                return entry["members"]
            # 过期了也先返回旧成分，后台线程去更新，避免用户等 40 秒
            _refresh_members_in_background(board_name)
            return entry["members"]

        members = self._fetch_all_pages(board_name)
        cache[board_name] = {"ts": time.time(), "members": members}
        _save_cache(cache)
        return members

    def _fetch_all_pages(self, board_name: str) -> list[dict]:
        members: list[dict] = []
        page = 1
        while True:
            payload = self._fetch_page(board_name, page)
            data = (payload.get("result") or {}).get("data") or []
            pages = (payload.get("result") or {}).get("pages") or 0
            for item in data:
                members.append(
                    {
                        "code": item.get("SECURITY_CODE"),
                        "name": item.get("SECURITY_NAME_ABBR"),
                        "secucode": item.get("SECUCODE"),
                    }
                )
            if page >= pages or not data:
                break
            page += 1
            time.sleep(0.15)
        return members

    def _fetch_page(self, board_name: str, page: int) -> dict:
        params = {
            "reportName": REPORT_NAME,
            "columns": "SECUCODE,SECURITY_CODE,SECURITY_NAME_ABBR,BOARD_CODE,BOARD_NAME",
            "filter": f'(BOARD_NAME="{board_name}")',
            "pageSize": PAGE_SIZE,
            "pageNumber": page,
            "sortColumns": "SECURITY_CODE",
            "sortTypes": 1,
        }
        try:
            response = self.session.get(BASE_URL, params=params, timeout=20)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            raise DataSourceUnavailable(f"eastmoney board request failed for {board_name}: {exc}") from exc


    def get_industry(self, secucode: str) -> str:
        """返回该股的二级行业（东财 F10 行业分类），失败返回空串。"""
        key = f"ind:{secucode}"
        cache = _load_cache()
        entry = cache.get(key)
        if entry and time.time() - entry.get("ts", 0) < INDUSTRY_TTL_SECONDS:
            return entry.get("industry", "")

        industry = self._fetch_industry(secucode)
        if industry:
            cache[key] = {"ts": time.time(), "industry": industry}
            _save_cache(cache)
        return industry

    def _fetch_industry(self, secucode: str) -> str:
        # 东财 F10 的 code 参数是 "SH600519" 这种顺序，与 SECUCODE 相反
        code = f"{secucode[-2:]}{secucode[:6]}"
        url = "https://emweb.securities.eastmoney.com/PC_HSF10/CoreConception/PageAjax"
        try:
            response = self.session.get(url, params={"code": code}, timeout=15)
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError):
            return ""

        ranked = []
        for item in payload.get("ssbk") or []:
            try:
                rank = int(item.get("BOARD_RANK") or 99)
            except (TypeError, ValueError):
                rank = 99
            ranked.append((rank, item.get("BOARD_NAME") or ""))
        # BOARD_RANK 1/2/3 是行业三级分类，取二级作为"环节"
        for rank, name in sorted(ranked):
            if rank == 2 and name:
                return name
        for rank, name in sorted(ranked):
            if rank <= 3 and name:
                return name
        return ""


def segment_of_industry(industry: str) -> str:
    """把东财二级行业映射成产业链环节。"""
    name = (industry or "").replace("Ⅱ", "").replace("Ⅲ", "").strip()
    mapping = (
        ("半导体", "芯片"),
        ("光学光电子", "光模块/光电"),
        ("元件", "PCB/元件"),
        ("消费电子", "消费电子"),
        ("黑色家电", "消费电子"),
        ("通信设备", "通信设备"),
        ("通信服务", "通信服务"),
        ("计算机设备", "服务器/整机"),
        ("IT服务", "IT服务"),
        ("软件开发", "软件/生态"),
        ("电子化学品", "电子材料"),
        ("其他电子", "电子元件"),
        ("军工电子", "军工电子"),
        ("专用设备", "设备"),
        ("通用设备", "设备"),
        ("专业工程", "工程集成"),
        ("金属新材料", "材料"),
        ("小金属", "材料"),
        ("塑料", "材料"),
        ("汽车零部件", "汽车零部件"),
    )
    for keyword, segment in mapping:
        if keyword in name:
            return segment
    return name or "其他"


def _refresh_members_in_background(board_name: str) -> None:
    with _refresh_lock:
        if board_name in _refreshing:
            return
        _refreshing.add(board_name)

    def run() -> None:
        try:
            members = EastmoneyBoardClient()._fetch_all_pages(board_name)
            cache = _load_cache()
            cache[board_name] = {"ts": time.time(), "members": members}
            _save_cache(cache)
        except Exception:
            pass
        finally:
            with _refresh_lock:
                _refreshing.discard(board_name)

    Thread(target=run, daemon=True, name=f"board-refresh-{board_name}").start()


def _load_cache() -> dict:
    if not CACHE_FILE.exists():
        return {}
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_cache(cache: dict) -> None:
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
