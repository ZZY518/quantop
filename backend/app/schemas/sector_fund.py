from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class SectorFundRankItem(BaseModel):
    rank: int
    sector_code: str
    sector_name: str
    pct_change: Decimal | None
    main_net_inflow: Decimal | None
    main_net_ratio: Decimal | None
    top_stock_name: str | None
    top_stock_code: str | None


class SectorFundRankRead(BaseModel):
    sector_type: str
    window: str
    trade_date: date | None
    captured_at: datetime | None
    source: str | None
    rows: list[SectorFundRankItem]


class SectorFundPoint(BaseModel):
    time: str
    main_net_inflow: Decimal | None
    pct_change: Decimal | None


class SectorFundSeries(BaseModel):
    sector_code: str
    sector_name: str
    latest_main_net_inflow: Decimal | None
    latest_pct_change: Decimal | None
    points: list[SectorFundPoint]


class SectorFundIntradayRead(BaseModel):
    sector_type: str
    trade_date: date | None
    captured_at: datetime | None
    slots: list[str]
    series: list[SectorFundSeries]
    collected_slots: int
