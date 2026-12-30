from datetime import date, datetime, timezone
import base64
import io
import re
import subprocess
import sys
import json
import zipfile
from uuid import uuid4
import shutil
from pathlib import Path
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import delete, desc, select, text
from sqlalchemy.orm import Session

from app.core.constants import FACTOR_SET, FACTOR_VERSION, SCORE_VERSION
from app.core.database import SessionLocal, get_db
from app.core.datasources import describe as describe_datasources
from app.core.runtime_state import SUPPORTED_DATA_SOURCES, get_data_source, request_stop, set_data_source
from app.core.us_sectors import US_SECTORS
from app.core.ws_logs import log_broadcaster, publish_sync_log
from app.models.sync_log import SyncTaskLog
from app.data_sources import quote_health
from app.data_sources.factory import DataSourceUnavailable
from app.models.domain import Job
from app.models.scheduler_config import SchedulerConfig, SUPPORTED_TASK_TYPES
from app.schemas.scheduler_config import (
    SchedulerConfigCreate,
    SchedulerConfigRead,
    SchedulerConfigUpdate,
)
from app.schemas.domain import (
    AssetRead,
    BacktestRunRead,
    FactorValueRead,
    JobCreate,
    JobRead,
    MarketBarRead,
    ScoreRankRead,
    StrategySignalRead,
)
from app.services.job_service import cancel_job, create_job
from app.services.huawei_service import get_huawei_board, list_huawei_boards
from app.services.concept_tag_service import tags_for
from app.services.institution_service import list_institution_flows
from app.services.new_high_service import list_new_highs, resolve_buy_date, resolve_rank_items
from app.services.qdii_service import get_qdii_detail, list_qdii_funds
from app.services.query_service import (
    get_asset,
    get_backtest,
    list_assets,
    list_bars,
    list_factor_series,
    list_hot_trend_scored_candidates,
    list_hot_trend_candidates,
    list_jobs,
    list_quotes,
    list_score_rank,
    list_signals,
    ma5_pullback_backtest,
)
from app.services.sync_bridge_service import run_listing_history_task, run_rebuild_task, run_sync_task
from app.services.sync_service import SyncService
from app.services.us_concept_service import list_us_concepts
from app.services.us_sector_service import list_us_sectors
from app.services.video_render_service import VIDEO_ROOT, list_music
from app.services.hot_rank_service import hot_rank
from app.jobs.scheduler import get_scheduler, reload_scheduler_jobs

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/assets", response_model=list[AssetRead])
def assets(db: Session = Depends(get_db)):
    return list_assets(db)


@router.get("/stocks")
def list_stocks(db: Session = Depends(get_db)):
    return list_assets(db)


@router.get("/assets/{symbol}", response_model=AssetRead)
def asset_detail(symbol: str, db: Session = Depends(get_db)):
    asset = get_asset(db, symbol)
    if asset is None:
        raise HTTPException(status_code=404, detail="asset not found")
    return asset


@router.get("/stocks/{symbol}")
def get_stock(symbol: str, db: Session = Depends(get_db)):
    return asset_detail(symbol, db)


@router.get("/market/bars", response_model=list[MarketBarRead])
def market_bars(
    symbol: str,
    period: str = Query(default="1d", pattern="^(1d|1w|1m)$"),
    limit: int = Query(default=240, ge=1, le=12000),
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
):
    return list_bars(
        db,
        symbol=symbol,
        period=period,
        limit=limit,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/stocks/{symbol}/daily", response_model=list[MarketBarRead])
def get_stock_daily(
    symbol: str,
    limit: int = Query(default=120, ge=1, le=12000),
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
):
    return list_bars(
        db,
        symbol=symbol,
        period="1d",
        limit=limit,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/stocks/{symbol}/bars", response_model=list[MarketBarRead])
def get_stock_bars(
    symbol: str,
    period: str = Query(default="1d", pattern="^(1d|1w|1m)$"),
    limit: int = Query(default=240, ge=1, le=12000),
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
):
    return list_bars(
        db,
        symbol=symbol,
        period=period,
        limit=limit,
        start_date=start_date,
        end_date=end_date,
    )


@router.post("/stocks/{symbol}/sync")
def sync_stock_daily(
    symbol: str,
    period: str = Query(default="1d", pattern="^(1d|1w|1m)$"),
    db: Session = Depends(get_db),
):
    if period != "1d":
        raise HTTPException(status_code=400, detail="video page supports 1d bars only")
    service = SyncService(db)
    return service.sync_daily_for_video(symbol, end_date=date.today())


@router.post("/stocks/{symbol}/sync-listing-date")
def sync_stock_listing_date(
    symbol: str,
    db: Session = Depends(get_db),
):
    list_date = _resolve_stock_listing_date(db, symbol)
    if list_date is None:
        raise HTTPException(status_code=404, detail="listing date not found")
    return {"symbol": symbol, "list_date": list_date}


@router.post("/stocks/{symbol}/sync-listing-history")
def sync_stock_listing_history(
    symbol: str,
    db: Session = Depends(get_db),
):
    row = db.execute(
        text("SELECT list_date FROM asset WHERE symbol = :s"),
        {"s": symbol},
    ).first()
    list_date = row[0] if row else None
    if isinstance(list_date, str):
        list_date = date.fromisoformat(list_date[:10])
    service = SyncService(db)
    try:
        return service.sync_listing_history_for_video(symbol, list_date)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/sync/us-stock")
def sync_us_stock(
    symbol: str = Query(..., min_length=1, max_length=16),
    years: int = Query(default=0, ge=0, le=50),
    db: Session = Depends(get_db),
):
    service = SyncService(db)
    start_date = date(date.today().year - years, 1, 1) if years and years > 0 else None
    try:
        return service.sync_us_stock(symbol, start_date=start_date)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DataSourceUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _normalize_cn_symbol(symbol: str) -> str:
    code = symbol.strip().lower().split(".")[0].zfill(6)
    if code.startswith(("6", "9")):
        return f"{code}.SH"
    return f"{code}.SZ"


@router.post("/sync/cn-stock")
def sync_cn_stock(
    symbol: str = Query(..., min_length=1, max_length=16),
    db: Session = Depends(get_db),
):
    service = SyncService(db)
    try:
        return service.sync_cn_stock(symbol)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/market/quotes", response_model=list[MarketBarRead])
def market_quotes(
    trade_date: date | None = None,
    period: str = Query(default="1d", pattern="^(1d|1w|1m)$"),
    limit: int = Query(default=500, ge=1, le=5000),
    db: Session = Depends(get_db),
):
    return list_quotes(db, trade_date=trade_date, period=period, limit=limit)


@router.get("/market/rank")
def get_market_rank(
    limit: int = Query(default=20, ge=1, le=500),
    rank_type: str = Query(default="pct_chg", pattern="^(pct_chg|score)$"),
    db: Session = Depends(get_db),
):
    if rank_type == "score":
        return list_score_rank(db, period="1d", trade_date=None, score_version=SCORE_VERSION, limit=limit)
    rows = list_quotes(db, trade_date=None, period="1d", limit=5000)
    rows.sort(key=lambda row: float(row.get("pct_chg") or 0), reverse=True)
    return rows[:limit]


@router.get("/market/factor-scores")
def get_factor_score_rank(
    period: str = Query(default="1d", pattern="^(1d|1w|1m)$"),
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return list_score_rank(db, period=period, trade_date=None, score_version=SCORE_VERSION, limit=limit)


@router.get("/market/hot-trend-candidates")
def get_hot_trend_candidates(
    amount_limit: int = Query(default=100, ge=1, le=500),
    hot_limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    try:
        return list_hot_trend_candidates(db, amount_limit=amount_limit, hot_limit=hot_limit)
    except DataSourceUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/market/hot-trend-scored-candidates")
def get_hot_trend_scored_candidates(
    amount_limit: int = Query(default=100, ge=1, le=500),
    hot_limit: int = Query(default=100, ge=1, le=200),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    try:
        return list_hot_trend_scored_candidates(db, amount_limit=amount_limit, hot_limit=hot_limit, limit=limit)
    except DataSourceUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/market/ma5-pullback/watchlist")
def get_ma5_price_watchlist(
    amount_limit: int = Query(default=100, ge=20, le=500),
    hot_limit: int = Query(default=100, ge=20, le=300),
    db: Session = Depends(get_db),
):
    """价格盯盘候选池：最新收盘候选 + 次一交易日盘中 MA5/MA20 触达状态。"""
    from app.services.price_watch_service import build_price_watchlist

    try:
        return build_price_watchlist(db, amount_limit=amount_limit, hot_limit=hot_limit)
    except DataSourceUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/market/ma5-pullback-backtest")
def get_ma5_pullback_backtest(
    amount_limit: int = Query(default=100, ge=1, le=500),
    hot_limit: int = Query(default=100, ge=1, le=200),
    hold_days: int = Query(default=5, ge=1, le=20),
    recent_limit: int = Query(default=50, ge=1, le=200),
    lookback_days: int = Query(default=500, ge=60, le=3000),
    db: Session = Depends(get_db),
):
    return ma5_pullback_backtest(
        db,
        amount_limit=amount_limit,
        hot_limit=hot_limit,
        hold_days=hold_days,
        recent_limit=recent_limit,
        lookback_days=lookback_days,
    )


@router.get("/market/hot-rank")
def get_market_hot_rank(
    limit: int = Query(default=50, ge=1, le=200),
    refresh: bool = False,
    db: Session = Depends(get_db),
):
    try:
        return hot_rank(limit, db=db, refresh=refresh)
    except DataSourceUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/factors/series", response_model=list[FactorValueRead])
def factor_series(
    symbol: str,
    period: str = Query(default="1d", pattern="^(1d|1w|1m)$"),
    limit: int = Query(default=240, ge=1, le=2000),
    db: Session = Depends(get_db),
):
    return list_factor_series(db, symbol, period, FACTOR_SET, FACTOR_VERSION, limit)


@router.get("/stocks/{symbol}/chart")
def get_stock_chart(
    symbol: str,
    period: str = Query(default="1d", pattern="^(1d|1w|1m)$"),
    limit: int = Query(default=240, ge=1, le=2000),
    db: Session = Depends(get_db),
):
    bars = list_bars(db, symbol=symbol, period=period, limit=limit)
    factors = list_factor_series(
        db,
        symbol=symbol,
        period=period,
        factor_set=FACTOR_SET,
        factor_version=FACTOR_VERSION,
        limit=limit,
    )
    factor_by_date = {row["trade_date"]: row["values"] for row in factors}
    result = []
    for bar in bars:
        values = factor_by_date.get(bar.trade_date, {})
        result.append(
            {
                "symbol": bar.symbol,
                "period": bar.period,
                "trade_date": bar.trade_date,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
                "volume": bar.volume,
                "amount": bar.amount,
                "adjust": bar.adjust,
                "pre_close": bar.pre_close,
                "change_amount": bar.change_amount,
                "pct_chg": bar.pct_chg,
                "ma5": values.get("ma5"),
                "ma10": values.get("ma10"),
                "ma20": values.get("ma20"),
                "ma60": values.get("ma60"),
                "macd": values.get("macd"),
                "macd_signal": values.get("macd_signal"),
                "macd_hist": values.get("macd_hist"),
            }
        )
    return result


@router.get("/stocks/{symbol}/bar-factors")
def get_stock_bar_factors(
    symbol: str,
    period: str = Query(default="1d", pattern="^(1d|1w|1m)$"),
    limit: int = Query(default=240, ge=1, le=2000),
    db: Session = Depends(get_db),
):
    rows = list_factor_series(
        db,
        symbol=symbol,
        period=period,
        factor_set=FACTOR_SET,
        factor_version=FACTOR_VERSION,
        limit=limit,
    )
    result = []
    for row in rows:
        values = row["values"]
        result.append(
            {
                "symbol": row["symbol"],
                "period": row["period"],
                "trade_date": row["trade_date"],
                "factor_version": row["factor_version"],
                "ma5": values.get("ma5"),
                "ma10": values.get("ma10"),
                "ma20": values.get("ma20"),
                "ma60": values.get("ma60"),
                "rsi6": values.get("rsi6"),
                "rsi12": values.get("rsi12"),
                "macd": values.get("macd"),
                "macd_signal": values.get("macd_signal"),
                "macd_hist": values.get("macd_hist"),
                "return_1d": values.get("return_1d"),
                "return_5d": values.get("return_5d"),
                "return_20d": values.get("return_20d"),
                "return_60d": values.get("return_60d"),
                "return_120d": values.get("return_120d"),
                "volatility_20d": values.get("volatility_20d"),
                "volatility_60d": values.get("volatility_60d"),
                "ma20_slope": values.get("ma20_slope"),
                "ma60_slope": values.get("ma60_slope"),
                "high_60d_dist": values.get("high_60d_dist"),
                "high_120d_dist": values.get("high_120d_dist"),
                "amount_ma20": values.get("amount_ma20"),
                "amount_ratio_20d": values.get("amount_ratio_20d"),
                "max_drawdown_60d": values.get("max_drawdown_60d"),
                "score_trend": values.get("score_trend"),
                "score_momentum": values.get("score_momentum"),
                "score_risk": values.get("score_risk"),
                "total_score": values.get("total_score"),
                "created_at": None,
                "updated_at": None,
            }
        )
    return result


@router.get("/stocks/{symbol}/factors")
def get_stock_factors(
    symbol: str,
    limit: int = Query(default=120, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    return get_stock_bar_factors(symbol=symbol, period="1d", limit=limit, db=db)


@router.get("/scores/rank", response_model=list[ScoreRankRead])
def scores_rank(
    period: str = Query(default="1d", pattern="^(1d|1w|1m)$"),
    trade_date: date | None = None,
    limit: int = Query(default=50, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    return list_score_rank(db, period=period, trade_date=trade_date, score_version=SCORE_VERSION, limit=limit)


@router.get("/strategies/signals", response_model=list[StrategySignalRead])
def strategy_signals(
    strategy: str = "top_score",
    trade_date: date | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    return list_signals(db, strategy=strategy, trade_date=trade_date, limit=limit)


@router.get("/backtests/{run_id}", response_model=BacktestRunRead)
def backtest_detail(run_id: int, db: Session = Depends(get_db)):
    run = get_backtest(db, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="backtest not found")
    return run


@router.post("/jobs", response_model=JobRead)
def post_job(payload: JobCreate, db: Session = Depends(get_db)):
    try:
        return create_job(db, payload.type, payload.payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/jobs", response_model=list[JobRead])
def jobs(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)):
    return list_jobs(db, limit)


@router.get("/scheduler/configs", response_model=list[SchedulerConfigRead])
def list_scheduler_configs(db: Session = Depends(get_db)):
    return db.scalars(select(SchedulerConfig).order_by(SchedulerConfig.id)).all()


@router.get("/scheduler/task-types")
def list_scheduler_task_types():
    return {"task_types": sorted(SUPPORTED_TASK_TYPES.keys())}


@router.post("/scheduler/configs", response_model=SchedulerConfigRead)
def create_scheduler_config(payload: SchedulerConfigCreate, db: Session = Depends(get_db)):
    try:
        payload.validate_task_type()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    existing = db.scalar(select(SchedulerConfig).where(SchedulerConfig.name == payload.name))
    if existing is not None:
        raise HTTPException(status_code=400, detail=f"config name already exists: {payload.name}")
    config = SchedulerConfig(
        name=payload.name,
        task_type=payload.task_type,
        cron=payload.cron,
        enabled=payload.enabled,
        payload_json=json.dumps(payload.payload_json, ensure_ascii=False),
        description=payload.description,
    )
    db.add(config)
    db.commit()
    db.refresh(config)
    reload_scheduler_jobs(get_scheduler())
    return config


@router.put("/scheduler/configs/{config_id}", response_model=SchedulerConfigRead)
def update_scheduler_config(
    config_id: int,
    payload: SchedulerConfigUpdate,
    db: Session = Depends(get_db),
):
    config = db.get(SchedulerConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="config not found")
    updates = payload.model_dump(exclude_unset=True)
    if "payload_json" in updates and updates["payload_json"] is not None:
        updates["payload_json"] = json.dumps(updates["payload_json"], ensure_ascii=False)
    for key, value in updates.items():
        if value is not None:
            setattr(config, key, value)
    config.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(config)
    reload_scheduler_jobs(get_scheduler())
    return config


@router.post("/scheduler/configs/{config_id}/run")
def run_scheduler_config_now(config_id: int, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    config = db.get(SchedulerConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="config not found")

    def run() -> None:
        from app.jobs.scheduler import _run_task

        _run_task(config_id, config.task_type, config.payload_json, force=True)

    background_tasks.add_task(run)
    return {"status": "queued", "task_type": config.task_type}


@router.delete("/scheduler/configs/{config_id}")
def delete_scheduler_config(config_id: int, db: Session = Depends(get_db)):
    config = db.get(SchedulerConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="config not found")
    db.delete(config)
    db.commit()
    reload_scheduler_jobs(get_scheduler())
    return {"deleted": True, "id": config_id}


@router.post("/video/jobs", response_model=JobRead)
def create_video_job(payload: dict, db: Session = Depends(get_db)):
    try:
        return create_job(db, "render_video", payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/video/jobs", response_model=list[dict])
def list_video_jobs(db: Session = Depends(get_db)):
    jobs = db.scalars(
        select(Job)
        .where(Job.type == "render_video", Job.status == "succeeded")
        .order_by(desc(Job.id))
        .limit(100)
    ).all()
    items = []
    for job in jobs:
        video_path = VIDEO_ROOT / f"job-{job.id}" / "output.mp4"
        if not video_path.is_file():
            continue
        payload = json.loads(job.payload_json)
        if payload.get("kind") == "text":
            continue
        symbol = str(payload.get("symbol") or "")
        buy_date = str(payload.get("buy_date") or "")
        asset = get_asset(db, symbol) if symbol else None
        stock_name = asset.name if asset and asset.name else symbol
        safe_name = "".join("_" if ch in "\\/:*?\"<>|" else ch for ch in stock_name)
        filename = f"{safe_name}_{symbol}_{buy_date}.mp4" if buy_date else f"{safe_name}_{symbol}.mp4"
        items.append({
            "id": job.id,
            "symbol": symbol,
            "buy_date": buy_date,
            "stock_name": stock_name,
            "filename": filename,
            "size": video_path.stat().st_size,
            "created_at": job.created_at.replace(tzinfo=timezone.utc).isoformat() if job.created_at else None,
            "finished_at": job.finished_at.replace(tzinfo=timezone.utc).isoformat() if job.finished_at else None,
        })
    return items


@router.delete("/video/jobs/{job_id}")
def delete_video_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None or job.type != "render_video":
        raise HTTPException(status_code=404, detail="video job not found")
    job_dir = VIDEO_ROOT / f"job-{job_id}"
    if job_dir.exists():
        shutil.rmtree(job_dir, ignore_errors=True)
    job.status = "deleted"
    job.updated_at = datetime.utcnow()
    db.commit()
    return {"ok": True, "id": job_id}


@router.get("/video/tasks")
def list_video_tasks(limit: int = Query(default=60, ge=1, le=200), db: Session = Depends(get_db)):
    """视频任务列表（含排队/失败）：kind 和摘要由 payload 解析。"""
    rows = db.scalars(
        select(Job).where(Job.type == "render_video").order_by(Job.id.desc()).limit(limit)
    ).all()
    items = []
    for job in rows:
        try:
            payload = json.loads(job.payload_json or "{}")
        except (TypeError, ValueError):
            payload = {}
        kind = str(payload.get("kind") or "stock")
        if kind == "text":
            continue
        if kind == "ranking":
            summary = f'{payload.get("title") or "榜单"} · {len(payload.get("items") or [])} 只'
        elif kind == "inst":
            summary = (
                f'{payload.get("as_of") or ""} · 买 {len(payload.get("buy") or [])} / 卖 {len(payload.get("sell") or [])}'
            )
        else:
            summary = f'{payload.get("symbol") or ""} {payload.get("buy_date") or ""}'.strip()
        items.append(
            {
                "id": job.id,
                "kind": kind,
                "summary": summary,
                "status": job.status,
                "progress_done": job.progress_done,
                "progress_total": job.progress_total,
                "error_message": job.error_message,
                "updated_at": job.updated_at.isoformat() if job.updated_at else None,
                "downloadable": job.status == "succeeded",
            }
        )
    return items


KIND_LABELS = {"ranking": "榜单", "inst": "机构", "stock": "个股", "sectorfund": "板块资金"}


def _safe_name(value: str) -> str:
    cleaned = "".join("_" if ch in '\\/:*?"<>|' else ch for ch in value).strip()
    return cleaned or "视频"


def _video_meta(job: Job, db: Session) -> dict:
    """把任务 payload 整理成「标签 + 日期 + 文件名」，给视频库用。"""
    try:
        payload = json.loads(job.payload_json or "{}")
    except (TypeError, ValueError):
        payload = {}

    kind = str(payload.get("kind") or "stock")
    created = job.created_at or job.updated_at
    created_date = created.date().isoformat() if created else ""

    if kind == "ranking":
        tag = str(payload.get("title") or "榜单")
        video_date = str(payload.get("as_of") or created_date)
    elif kind == "inst":
        tag = "机构动向"
        video_date = str(payload.get("as_of") or created_date)
    elif kind == "sectorfund":
        session = "午盘" if str(payload.get("session") or "pm") == "am" else "收盘"
        theme = "浅色" if str(payload.get("theme") or "dark") == "light" else "深色"
        tag = f"板块资金-{session}{theme}"
        video_date = str(payload.get("trade_date") or created_date)
    else:
        symbol = str(payload.get("symbol") or "")
        asset = get_asset(db, symbol) if symbol else None
        tag = asset.name if asset and asset.name else (symbol or "个股")
        video_date = str(payload.get("buy_date") or created_date)

    label = KIND_LABELS.get(kind, "视频")
    safe_tag = _safe_name(tag)
    # 「机构-机构动向」这种重复前缀就去掉
    prefix = "" if safe_tag.startswith(label) else f"{label}-"
    filename = f"{prefix}{safe_tag}_{video_date or created_date}.mp4"
    video_path = VIDEO_ROOT / f"job-{job.id}" / "output.mp4"
    return {
        "id": job.id,
        "kind": kind,
        "kind_label": label,
        "tag": tag,
        "date": video_date or created_date,
        "filename": filename,
        "size": video_path.stat().st_size if video_path.is_file() else 0,
        "duration": int(payload.get("video_seconds") or 0),
        "created_at": created.isoformat() if created else None,
        "downloadable": job.status == "succeeded" and video_path.is_file(),
    }


@router.get("/video/library")
def list_video_library(
    kind: str | None = None,
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Job).where(Job.type == "render_video", Job.status == "succeeded").order_by(Job.id.desc()).limit(limit)
    ).all()
    items = [_video_meta(job, db) for job in rows]
    items = [item for item in items if item["downloadable"] and item["kind"] != "text"]
    if kind:
        items = [item for item in items if item["kind"] == kind]

    # 同名视频（同一天出过多次）加序号，列表里不重复
    seen: dict[str, int] = {}
    for item in items:
        name = item["filename"]
        if name in seen:
            seen[name] += 1
            item["filename"] = name.replace(".mp4", f"_{seen[name]}.mp4")
        else:
            seen[name] = 1
    return {"total": len(items), "items": items}


@router.get("/video/library/{job_id}/download")
def download_library_video(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None or job.type != "render_video":
        raise HTTPException(status_code=404, detail="video job not found")
    video_path = VIDEO_ROOT / f"job-{job_id}" / "output.mp4"
    if not video_path.is_file():
        raise HTTPException(status_code=404, detail="video file not found")
    meta = _video_meta(job, db)
    return FileResponse(video_path, media_type="video/mp4", filename=meta["filename"])


@router.get("/video/library.zip")
def download_library_zip(ids: str = Query(default=""), db: Session = Depends(get_db)):
    wanted = [int(part) for part in ids.split(",") if part.strip().isdigit()]
    if not wanted:
        raise HTTPException(status_code=400, detail="ids is required")
    if len(wanted) > 50:
        raise HTTPException(status_code=400, detail="一次最多打包 50 个")

    buffer = io.BytesIO()
    used: set[str] = set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for job_id in wanted:
            job = db.get(Job, job_id)
            if job is None or job.type != "render_video":
                continue
            try:
                payload = json.loads(job.payload_json or "{}")
            except (TypeError, ValueError):
                payload = {}
            if payload.get("kind") == "text":
                continue
            video_path = VIDEO_ROOT / f"job-{job_id}" / "output.mp4"
            if not video_path.is_file():
                continue
            meta = _video_meta(job, db)
            name = meta["filename"]
            if name in used:
                name = name.replace(".mp4", f"_{job_id}.mp4")
            used.add(name)
            archive.write(video_path, arcname=name)
    buffer.seek(0)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    headers = {"Content-Disposition": f'attachment; filename="videos_{stamp}.zip"'}
    return StreamingResponse(buffer, media_type="application/zip", headers=headers)


@router.get("/video/jobs/{job_id}/download")
def download_video_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None or job.type != "render_video":
        raise HTTPException(status_code=404, detail="video job not found")
    if job.status != "succeeded":
        raise HTTPException(status_code=409, detail=f"video job status is {job.status}")
    video_path = VIDEO_ROOT / f"job-{job_id}" / "output.mp4"
    if not video_path.is_file():
        raise HTTPException(status_code=404, detail="video file not found")
    payload = json.loads(job.payload_json)
    symbol = str(payload.get("symbol") or f"job-{job_id}")
    buy_date = str(payload.get("buy_date") or "")
    asset = get_asset(db, symbol)
    stock_name = asset.name if asset and asset.name else symbol
    safe_name = "".join("_" if ch in "\\/:*?\"<>|" else ch for ch in stock_name)
    filename = f"{safe_name}_{symbol}_{buy_date}.mp4" if buy_date else f"{safe_name}_{symbol}.mp4"
    return FileResponse(video_path, media_type="video/mp4", filename=filename)


@router.websocket("/ws/sync-logs")
async def ws_sync_logs(websocket: WebSocket):
    await log_broadcaster.connect(websocket)


@router.get("/sync/logs")
def get_sync_logs(limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)):
    logs = db.scalars(select(SyncTaskLog).order_by(desc(SyncTaskLog.start_time)).limit(limit)).all()
    return [_sync_log_to_dict(log) for log in logs]


@router.delete("/sync/logs")
def clear_sync_logs(db: Session = Depends(get_db)):
    result = db.execute(delete(SyncTaskLog).where(SyncTaskLog.status != "running"))
    db.commit()
    return {"deleted_count": result.rowcount or 0}


@router.post("/sync/run")
def run_sync(
    background_tasks: BackgroundTasks,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    running = db.scalars(
        select(SyncTaskLog).where(SyncTaskLog.status == "running").order_by(desc(SyncTaskLog.start_time)).limit(1)
    ).first()
    if running:
        return _sync_log_to_dict(running)
    log = SyncTaskLog(
        task_name="stock_daily_top_amount_with_research",
        source=get_data_source(),
        biz_date=date.today(),
        status="running",
        start_time=datetime.utcnow(),
        progress_total=max(limit + 8, 1),
        progress_done=0,
        progress_message="queued",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    background_tasks.add_task(_run_sync_background, log.id, limit)
    return _sync_log_to_dict(log)


@router.post("/sync/stop")
def stop_sync():
    request_stop()
    return {"ok": True, "stopping": True}


@router.post("/sync/backfill-listing-history")
def run_listing_history_backfill(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    running = db.scalars(
        select(SyncTaskLog).where(SyncTaskLog.status == "running").order_by(desc(SyncTaskLog.start_time)).limit(1)
    ).first()
    if running:
        return _sync_log_to_dict(running)
    log = SyncTaskLog(
        task_name="stock_daily_listing_history",
        source=get_data_source(),
        biz_date=date.today(),
        status="running",
        start_time=datetime.utcnow(),
        progress_total=1,
        progress_done=0,
        progress_message="queued",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    background_tasks.add_task(_run_listing_history_background, log.id)
    return _sync_log_to_dict(log)


@router.post("/factors/rebuild-all")
def rebuild_all_factors(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    running = db.scalars(
        select(SyncTaskLog).where(SyncTaskLog.status == "running").order_by(desc(SyncTaskLog.start_time)).limit(1)
    ).first()
    if running:
        return _sync_log_to_dict(running)
    log = SyncTaskLog(
        task_name="factor_score_rebuild",
        source="local",
        biz_date=date.today(),
        status="running",
        start_time=datetime.utcnow(),
        progress_total=3,
        progress_done=0,
        progress_message="queued",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    background_tasks.add_task(_run_rebuild_background, log.id)
    return _sync_log_to_dict(log)


@router.get("/market/huawei-boards")
def get_huawei_boards():
    try:
        return list_huawei_boards()
    except DataSourceUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/market/huawei-chain")
def get_huawei_chain(board: str = "华为昇腾", refresh: bool = False):
    try:
        return get_huawei_board(board, force=refresh)
    except DataSourceUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/market/qdii-funds")
def get_qdii_funds(refresh: bool = False, refresh_holdings: bool = False):
    return list_qdii_funds(force=refresh, force_holdings=refresh_holdings)


@router.get("/market/qdii-funds/{code}")
def get_qdii_fund(code: str):
    try:
        return get_qdii_detail(code)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="fund not found") from exc


@router.get("/market/us-concepts")
def get_us_concepts(refresh: bool = False):
    try:
        return list_us_concepts(force=refresh)
    except DataSourceUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/market/new-highs")
def get_new_highs(
    days: int = Query(default=20, ge=0, le=250),
    basis: str = Query(default="close", pattern="^(close|high)$"),
    limit: int = Query(default=50, ge=1, le=200),
    min_amount: float = Query(default=0.0, ge=0),
    sort: str = Query(default="amount", pattern="^(amount|pct|break)$"),
    db: Session = Depends(get_db),
):
    return list_new_highs(db, days=days, basis=basis, limit=limit, min_amount=min_amount, sort=sort)


@router.post("/video/jobs/batch")
def create_video_jobs_batch(payload: dict, db: Session = Depends(get_db)):
    symbols = payload.get("symbols") or []
    if not isinstance(symbols, list) or not symbols:
        raise HTTPException(status_code=400, detail="symbols is required")
    if len(symbols) > 20:
        raise HTTPException(status_code=400, detail="一次最多生成 20 个视频")

    lookback = int(payload.get("lookback_trading_days") or 60)
    keep = {
        "video_seconds",
        "quality",
        "theme",
        "initial_capital",
        "price_mode",
        "intro_pct",
        "line_pct",
        "stats_pct",
        "end_pct",
        "content_offset",
        "badge",
        "music",
    }
    base = {key: value for key, value in payload.items() if key in keep}
    created: list[dict] = []
    for symbol in symbols:
        symbol = str(symbol).strip().upper()
        if not symbol:
            continue
        buy_date = payload.get("buy_date") or resolve_buy_date(db, symbol, lookback)
        if buy_date is None:
            continue
        job = create_job(db, "render_video", {**base, "symbol": symbol, "buy_date": str(buy_date)})
        created.append({"id": job.id, "symbol": symbol, "buy_date": str(buy_date)})
    context={"count": len(created), "jobs": created}
    return context


@router.post("/market/resolve-symbols")
def resolve_symbols(payload: dict, db: Session = Depends(get_db)):
    symbols = payload.get("symbols") or []
    if not isinstance(symbols, list) or not symbols:
        raise HTTPException(status_code=400, detail="symbols is required")
    items, unmatched = resolve_rank_items(db, symbols[:20])
    return {"items": items, "unmatched": unmatched}


@router.get("/market/institution-flows")
def get_institution_flows(
    days: int = Query(default=10, ge=1, le=30),
    top: int = Query(default=5, ge=1, le=20),
    refresh: bool = False,
):
    return list_institution_flows(days=days, top=top, refresh=refresh)


@router.post("/video/inst-job")
def create_inst_video_job(payload: dict, db: Session = Depends(get_db)):
    days = int(payload.get("days") or 10)
    top = int(payload.get("top") or 5)

    # 手动输入优先：net 传的是「亿」，这里统一换成元
    def normalize(raw) -> list[dict]:
        items: list[dict] = []
        for item in raw or []:
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            try:
                net = float(item.get("net") or 0) * 1e8
            except (TypeError, ValueError):
                net = 0.0
            try:
                pct = float(item.get("pct") or 0)
            except (TypeError, ValueError):
                pct = 0.0
            items.append(
                {
                    "symbol": str(item.get("symbol") or ""),
                    "name": name,
                    "net": net,
                    "pct": pct,
                }
            )
        return items

    manual_buy = normalize(payload.get("buy_items"))
    manual_sell = normalize(payload.get("sell_items"))

    # 手工输入常常只写名字，先补代码，再补概念标签
    from app.services.concept_tag_service import resolve_symbol_by_name
    from app.services.new_high_service import _symbol_from_token

    for item in [*manual_buy, *manual_sell]:
        if not item["symbol"]:
            item["symbol"] = _symbol_from_token(db, item["name"]) or resolve_symbol_by_name(item["name"]) or ""
    if manual_buy or manual_sell:
        buy_items = manual_buy[:20]
        sell_items = manual_sell[:20]
        as_of = str(payload.get("as_of") or date.today().isoformat())
    else:
        data = list_institution_flows(days=days, top=top, refresh=False)
        if not data["buy"] and not data["sell"]:
            raise HTTPException(status_code=400, detail="最近没有龙虎榜机构数据，换个区间试试")
        buy_items = data["buy"]
        sell_items = data["sell"]
        as_of = data["as_of"]

    symbols = [item["symbol"] for item in [*buy_items, *sell_items] if item.get("symbol")]
    tag_map = tags_for(symbols, limit=1) if symbols else {}
    for item in [*buy_items, *sell_items]:
        tags = tag_map.get(item.get("symbol") or "") or []
        item["concept"] = tags[0] if tags else ""

    job = create_job(
        db,
        "render_video",
        {
            "kind": "inst",
            "as_of": as_of,
            "buy": buy_items,
            "sell": sell_items,
            "video_seconds": int(payload.get("video_seconds") or 10),
            "quality": str(payload.get("quality") or "1080"),
            "style": str(payload.get("style") or "light"),
            "music": str(payload.get("music") or ""),
        },
    )
    return {"job_id": job.id, "as_of": as_of, "buy": len(buy_items), "sell": len(sell_items)}


@router.post("/video/lesson-job")
def create_lesson_video_job(payload: dict, db: Session = Depends(get_db)):
    title = str(payload.get("title") or "指标教学").strip()[:30]
    subtitle = str(payload.get("subtitle") or "").strip()[:40]
    raw_scenes = payload.get("scenes") or []
    if not isinstance(raw_scenes, list) or not raw_scenes:
        raise HTTPException(status_code=400, detail="至少写一段讲解")

    scenes: list[dict] = []
    for scene in raw_scenes[:24]:
        if not isinstance(scene, dict):
            continue
        scene_title = str(scene.get("title") or "").strip()[:30]
        scene_text = str(scene.get("text") or "").strip()[:300]
        scene_type = str(scene.get("type") or "").strip()[:20]
        scene_data = scene.get("data")
        if isinstance(scene_data, str):
            try:
                scene_data = json.loads(scene_data)
            except Exception:
                scene_data = {}
        if not isinstance(scene_data, dict):
            scene_data = {}
        if len(json.dumps(scene_data, ensure_ascii=False)) > 4000:
            raise HTTPException(status_code=400, detail="场景参数过大（data 限 4000 字符）")
        if not scene_title and not scene_text and not scene_data:
            continue
        scenes.append(
            {
                "title": scene_title,
                "text": scene_text,
                "points": str(scene.get("points") or "").strip()[:60],
                "tone": str(scene.get("tone") or ""),
                "mark": str(scene.get("mark") or ""),
                "indicator": str(scene.get("indicator") or "macd"),
                "image": str(scene.get("image") or ""),
                "imageEffect": str(scene.get("imageEffect") or "zoom"),
                "chart": str(scene.get("chart") or ""),
                "type": scene_type,
                "data": scene_data,
            }
        )
    if not scenes:
        raise HTTPException(status_code=400, detail="讲解内容都是空的")

    style = str(payload.get("style") or "dark")
    if style not in {"dark", "light", "cartoon"}:
        raise HTTPException(status_code=400, detail=f"unsupported lesson style: {style}")

    seconds = payload.get("video_seconds")
    if not seconds:
        # 封面 + 目录 + 每段 11 秒 + 总结
        seconds = max(15, min(220, 14 + len(scenes) * 13))
    seconds = max(10, min(180, int(seconds)))

    job = create_job(
        db,
        "render_video",
        {
            "kind": "lesson",
            "title": title,
            "subtitle": subtitle,
            "scenes": scenes,
            "video_seconds": seconds,
            "quality": str(payload.get("quality") or "1080"),
            "music": str(payload.get("music") or ""),
            "style": style,
        },
    )
    return {"job_id": job.id, "scenes": len(scenes), "video_seconds": seconds}


@router.get("/video/lesson-script/{job_id}")
def get_lesson_script(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None or job.type != "render_video":
        raise HTTPException(status_code=404, detail="lesson job not found")
    payload = json.loads(job.payload_json or "{}")
    if payload.get("kind") != "lesson":
        raise HTTPException(status_code=404, detail="not a lesson job")
    return {
        "title": payload.get("title") or "指标教学",
        "subtitle": payload.get("subtitle") or "",
        "scenes": payload.get("scenes") or [],
        "video_seconds": int(payload.get("video_seconds") or 30),
        "style": payload.get("style") or "dark",
    }


BACKTEST_ROOT = Path(__file__).resolve().parents[3] / "data" / "backtest"


@router.post("/backtest/run")
def run_backtest(payload: dict, db: Session = Depends(get_db)):
    """按指定股票跑一次 MACD 金叉回测，结果落成一个快照。"""
    raw = payload.get("symbols")
    if isinstance(raw, str):
        tokens = [part for part in re.split(r"[,，;；\s]+", raw) if part.strip()]
    elif isinstance(raw, list):
        tokens = [str(part).strip() for part in raw if str(part).strip()]
    else:
        tokens = []
    if not tokens:
        raise HTTPException(status_code=400, detail="至少输入一个股票代码或名称")
    if len(tokens) > 30:
        raise HTTPException(status_code=400, detail="一次最多 30 只票")

    from app.services.concept_tag_service import resolve_symbol_by_name
    from app.services.new_high_service import _symbol_from_token

    resolved: list[str] = []
    unmatched: list[str] = []
    for token in tokens:
        # 本地名称表对不上时（比如带 XD 前缀）再问一次腾讯 smartbox
        symbol = _symbol_from_token(db, token) or resolve_symbol_by_name(token)
        if symbol is None:
            unmatched.append(token)
        elif symbol not in resolved:
            resolved.append(symbol)
    if not resolved:
        raise HTTPException(status_code=400, detail=f"没识别出这些代码：{'、'.join(unmatched)}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"run_{stamp}"
    script = BACKTEST_ROOT.parents[1] / "scripts" / "backtest_macd_cross.py"
    try:
        result = subprocess.run(
            [sys.executable, str(script), "--symbols", ",".join(resolved), "--out", name],
            capture_output=True,
            text=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail="回测超时，减少股票数量再试") from exc
    if result.returncode != 0:
        raise HTTPException(status_code=500, detail=f"回测脚本失败：{result.stderr[-300:]}")

    path = BACKTEST_ROOT / f"{name}.json"
    if not path.is_file():
        raise HTTPException(status_code=500, detail="回测没有产出结果")
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    if not snapshot.get("symbols"):
        raise HTTPException(status_code=400, detail=f"这些票日线不足 300 根，无法回测：{'、'.join(resolved)}")
    return {"name": name, "snapshot": snapshot, "resolved": resolved, "unmatched": unmatched}


@router.get("/backtest/snapshots/{name}")
def get_backtest_snapshot(name: str):
    """回测快照（scripts/backtest_*.py 生成）。"""
    if not re.fullmatch(r"[a-z0-9_]{1,48}", name):
        raise HTTPException(status_code=400, detail="bad snapshot name")
    path = BACKTEST_ROOT / f"{name}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="snapshot not found")
    return json.loads(path.read_text(encoding="utf-8"))


IMAGE_ROOT = Path(__file__).resolve().parents[3] / "data" / "images"
IMAGE_SUFFIX = {"png": "png", "jpeg": "jpg", "jpg": "jpg", "webp": "webp"}


@router.post("/video/upload-image")
def upload_lesson_image(payload: dict):
    """教学视频配图：前端把文件读成 dataURL 传上来，存到 data/images。"""
    data_url = str(payload.get("data_url") or "")
    match = re.match(r"^data:image/(png|jpeg|jpg|webp);base64,(.+)$", data_url, re.S)
    if not match:
        raise HTTPException(status_code=400, detail="only png/jpeg/webp dataURL is supported")
    try:
        raw = base64.b64decode(match.group(2))
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail="invalid base64 payload") from exc
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片不要超过 8MB")

    IMAGE_ROOT.mkdir(parents=True, exist_ok=True)
    suffix = IMAGE_SUFFIX.get(match.group(1), "png")
    name = f"{uuid4().hex}.{suffix}"
    (IMAGE_ROOT / name).write_bytes(raw)
    return {"path": f"/api/video/images/{name}", "name": name, "size": len(raw)}


@router.get("/video/images/{name}")
def get_lesson_image(name: str):
    if not re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|webp)", name):
        raise HTTPException(status_code=400, detail="bad image name")
    path = IMAGE_ROOT / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="image not found")
    return FileResponse(path)


@router.get("/video/music")
def get_video_music():
    return {"tracks": list_music()}


@router.post("/video/rank-job")
def create_rank_video_job(payload: dict, db: Session = Depends(get_db)):
    days = int(payload.get("days") or 20)
    basis = str(payload.get("basis") or "close")
    limit = max(3, min(20, int(payload.get("limit") or 10)))
    sort = str(payload.get("sort") or "pct")
    manual = payload.get("items")
    if isinstance(manual, list) and manual:
        items, unmatched = resolve_rank_items(db, manual)
        items = items[:20]
        as_of = None
        if not items:
            raise HTTPException(status_code=400, detail="输入的代码都没查到行情")
    else:
        screen = list_new_highs(db, days=days, basis=basis, limit=limit, sort=sort)
        if not screen["hits"]:
            raise HTTPException(status_code=400, detail="当天没有符合条件的新高股")
        as_of = screen["as_of"]
        items = [
            {
                "symbol": hit["symbol"],
                "name": hit.get("name") or hit["symbol"],
                "pct": hit.get("pct_chg") or 0.0,
                "close": hit.get("close"),
                "break_pct": hit.get("break_pct"),
            }
            for hit in screen["hits"][:limit]
        ]
    if days <= 0:
        default_title = "历史新高"
    elif days <= 22:
        default_title = "创月新高"
    else:
        default_title = f"创{days}日新高"
    title = str(payload.get("title") or default_title)
    job = create_job(
        db,
        "render_video",
        {
            "kind": "ranking",
            "title": title,
            "as_of": as_of or date.today().isoformat(),
            "items": items,
            "video_seconds": int(payload.get("video_seconds") or 20),
            "reveal": str(payload.get("reveal") or "countdown"),
            "style": str(payload.get("style") or "classic"),
            "quality": str(payload.get("quality") or "1080"),
            "theme": str(payload.get("theme") or "dark"),
            "music": str(payload.get("music") or ""),
        },
    )
    return {"job_id": job.id, "count": len(items), "as_of": as_of}


@router.get("/market/sector-funds/basic")
def get_sector_fund_basic(db: Session = Depends(get_db)):
    from app.services.sector_fund_flow_service import (
        BOARD_TYPE_LABELS,
        available_dates,
        keep_days,
        recent_date_options,
    )

    dates = available_dates(db)
    recent_dates = recent_date_options()
    return {
        "dates": [item.isoformat() for item in recent_dates],
        "available_dates": [item.isoformat() for item in dates],
        "board_types": [
            {"key": key, "label": BOARD_TYPE_LABELS[key]} for key in BOARD_TYPE_LABELS
        ],
        "keep_days": keep_days(),
    }


@router.get("/market/sector-funds/intraday")
def get_sector_fund_intraday(
    trade_date: date | None = None,
    board_type: str | None = None,
    cutoff: str | None = None,
    limit: int = Query(default=10, ge=1, le=30),
    db: Session = Depends(get_db),
):
    from app.services.sector_fund_flow_service import intraday_series

    cutoff_time = _parse_clock(cutoff, "cutoff")
    return intraday_series(db, trade_date, board_type or None, None, cutoff_time, limit)


@router.get("/market/sector-funds/hot")
def get_sector_fund_hot(
    trade_date: date | None = None,
    session: str = "pm",
    limit: int = Query(default=5, ge=1, le=10),
    db: Session = Depends(get_db),
):
    from app.services.sector_fund_flow_service import latest_hot_boards, local_now

    target_date = trade_date or local_now().date()
    return {
        "trade_date": target_date.isoformat(),
        "session": session if session in {"am", "pm"} else "pm",
        "boards": latest_hot_boards(db, target_date, session if session in {"am", "pm"} else "pm", limit),
    }


@router.get("/market/sector-funds/rank")
def get_sector_fund_rank(
    trade_date: date | None = None,
    board_type: str | None = None,
    cutoff: str | None = None,
    limit: int = Query(default=10, ge=1, le=30),
    db: Session = Depends(get_db),
):
    from app.services.sector_fund_flow_service import latest_rank

    return latest_rank(db, trade_date, board_type or None, _parse_clock(cutoff, "cutoff"), limit)


@router.post("/market/sector-funds/collect")
def post_sector_fund_collect(force: bool = True):
    """立即采集分钟资金流；若拿到的是当日数据，同时补一份当前场次的人气榜快照。"""
    from app.services.sector_fund_flow_service import collect_hot_boards, collect_intraday, local_now

    result = collect_intraday(None, force)
    if result.get("status") != "collected":
        return result

    now = local_now()
    # 只允许给“今天”的行情补人气快照，避免把实时榜单写到历史交易日。
    if result.get("trade_date") != now.date().isoformat():
        result.update({"hot_status": "skipped", "hot_count": 0, "hot_reason": "not current trade date"})
        return result

    session = "am" if (now.hour, now.minute) <= (11, 31) else "pm"
    hot = collect_hot_boards(session, now=now)
    result["hot_status"] = hot.get("status", "failed")
    result["hot_count"] = len(hot.get("boards") or []) if hot.get("status") == "collected" else 0
    if hot.get("status") != "collected":
        result["hot_reason"] = hot.get("reason") or "hot board collection failed"
    return result


@router.get("/market/sector-funds/video-data")
def get_sector_fund_video_data(
    trade_date: date | None = None,
    session: str = "pm",
    top: int = Query(default=10, ge=1, le=15),
    board_type: str | None = Query(default=None, pattern="^(industry|concept|area)$"),
    db: Session = Depends(get_db),
):
    from app.services.sector_fund_flow_service import video_payload

    return video_payload(
        db,
        trade_date,
        session if session in {"am", "pm"} else "pm",
        top,
        board_type=board_type,
    )


@router.post("/market/sector-funds/video")
def post_sector_fund_video(
    session: str = "pm",
    theme: str = "light",
    top: int = Query(default=10, ge=1, le=15),
    video_seconds: int | None = None,
    trade_date: date | None = None,
    board_type: str | None = Query(default=None, pattern="^(industry|concept|area)$"),
    db: Session = Depends(get_db),
):
    from app.services.sector_fund_flow_service import local_now
    from app.models.sector_fund import SectorFundMinute

    if session not in {"am", "pm"}:
        raise HTTPException(status_code=400, detail="session must be am or pm")
    if theme not in {"dark", "light"}:
        raise HTTPException(status_code=400, detail="theme must be dark or light")
    target_date = trade_date or local_now().date()
    if db.scalars(
        select(SectorFundMinute.id).where(SectorFundMinute.trade_date == target_date).limit(1)
    ).first() is None:
        raise HTTPException(status_code=404, detail=f"no sector fund data for {target_date}")

    job = create_job(
        db,
        "render_video",
        {
            "kind": "sectorfund",
            "trade_date": target_date.isoformat(),
            "session": session,
            "theme": theme,
            "top": top,
            "video_seconds": max(8, min(90, video_seconds or (10 if session == "am" else 20))),
            "quality": "1080",
            "board_type": board_type,
        },
    )
    return {"job_id": job.id, "status": job.status}


DAILY_CARDS_ROOT = Path(__file__).resolve().parents[3] / "data" / "daily_cards"
DELIVERABLE_SESSIONS = {"am": "午盘", "pm": "收盘"}
CARD_FILE_KINDS = {
    "cover": ("_cover.jpg", "image/jpeg"),
    "card": (".png", "image/png"),
    "txt": (".txt", "text/plain; charset=utf-8"),
}


def _card_path(day: str, session: str, kind: str) -> Path:
    suffix, _ = CARD_FILE_KINDS[kind]
    return DAILY_CARDS_ROOT / f"{day}_{session}{suffix}"


def _latest_sectorfund_job(db: Session, day: str, session: str) -> Job | None:
    """当天该场次的浅色成片（最新一个成功的渲染任务）。"""
    rows = db.scalars(
        select(Job)
        .where(Job.type == "render_video", Job.status == "succeeded")
        .order_by(Job.id.desc())
        .limit(400)
    ).all()
    for job in rows:
        try:
            payload = json.loads(job.payload_json or "{}")
        except (TypeError, ValueError):
            continue
        if payload.get("kind") != "sectorfund":
            continue
        if str(payload.get("trade_date")) != day or str(payload.get("session")) != session:
            continue
        if str(payload.get("theme") or "light") != "light":
            continue
        if (VIDEO_ROOT / f"job-{job.id}" / "output.mp4").is_file():
            return job
    return None


@router.get("/market/sector-funds/deliverables")
def get_sector_fund_deliverables(
    trade_date: date | None = None,
    session: str = "pm",
    top: int = Query(default=5, ge=1, le=15),
    db: Session = Depends(get_db),
):
    """网页端成品包：成片 + 封面 + 文案（与推送内容一致）。"""
    from app.services.sector_fund_flow_service import deliverable_caption, video_payload

    if session not in DELIVERABLE_SESSIONS:
        raise HTTPException(status_code=400, detail="session must be am or pm")
    payload = video_payload(db, trade_date, session, top)
    day = str(payload.get("trade_date") or "")
    if not day:
        raise HTTPException(status_code=404, detail="no sector fund data")

    txt_path = _card_path(day, session, "txt")
    cover_path = _card_path(day, session, "cover")
    card_path = _card_path(day, session, "card")
    caption = (
        txt_path.read_text(encoding="utf-8").strip()
        if txt_path.is_file()
        else deliverable_caption(payload, session, top)
    )

    def asset(path: Path, kind: str) -> dict | None:
        if not path.is_file():
            return None
        return {
            "filename": path.name,
            "size": path.stat().st_size,
            "modified_at": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
            "url": (
                f"/api/market/sector-funds/card-file?trade_date={day}&session={session}&kind={kind}"
            ),
        }

    job = _latest_sectorfund_job(db, day, session)
    video = None
    if job is not None:
        meta = _video_meta(job, db)
        created_local = meta["created_at"]
        if created_local:
            try:
                from app.data_sources.tencent_board_fund_client import SHANGHAI_TZ

                created_local = (
                    datetime.fromisoformat(created_local)
                    .replace(tzinfo=timezone.utc)
                    .astimezone(SHANGHAI_TZ)
                    .isoformat(timespec="seconds")
                )
            except ValueError:
                pass
        video = {
            "job_id": job.id,
            "filename": meta["filename"],
            "size": meta["size"],
            "duration": meta["duration"],
            "created_at": created_local,
            "url": f"/api/video/library/{job.id}/download",
        }
    return {
        "trade_date": day,
        "session": session,
        "label": DELIVERABLE_SESSIONS[session],
        "minute": payload.get("minute") or ("11:30" if session == "am" else "15:00"),
        "caption": caption,
        "caption_source": "file" if txt_path.is_file() else "computed",
        "video": video,
        "cover": asset(cover_path, "cover"),
        "card": asset(card_path, "card"),
        "txt": asset(txt_path, "txt"),
    }


@router.get("/market/sector-funds/deliverable-dates")
def list_sector_fund_deliverable_dates(limit: int = Query(default=30, ge=1, le=120)):
    """有成品文件的日期（午盘 / 收盘）。"""
    if not DAILY_CARDS_ROOT.is_dir():
        return {"dates": []}
    found: dict[str, set[str]] = {}
    for path in DAILY_CARDS_ROOT.iterdir():
        parts = path.stem.split("_")
        if len(parts) < 2:
            continue
        day, session = parts[0], parts[1]
        if session not in DELIVERABLE_SESSIONS:
            continue
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            continue
        if path.suffix not in {".png", ".txt", ".jpg"}:
            continue
        found.setdefault(day, set()).add(session)
    dates = [
        {"trade_date": day, "sessions": sorted(sessions)}
        for day, sessions in sorted(found.items(), reverse=True)
    ]
    return {"dates": dates[:limit]}


@router.get("/market/sector-funds/card-file")
def download_sector_fund_card_file(
    trade_date: str,
    session: str = "pm",
    kind: str = "cover",
):
    """下载封面 / 竖版图文卡 / 文案。"""
    if session not in DELIVERABLE_SESSIONS:
        raise HTTPException(status_code=400, detail="session must be am or pm")
    if kind not in CARD_FILE_KINDS:
        raise HTTPException(status_code=400, detail="kind must be cover | card | txt")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", trade_date):
        raise HTTPException(status_code=400, detail="trade_date must be YYYY-MM-DD")
    path = _card_path(trade_date, session, kind)
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"file not found: {path.name}")
    media_type = CARD_FILE_KINDS[kind][1]
    return FileResponse(path, media_type=media_type, filename=path.name)


def _parse_clock(value: str | None, name: str):
    if not value:
        return None
    from datetime import time as _time

    try:
        hour, minute = value.split(":")[:2]
        return _time(int(hour), int(minute))
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=400, detail=f"invalid {name}: {value}") from exc


@router.get("/market/us-sectors")
def get_us_sectors(db: Session = Depends(get_db)):
    return list_us_sectors(db)


@router.post("/sync/us-sectors")
def sync_us_sectors(background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    running = db.scalars(
        select(SyncTaskLog)
        .where(SyncTaskLog.task_name == "us_sector_sync", SyncTaskLog.status == "running")
        .order_by(desc(SyncTaskLog.start_time))
        .limit(1)
    ).first()
    if running:
        return _sync_log_to_dict(running)
    log = SyncTaskLog(
        task_name="us_sector_sync",
        source=get_data_source(),
        biz_date=date.today(),
        status="running",
        start_time=datetime.utcnow(),
        progress_total=len(US_SECTORS),
        progress_done=0,
        progress_message="queued",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    background_tasks.add_task(_run_us_sector_sync_background, log.id)
    return _sync_log_to_dict(log)


@router.get("/settings/data-source")
def get_runtime_data_source():
    return {"current": get_data_source(), "options": list(SUPPORTED_DATA_SOURCES)}


@router.post("/settings/data-source")
def update_runtime_data_source(source: str = Query(..., pattern="^(akshare|baostock)$")):
    try:
        return {"current": set_data_source(source), "options": list(SUPPORTED_DATA_SOURCES)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/datasources")
def list_datasources():
    """行情源只读状态：优先级、当前生效、熔断与延迟。不提供修改，改顺序用环境变量。"""
    return {
        "groups": [
            {**group, "sources": quote_health.snapshot(group["key"], group["chain"])}
            for group in describe_datasources()
        ]
    }


@router.get("/jobs/{job_id}", response_model=JobRead)
def job_detail(job_id: int, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job


@router.post("/jobs/{job_id}/cancel", response_model=JobRead)
def cancel(job_id: int, db: Session = Depends(get_db)):
    job = cancel_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job


def _run_us_sector_sync_background(log_id: int) -> None:
    db = SessionLocal()
    try:
        service = SyncService(db)
        failures: list[str] = []
        for index, item in enumerate(US_SECTORS, start=1):
            log = db.get(SyncTaskLog, log_id)
            if log is None:
                return
            try:
                service.sync_us_stock(item["symbol"])
            except Exception as exc:
                failures.append(f"{item['symbol']}: {exc}")
                db.rollback()
                log = db.get(SyncTaskLog, log_id)
                if log is None:
                    return
            log.progress_done = index
            log.progress_message = f"{item['name']}({item['symbol']})"
            db.commit()

        log = db.get(SyncTaskLog, log_id)
        if log is None:
            return
        log.total_count = len(US_SECTORS)
        log.success_count = len(US_SECTORS) - len(failures)
        log.fail_count = len(failures)
        log.status = "success" if not failures else ("partial_success" if log.success_count else "failed")
        log.error_message = "; ".join(failures)[:1000] if failures else None
        log.end_time = datetime.utcnow()
        db.commit()
    finally:
        db.close()


def _job_to_sync_log(job: Job) -> dict:
    return {
        "id": job.id,
        "task_name": job.type,
        "source": "local",
        "biz_date": job.created_at.date() if job.created_at else None,
        "status": _legacy_status(job.status),
        "start_time": job.started_at or job.created_at,
        "end_time": job.finished_at,
        "total_count": job.progress_total,
        "success_count": job.progress_done if job.status == "succeeded" else 0,
        "fail_count": 1 if job.status == "failed" else 0,
        "progress_total": job.progress_total,
        "progress_done": job.progress_done,
        "progress_message": job.progress_message,
        "error_message": job.error_message,
    }


def _legacy_status(status: str) -> str:
    if status == "succeeded":
        return "success"
    return status


def _resolve_stock_listing_date(db: Session, symbol: str) -> date | None:
    row = db.execute(
        text("SELECT list_date FROM asset WHERE symbol = :s"),
        {"s": symbol},
    ).first()
    if row and row[0]:
        value = row[0]
        return date.fromisoformat(value) if isinstance(value, str) else value

    service = SyncService(db)
    stock_rows = service.data_client.get_stock_basic()
    stock = next((item for item in stock_rows if item["symbol"] == symbol), None)
    list_date = stock.get("list_date") if stock else None
    if list_date is None:
        return None

    db.execute(
        text("UPDATE asset SET list_date = :d, updated_at = CURRENT_TIMESTAMP WHERE symbol = :s"),
        {"d": list_date, "s": symbol},
    )
    db.commit()
    return list_date


def _sync_log_to_dict(log: SyncTaskLog) -> dict:
    return {
        "id": log.id,
        "task_name": log.task_name,
        "source": log.source,
        "biz_date": log.biz_date,
        "status": log.status,
        "start_time": log.start_time,
        "end_time": log.end_time,
        "total_count": log.total_count,
        "success_count": log.success_count,
        "fail_count": log.fail_count,
        "progress_total": log.progress_total,
        "progress_done": log.progress_done,
        "progress_message": log.progress_message,
        "error_message": log.error_message,
        "created_at": log.created_at,
    }


def _run_sync_background(log_id: int, limit: int) -> None:
    db = SessionLocal()
    try:
        run_sync_task(db, log_id, limit)
    finally:
        db.close()


def _run_listing_history_background(log_id: int) -> None:
    db = SessionLocal()
    try:
        run_listing_history_task(db, log_id)
    finally:
        db.close()


def _run_rebuild_background(log_id: int) -> None:
    db = SessionLocal()
    try:
        run_rebuild_task(db, log_id)
    finally:
        db.close()


# ===== 学习复盘 =====
# 资料正文/摘要/截图元数据在 study_note、study_note_image；截图文件在 data/study。


@router.get("/study/overview")
def study_overview(db: Session = Depends(get_db)):
    from app.services.study_service import get_study_overview

    return get_study_overview(db)


@router.get("/study/notes/{note_id}")
def study_note_detail(note_id: int, db: Session = Depends(get_db)):
    from app.services.study_service import get_study_note

    note = get_study_note(db, note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="学习资料不存在")
    return note


@router.post("/study/sync")
def study_sync(db: Session = Depends(get_db)):
    from app.services.study_service import StudySyncError, sync_study_notes

    try:
        return sync_study_notes(db)
    except StudySyncError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/study/images/{image_id}")
def study_image(image_id: int, db: Session = Depends(get_db)):
    import mimetypes

    from app.models.study import StudyNoteImage
    from app.services.study_service import STUDY_ROOT

    image = db.get(StudyNoteImage, image_id)
    if image is None:
        raise HTTPException(status_code=404, detail="截图不存在")
    root = STUDY_ROOT.resolve()
    path = (root / image.local_path).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="截图文件不存在")
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )


# ===== 每日复盘 =====
# 逻辑讲解原文在 daily_review_item；交割单/持仓/收益原图在 daily_review_image，
# 图片文件在 data/reviews/images，可直接内嵌显示。


@router.get("/reviews/overview")
def daily_reviews_overview(db: Session = Depends(get_db)):
    from app.services.daily_review_service import get_review_overview

    return get_review_overview(db)


@router.get("/reviews/days/{review_date}")
def daily_review_day(review_date: date, db: Session = Depends(get_db)):
    from app.services.daily_review_service import get_review_day

    day = get_review_day(db, review_date)
    if day is None:
        raise HTTPException(status_code=404, detail="这一天的复盘不存在")
    return day


@router.get("/reviews/images/{image_id}")
def daily_review_image(image_id: int, db: Session = Depends(get_db)):
    import mimetypes

    from app.models.daily_review import DailyReviewImage
    from app.services.daily_review_service import REVIEW_IMAGE_ROOT

    image = db.get(DailyReviewImage, image_id)
    if image is None:
        raise HTTPException(status_code=404, detail="复盘图片不存在")
    root = REVIEW_IMAGE_ROOT.resolve()
    path = (root / image.filename).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="复盘图片文件不存在")
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )
