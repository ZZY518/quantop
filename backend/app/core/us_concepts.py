from __future__ import annotations

# 美股概念板块：概念名沿用 A 股口径（与东方财富概念板块一致），
# 成分股取美股同赛道标的，按流动性/代表性排序。
# 这些成分是人工维护的，不是任何官方分类；新增/剔除标的直接改这个列表即可。
US_CONCEPTS: tuple[dict, ...] = (
    {"name": "AI算力", "emoji": "🧠", "unlisted": ("OpenAI", "xAI", "Anthropic"), "symbols": (
        "NVDA", "AMD", "AVGO", "SMCI", "VRT", "ANET", "MRVL", "TSM", "CRDO", "ALAB", "ARM", "MPWR", "DELL", "MU",
    )},
    {"name": "CPO", "emoji": "💡", "symbols": (
        "COHR", "LITE", "AAOI", "FN", "CIEN", "AVGO", "MRVL", "POET", "IPGP", "MTSI", "SMTC",
    )},
    {"name": "半导体", "emoji": "💻", "symbols": (
        "AMD", "AVGO", "TSM", "AMAT", "LRCX", "ASML", "INTC", "QCOM",
        "MU", "TXN", "ADI", "MRVL", "KLAC", "ON", "NXPI", "ARM",
    )},
    {"name": "存储", "emoji": "💾", "symbols": ("MU", "WDC", "STX", "SNDK", "SIMO", "MRVL", "NTAP")},
    {"name": "数据中心", "emoji": "🏢", "symbols": (
        "EQIX", "DLR", "AMT", "IRM", "VRT", "ANET", "SMCI", "DELL", "PWR", "ETN",
    )},
    {"name": "云计算", "emoji": "☁️", "symbols": (
        "MSFT", "AMZN", "GOOGL", "ORCL", "CRM", "SNOW", "NOW", "ADBE", "WDAY", "DDOG", "MDB", "NET",
    )},
    {"name": "商业航天", "emoji": "🚀", "unlisted": ("SpaceX", "Blue Origin"),
     "symbols": ("RKLB", "ASTS", "RDW", "SPCE", "PL", "BKSY", "LUNR")},
    {"name": "卫星", "emoji": "🛰", "unlisted": ("Starlink（SpaceX）",),
     "symbols": ("ASTS", "IRDM", "GSAT", "VSAT", "GILT", "PL", "BKSY")},
    {"name": "机器人", "emoji": "🤖", "symbols": (
        "ISRG", "SYM", "TSLA", "ROK", "TER", "PATH", "CGNX", "ZBRA", "PTC",
    )},
    {"name": "自动驾驶", "emoji": "🚗", "symbols": (
        "TSLA", "MBLY", "AUR", "PONY", "HSAI", "LAZR", "INVZ", "OUST", "QCOM", "NVDA",
    )},
    {"name": "核电", "emoji": "☢️", "symbols": (
        "CEG", "VST", "CCJ", "LEU", "OKLO", "SMR", "NNE", "NXE", "UEC", "DNN", "BWXT", "LTBR",
    )},
    {"name": "电网", "emoji": "⚡", "symbols": (
        "ETN", "PWR", "GEV", "NEE", "AEP", "VRT", "HUBB", "WCC", "GNRC", "ARRY", "ROK",
    )},
    {"name": "军工", "emoji": "🛡", "symbols": (
        "LMT", "RTX", "NOC", "GD", "LHX", "KTOS", "BA", "HII", "TXT", "CW", "AVAV", "LDOS",
    )},
    {"name": "新能源", "emoji": "🌱", "symbols": ("FSLR", "ENPH", "NEE", "PLUG", "BE", "RUN", "SEDG", "ARRY", "CWEN")},
    {"name": "光伏", "emoji": "☀️", "symbols": (
        "FSLR", "ENPH", "SEDG", "RUN", "TAN", "ARRY", "CSIQ", "JKS", "NXT", "SHLS",
    )},
    {"name": "锂电池", "emoji": "🔧", "symbols": (
        "ALB", "SQM", "TSLA", "LAC", "ENVX", "QS", "PLL", "SLDP", "AMPX", "MVST", "EOSE",
    )},
    {"name": "石油", "emoji": "🛢", "symbols": (
        "XOM", "CVX", "COP", "OXY", "SLB", "EOG", "PSX", "VLO", "MPC", "HAL", "FANG", "DVN",
    )},
    {"name": "天然气", "emoji": "🔥", "symbols": ("LNG", "EQT", "AR", "CTRA", "SWN", "RRC", "EXE", "TRGP")},
    {"name": "铜有色", "emoji": "🟠", "symbols": (
        "FCX", "SCCO", "AA", "MP", "COPX", "TECK", "RIO", "BHP", "VALE", "XME",
    )},
    {"name": "黄金", "emoji": "🪙", "symbols": (
        "NEM", "GOLD", "AEM", "KGC", "GDX", "AU", "GFI", "HL", "PAAS", "WPM",
    )},
    {"name": "银行金融", "emoji": "🏦", "symbols": (
        "JPM", "BAC", "GS", "MS", "C", "WFC", "SCHW", "BLK", "USB", "PNC", "TFC", "COF", "AXP",
    )},
    {"name": "生物医药", "emoji": "💊", "symbols": (
        "AMGN", "GILD", "VRTX", "REGN", "MRNA", "BIIB", "ABBV", "BMY", "JNJ",
    )},
    {"name": "消费", "emoji": "🛒", "symbols": (
        "WMT", "COST", "PG", "KO", "PEP", "MCD", "PM", "MO", "MDLZ", "CL", "KMB", "TGT",
    )},
    {"name": "稀土永磁", "emoji": "🧲", "symbols": ("MP", "REMX", "USAR", "TMC")},
    {"name": "创新药", "emoji": "🧬", "symbols": (
        "LLY", "MRK", "PFE", "NVO", "AZN", "SNY", "GSK", "ARGX", "BNTX",
    )},
    {"name": "量子计算", "emoji": "🌀", "unlisted": ("PsiQuantum",),
     "symbols": ("IONQ", "RGTI", "QBTS", "IBM", "GOOGL", "MSFT", "ARQQ")},
    {"name": "固态电池", "emoji": "🔋", "symbols": ("QS", "SLDP", "ENVX", "AMPX", "MVST", "SES")},
    {"name": "消费电子", "emoji": "📱", "symbols": ("AAPL", "DELL", "HPQ", "GRMN", "SONO", "LOGI", "MSI", "SONY")},
    {"name": "低空经济", "emoji": "✈️", "symbols": ("JOBY", "ACHR", "EH", "EVTL", "ARKX")},
    {"name": "医疗器械", "emoji": "🩺", "symbols": (
        "MDT", "ABT", "SYK", "BSX", "ISRG", "ZBH", "EW", "DXCM", "PODD", "GEHC", "BAX",
    )},
)

US_CONCEPT_SYMBOLS: tuple[str, ...] = tuple(
    sorted({symbol for concept in US_CONCEPTS for symbol in concept["symbols"]})
)


def concept_symbols(name: str) -> set[str]:
    for concept in US_CONCEPTS:
        if concept["name"] == name:
            return set(concept["symbols"])
    return set()
