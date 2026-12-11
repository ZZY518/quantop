from __future__ import annotations

# GICS 一级行业的标准 SPDR 行业 ETF，作为美股板块指数的代理标的。
# 用 ETF 代理的原因：akshare 没有美股板块接口，而这 11 只 ETF 有完整、
# 连续、免费的日线历史，且一一对应 GICS 一级行业。
US_SECTORS: tuple[dict[str, str], ...] = (
    {"symbol": "XLK", "name": "科技", "name_en": "Technology"},
    {"symbol": "XLF", "name": "金融", "name_en": "Financials"},
    {"symbol": "XLV", "name": "医疗", "name_en": "Health Care"},
    {"symbol": "XLY", "name": "可选消费", "name_en": "Consumer Discretionary"},
    {"symbol": "XLP", "name": "必选消费", "name_en": "Consumer Staples"},
    {"symbol": "XLE", "name": "能源", "name_en": "Energy"},
    {"symbol": "XLB", "name": "原材料", "name_en": "Materials"},
    {"symbol": "XLRE", "name": "房地产", "name_en": "Real Estate"},
    {"symbol": "XLU", "name": "公用事业", "name_en": "Utilities"},
    {"symbol": "XLC", "name": "通信服务", "name_en": "Communication Services"},
    {"symbol": "XLI", "name": "工业", "name_en": "Industrials"},
)

US_SECTOR_SYMBOLS: tuple[str, ...] = tuple(item["symbol"] for item in US_SECTORS)
US_SECTOR_BY_SYMBOL: dict[str, dict[str, str]] = {item["symbol"]: item for item in US_SECTORS}
