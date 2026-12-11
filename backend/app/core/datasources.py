from __future__ import annotations

import os

# 每组行情/数据的源优先级。只有存在第二家备选时才值得放进这里；
# 东财板块成分、F10 行业、人气榜、天天基金持仓都是独家数据，不进注册表。
GROUPS: dict[str, dict] = {
    "cn_quote": {
        "label": "A 股行情",
        "chain": ("tencent", "sina"),
        "note": "腾讯稳定；新浪同域名历史上整段不可用时自动跳过",
        "env": "QUANTOP_CN_QUOTE_SOURCES",
    },
    "us_quote": {
        "label": "美股行情",
        "chain": ("sina", "tencent"),
        "note": "新浪独有盘后价；腾讯兜底但没有盘后",
        "env": "QUANTOP_US_QUOTE_SOURCES",
    },
    "us_extended": {
        "label": "美股盘前/盘后",
        "chain": ("nasdaq", "sina"),
        "note": "纳斯达克官方扩展时段接口；失败时退回新浪，两者都没有就只显示收盘",
        "env": "QUANTOP_US_EXTENDED_SOURCES",
    },
    "fx": {
        "label": "美元兑人民币",
        "chain": ("sina", "eastmoney", "ecb"),
        "note": "新浪即期 → 东财 USDCNH → ECB 每日参考价（慢约 3 秒）",
        "env": "QUANTOP_FX_SOURCES",
    },
}


def chain_for(group: str) -> tuple[str, ...]:
    """返回该组实际使用的源顺序，环境变量可以裁剪或重排。"""
    spec = GROUPS[group]
    default: tuple[str, ...] = spec["chain"]
    override = os.environ.get(spec["env"], "").strip()
    if not override:
        return default
    wanted = [part.strip() for part in override.split(",") if part.strip()]
    picked = tuple(item for item in wanted if item in default)
    return picked or default


def override_for(group: str) -> str | None:
    value = os.environ.get(GROUPS[group]["env"], "").strip()
    return value or None


def describe() -> list[dict]:
    """给接口和前端用的只读描述，不含健康状态。"""
    return [
        {
            "key": key,
            "label": spec["label"],
            "note": spec["note"],
            "default_chain": list(spec["chain"]),
            "chain": list(chain_for(key)),
            "env": spec["env"],
            "override": override_for(key),
        }
        for key, spec in GROUPS.items()
    ]
