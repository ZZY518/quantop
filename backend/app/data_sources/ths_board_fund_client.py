from __future__ import annotations

import logging
from decimal import Decimal, InvalidOperation

logger = logging.getLogger(__name__)

# 同花顺板块资金流字段（单位：亿元 / %）
_FIELD_MAP = {
    "行业": "board_name",
    "行业指数": "price",
    "行业-涨跌幅": "pct_change",
    "流入资金": "main_in",
    "流出资金": "main_out",
    "净额": "main_net",
    "领涨股": "lead_stock",
}


def _to_decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text in {"-", "--", "nan", "None"}:
        return None
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


class ThsBoardFundClient:
    """同花顺板块资金流（概念 + 行业，净额口径，单位亿 → 元）。"""

    source = "ths"

    def get_board_fund_flow(self) -> list[dict]:
        import akshare as ak

        rows: list[dict] = []
        for board_type, fetch in (
            ("concept", ak.stock_fund_flow_concept),
            ("industry", ak.stock_fund_flow_industry),
        ):
            frame = fetch(symbol="即时")
            if frame is None or len(frame) == 0:
                continue
            for record in frame.to_dict("records"):
                name = str(record.get("行业") or "").strip()
                if not name:
                    continue
                main_net = _to_decimal(record.get("净额"))
                main_in = _to_decimal(record.get("流入资金"))
                main_out = _to_decimal(record.get("流出资金"))
                rows.append(
                    {
                        "board_code": f"THS-{name}",
                        "board_name": name,
                        "board_type": board_type,
                        "price": _to_decimal(record.get("行业指数")),
                        "pct_change": _to_decimal(record.get("行业-涨跌幅")),
                        # 同花顺给的亿元，统一换成元
                        "main_net": main_net * 100000000 if main_net is not None else None,
                        "main_in": main_in * 100000000 if main_in is not None else None,
                        "main_out": main_out * 100000000 if main_out is not None else None,
                        "lead_stock": str(record.get("领涨股") or ""),
                    }
                )
        return rows


def ths_board_code(board_name: str) -> str:
    return f"THS-{board_name}"
