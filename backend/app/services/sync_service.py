from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.data_sources.base import DataSourceClient
from app.data_sources.factory import create_data_source_client
from app.core.constants import DEFAULT_ADJUST
from app.core.runtime_state import SyncCancelledError, clear_stop_request, is_stop_requested
from app.core.ws_logs import publish_sync_log
from app.models.domain import Asset, MarketBar
from app.models.sync_log import SyncTaskLog
from app.services.bar_service import DERIVED_PERIODS, BarService

SUPPORTED_PERIODS = {"1d", "1w", "1m"}
INITIAL_DAILY_START_DATE = date(2020, 1, 1)
MIN_LISTING_HISTORY_START_DATE = date(2010, 1, 1)
REVISION_PROBE_DAYS = 14
REVISION_TOLERANCE = Decimal("0.005")


@dataclass
class DailySyncResult:
    total_rows: int
    changed_symbols: list[str]
    changed_dates: list[date]
    revised_symbols: list[str]


class SyncService:
    def __init__(self, db: Session, client: DataSourceClient | None = None):
        self.db = db
        self.client = client

    @property
    def data_client(self) -> DataSourceClient:
        if self.client is None:
            self.client = create_data_source_client()
        return self.client

    def sync_stock_basic(self) -> SyncTaskLog:
        clear_stop_request()
        client = self.data_client
        log = self._start_log("stock_basic", None)
        try:
            rows = client.get_stock_basic()
            for row in rows:
                self.db.merge(Asset(**row))
            self._finish_log(log, len(rows), len(rows), 0)
        except Exception as exc:
            self._fail_log(log, exc)
            raise
        return log

    def refresh_stock_basic(self) -> int:
        rows = self.data_client.get_stock_basic()
        for row in rows:
            self.db.merge(Asset(**row))
        self.db.flush()
        return len(rows)

    def sync_stock_daily(
        self,
        symbol: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> SyncTaskLog:
        self.data_client
        log = self._start_log("stock_daily_with_indicators", end_date or date.today())
        clear_stop_request()
        try:
            symbols = self._resolve_symbols(symbol)
            sync_result = self._sync_daily_for_symbols(symbols, start_date=start_date, end_date=end_date, progress_log=log)
            total = sync_result.total_rows
            total += self._run_indicator_pipeline(sync_result.changed_symbols, start_date=start_date, end_date=end_date)
            self._finish_log(log, total, total, 0)
        except Exception as exc:
            self._fail_log(log, exc)
            raise
        return log

    def sync_stock_daily_top_amount(
        self,
        limit: int = 100,
        start_date: date | None = None,
        end_date: date | None = None,
        log: SyncTaskLog | None = None,
    ) -> SyncTaskLog:
        log = log or self._start_log("stock_daily_top_amount_with_indicators", end_date or date.today())
        clear_stop_request()
        try:
            client = self.data_client
            self._update_progress(log, total=1, done=0, message="正在获取成交额榜")
            top_stocks = client.get_top_amount_stocks(limit=limit, trade_date=end_date)
            for stock in top_stocks:
                self.db.merge(Asset(**stock))
            self.db.flush()
            symbols = [stock["symbol"] for stock in top_stocks]
            progress_total = len(symbols) + 5
            self._update_progress(log, total=progress_total, done=0, message=f"已选出 {len(symbols)} 只股票")
            sync_result = self._sync_daily_for_symbols(
                symbols,
                start_date=start_date,
                end_date=end_date,
                progress_log=log,
            )
            total = sync_result.total_rows
            total += self._run_indicator_pipeline(
                sync_result.changed_symbols,
                start_date=start_date,
                end_date=end_date,
                progress_log=log,
            )
            self._finish_log(log, total, total, 0)
        except Exception as exc:
            self._fail_log(log, exc)
            raise
        return log

    def sync_listing_history_for_existing_stocks(self, log: SyncTaskLog | None = None) -> SyncTaskLog:
        log = log or self._start_log("stock_daily_listing_history", date.today())
        clear_stop_request()
        try:
            self._update_progress(log, total=1, done=0, message="正在补全股票上市日期")
            existing_symbols = set(self.db.scalars(select(Asset.symbol)).all())
            stock_basic_rows = self.data_client.get_stock_basic()
            for row in stock_basic_rows:
                if row["symbol"] in existing_symbols:
                    self.db.merge(Asset(**row))
            self.db.flush()

            symbols = sorted(existing_symbols)
            self._update_progress(log, total=len(symbols) + 5, done=0, message=f"准备回补 {len(symbols)} 只股票")
            sync_result = self._sync_daily_for_symbols(symbols, progress_log=log)
            total = sync_result.total_rows
            total += self._run_indicator_pipeline(sync_result.changed_symbols, progress_log=log)
            self._finish_log(log, total, total, 0)
        except Exception as exc:
            self._fail_log(log, exc)
            raise
        return log

    def rebuild_factors_and_scores(self, log: SyncTaskLog | None = None) -> SyncTaskLog:
        log = log or self._start_log("factor_score_rebuild", date.today())
        clear_stop_request()
        try:
            from app.services.fast_pipeline_service import run_fast_pipeline

            self._update_progress(log, total=3, done=0, message="正在重算 v1 因子和评分")
            computed = run_fast_pipeline(self.db)
            self._increment_progress(log, "v1 因子和评分完成")
            total = sum(int(value or 0) for value in computed.values())
            self._increment_progress(log, "重算完成")
            self._finish_log(log, total, total, 0)
        except Exception as exc:
            self._fail_log(log, exc)
            raise
        return log

    def sync_factors(self, symbol: str | None = None) -> SyncTaskLog:
        log = self._start_log("factors", date.today())
        clear_stop_request()
        try:
            from app.services.fast_pipeline_service import run_fast_pipeline

            computed = run_fast_pipeline(self.db)
            total = sum(int(value or 0) for value in computed.values())
            self._finish_log(log, total, total, 0)
        except Exception as exc:
            self._fail_log(log, exc)
            raise
        return log

    def sync_bars(
        self,
        period: str = "1d",
        symbol: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> SyncTaskLog:
        self._validate_period(period)
        client = self.data_client
        log = self._start_log(f"stock_bar_{period}", end_date or date.today())
        clear_stop_request()
        try:
            symbols = self._resolve_symbols(symbol)
            if period == "1d":
                sync_result = self._sync_daily_for_symbols(symbols, start_date=start_date, end_date=end_date, progress_log=log)
                symbols = sync_result.changed_symbols
                total = sync_result.total_rows
            else:
                total = BarService(self.db, client.source).aggregate_for_symbols(
                    symbols, period, start_date=start_date, end_date=end_date
                )
                self.db.flush()
            total += self._run_research_pipeline()
            self._finish_log(log, total, total, 0)
        except Exception as exc:
            self._fail_log(log, exc)
            raise
        return log

    def sync_daily_for_video(self, symbol: str, end_date: date | None = None) -> dict:
        try:
            sync_result = self._sync_daily_for_symbols([symbol], end_date=end_date)
            # This endpoint has no progress log whose commits would flush the bars.
            # Commit explicitly so a successful response really persists the new rows.
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return {
            "rows": sync_result.total_rows,
            "changed_symbols": sync_result.changed_symbols,
        }

    def sync_cn_stock(self, symbol: str) -> dict:
        normalized = self._normalize_cn_symbol(symbol)
        sync_result = self._sync_daily_for_symbols([normalized])
        total = sync_result.total_rows
        if sync_result.changed_symbols:
            bar_service = BarService(self.db, self.data_client.source)
            for period in DERIVED_PERIODS:
                total += bar_service.aggregate_for_symbols(sync_result.changed_symbols, period)
            self.db.flush()
            from app.services.fast_pipeline_service import recompute_factors_fast

            total += recompute_factors_fast(self.db, symbols=sync_result.changed_symbols)
        self.db.commit()
        return {
            "symbol": normalized,
            "rows": total,
            "changed": len(sync_result.changed_symbols),
            "revised": len(sync_result.revised_symbols),
        }

    def _normalize_cn_symbol(self, symbol: str) -> str:
        code = symbol.strip().lower().split(".")[0].zfill(6)
        if code.startswith(("6", "9")):
            return f"{code}.SH"
        return f"{code}.SZ"

    def sync_us_stock(self, symbol: str, start_date: date | None = None, end_date: date | None = None) -> dict:
        code = symbol.split(".")[0].strip().upper()
        end_date = end_date or date.today()
        rows = self.data_client.get_us_stock_daily(code, start_date=start_date, end_date=end_date)
        if not rows:
            raise ValueError(f"no US daily data for {code}")

        display_name = self.data_client.get_us_stock_name(code)
        self.db.merge(
            Asset(
                symbol=code,
                name=display_name,
                market="US",
                exchange="US",
                industry=None,
                list_date=rows[0]["trade_date"],
                status="listed",
            )
        )
        for row in rows:
            self.db.merge(self._market_bar(row, "1d"))
        self.db.flush()

        bar_service = BarService(self.db, self.data_client.source)
        for period in DERIVED_PERIODS:
            bar_service.aggregate_for_symbols([code], period)
        self.db.flush()

        from app.services.fast_pipeline_service import recompute_factors_fast

        recompute_factors_fast(self.db, symbols=[code])
        self.db.commit()

        first_date = self.db.scalar(
            select(func.min(MarketBar.trade_date)).where(
                MarketBar.symbol == code,
                MarketBar.period == "1d",
                MarketBar.adjust == DEFAULT_ADJUST,
            )
        )
        if first_date:
            self.db.execute(
                text("UPDATE asset SET list_date = :d, updated_at = CURRENT_TIMESTAMP WHERE symbol = :s"),
                {"d": first_date, "s": code},
            )
            self.db.commit()

        return {
            "symbol": code,
            "name": display_name,
            "rows": len(rows),
            "start_date": rows[0]["trade_date"].isoformat() if rows[0].get("trade_date") else None,
            "end_date": rows[-1]["trade_date"].isoformat() if rows[-1].get("trade_date") else None,
        }

    def sync_listing_history_for_video(self, symbol: str, list_date: date | None) -> dict:
        if isinstance(list_date, str):
            list_date = date.fromisoformat(list_date[:10])
        start_date = list_date or date(1990, 12, 1)
        sync_result = self._sync_daily_for_symbols(
            [symbol],
            start_date=start_date,
            end_date=date.today(),
        )

        first_date = self.db.scalar(
            select(func.min(MarketBar.trade_date)).where(
                MarketBar.symbol == symbol,
                MarketBar.period == "1d",
                MarketBar.adjust == DEFAULT_ADJUST,
            )
        )
        if first_date:
            self.db.execute(
                text("UPDATE asset SET list_date = :d, updated_at = CURRENT_TIMESTAMP WHERE symbol = :s"),
                {"d": first_date, "s": symbol},
            )
            self.db.commit()
            list_date = first_date

        return {
            "rows": sync_result.total_rows,
            "changed_symbols": sync_result.changed_symbols,
            "list_date": list_date,
        }

    def sync_bar_factors(self, period: str = "1d", symbol: str | None = None) -> SyncTaskLog:
        self._validate_period(period)
        log = self._start_log(f"bar_factors_{period}", date.today())
        try:
            total = self._run_research_pipeline()
            self._finish_log(log, total, total, 0)
        except Exception as exc:
            self._fail_log(log, exc)
            raise
        return log

    def _run_indicator_pipeline(
        self,
        symbols: list[str],
        start_date: date | None = None,
        end_date: date | None = None,
        progress_log: SyncTaskLog | None = None,
    ) -> int:
        if not symbols:
            self._update_progress(progress_log, message="没有新增数据，跳过指标计算")
            self._increment_progress(progress_log, "没有新增数据")
            self._increment_progress(progress_log, "没有新增数据")
            self._increment_progress(progress_log, "没有新增数据")
            self._increment_progress(progress_log, "没有新增数据")
            self._increment_progress(progress_log, "没有新增数据")
            return 0

        bar_service = BarService(self.db, self.data_client.source)

        total = 0
        self._update_progress(progress_log, message="正在聚合周线和月线")
        for period in DERIVED_PERIODS:
            total += bar_service.aggregate_for_symbols(symbols, period, start_date=start_date, end_date=end_date)
        self.db.flush()
        self._increment_progress(progress_log, "正在同步到研究表")
        total += self._run_research_pipeline()
        self._increment_progress(progress_log, "v1 因子和评分完成")
        self._increment_progress(progress_log, "同步结果写入完成")
        return total

    def _run_research_pipeline(self) -> int:
        from app.services.fast_pipeline_service import run_fast_pipeline

        computed = run_fast_pipeline(self.db)
        return sum(int(value or 0) for value in computed.values())

    def _sync_daily_for_symbols(
        self,
        symbols: list[str],
        start_date: date | None = None,
        end_date: date | None = None,
        progress_log: SyncTaskLog | None = None,
    ) -> DailySyncResult:
        total = 0
        changed_symbols: list[str] = []
        changed_dates: list[date] = []
        revised_symbols: list[str] = []
        pending: list[tuple[str, date | None, date | None, date | None]] = []
        for index, symbol in enumerate(symbols, start=1):
            if is_stop_requested():
                self._update_progress(progress_log, message=f"停止中，已处理 {index - 1}/{len(symbols)} 只股票")
                raise SyncCancelledError("stopped by user")
            should_skip, effective_start, effective_end = self._resolve_daily_sync_range(
                symbol,
                start_date=start_date,
                end_date=end_date,
            )
            if should_skip:
                self._update_progress(progress_log, message=f"{self._symbol_label(symbol)} 已是最新，跳过 ({index}/{len(symbols)})")
                self._increment_progress(progress_log, f"{self._symbol_label(symbol)} 已是最新")
                continue
            probe_start = (effective_start - timedelta(days=REVISION_PROBE_DAYS)) if effective_start else None
            pending.append((symbol, probe_start, effective_end, effective_start))

        fetched = self._fetch_daily_serial(pending, progress_log)

        for symbol, rows, effective_start in fetched:
            new_rows = [r for r in rows if effective_start is None or r["trade_date"] >= effective_start]
            probe_rows = [r for r in rows if effective_start is not None and r["trade_date"] < effective_start]

            if probe_rows and self._has_revision(symbol, probe_rows):
                revised_symbols.append(symbol)
                full_rows = self.data_client.get_stock_daily(symbol, start_date=self._initial_daily_start_date(symbol))
                total += len(full_rows)
                changed_symbols.append(symbol)
                changed_dates.extend(r["trade_date"] for r in full_rows)
                for row in full_rows:
                    self.db.merge(self._market_bar(row, "1d"))
                continue

            if new_rows:
                changed_symbols.append(symbol)
                changed_dates.extend(r["trade_date"] for r in new_rows)
            total += len(new_rows)
            for row in rows:
                self.db.merge(self._market_bar(row, "1d"))
        changed_dates = sorted(set(changed_dates))
        self.db.flush()
        return DailySyncResult(
            total_rows=total,
            changed_symbols=changed_symbols,
            changed_dates=changed_dates,
            revised_symbols=revised_symbols,
        )

    def _has_revision(self, symbol: str, probe_rows: list[dict]) -> bool:
        stored = dict(
            self.db.execute(
                select(MarketBar.trade_date, MarketBar.close).where(
                    MarketBar.symbol == symbol,
                    MarketBar.period == "1d",
                    MarketBar.adjust == DEFAULT_ADJUST,
                    MarketBar.trade_date.in_([r["trade_date"] for r in probe_rows]),
                )
            ).all()
        )
        for row in probe_rows:
            old_close = stored.get(row["trade_date"])
            if old_close is None:
                continue
            new_close = row["close"]
            threshold = max(Decimal("0.01"), abs(old_close) * REVISION_TOLERANCE)
            if abs(new_close - old_close) > threshold:
                return True
        return False

    def _fetch_daily_serial(
        self,
        pending: list[tuple[str, date | None, date | None, date | None]],
        progress_log: SyncTaskLog | None,
    ) -> list[tuple[str, list[dict], date | None]]:
        fetched: list[tuple[str, list[dict], date | None]] = []
        for index, (symbol, start, end, effective_start) in enumerate(pending, start=1):
            if is_stop_requested():
                self._update_progress(progress_log, message=f"停止中，已获取 {index - 1}/{len(pending)} 只股票")
                raise SyncCancelledError("stopped by user")
            self._update_progress(
                progress_log,
                message=f"正在同步 {self._symbol_label(symbol)} ({index}/{len(pending)})",
            )
            try:
                rows = self.data_client.get_stock_daily(symbol, start_date=start, end_date=end)
            except Exception as exc:
                fetched.append((symbol, [], effective_start))
                self._update_progress(progress_log, message=f"{self._symbol_label(symbol)} 拉取失败,已跳过: {exc}")
                self._increment_progress(progress_log, f"{self._symbol_label(symbol)} 拉取失败")
                continue
            fetched.append((symbol, rows, effective_start))
            self._increment_progress(progress_log, f"{self._symbol_label(symbol)} 日线同步完成")
        return fetched

    def _resolve_daily_sync_range(
        self,
        symbol: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> tuple[bool, date | None, date | None]:
        if start_date is not None:
            return False, start_date, end_date

        earliest_date, latest_date = self.db.execute(
            select(func.min(MarketBar.trade_date), func.max(MarketBar.trade_date)).where(
                MarketBar.symbol == symbol,
                MarketBar.period == "1d",
                MarketBar.adjust == DEFAULT_ADJUST,
            )
        ).one()
        listing_start = self._initial_daily_start_date(symbol)
        if latest_date is None:
            return False, listing_start, end_date

        if end_date is None:
            if listing_start and earliest_date and listing_start < earliest_date:
                return False, listing_start, earliest_date - timedelta(days=1)
            target_end = date.today()
            if latest_date >= target_end:
                return True, None, None
            return False, latest_date + timedelta(days=1), target_end

        target_end = end_date
        if latest_date >= target_end:
            return True, None, None
        return False, latest_date + timedelta(days=1), target_end

    def _initial_daily_start_date(self, symbol: str) -> date:
        list_date = self.db.scalar(select(Asset.list_date).where(Asset.symbol == symbol))
        if list_date is None:
            return INITIAL_DAILY_START_DATE
        return max(list_date, MIN_LISTING_HISTORY_START_DATE)

    def _market_bar(self, row: dict, period: str) -> MarketBar:
        return MarketBar(
            symbol=row["symbol"],
            period=period,
            trade_date=row["trade_date"],
            adjust=row.get("adjust", DEFAULT_ADJUST),
            open=row["open"],
            high=row["high"],
            low=row["low"],
            close=row["close"],
            pre_close=row.get("pre_close"),
            change_amount=row.get("change_amount"),
            pct_chg=row.get("pct_chg"),
            volume=row["volume"],
            amount=row["amount"],
            source=self.data_client.source,
            data_status=row.get("data_status", "normal"),
        )

    def _symbol_label(self, symbol: str) -> str:
        name = self.db.scalar(select(Asset.name).where(Asset.symbol == symbol))
        if name:
            return f"{symbol} {name}"
        return symbol

    def _resolve_symbols(self, symbol: str | None = None) -> list[str]:
        if symbol:
            return [symbol]
        symbols = list(self.db.scalars(select(Asset.symbol)).all())
        if symbols:
            return symbols
        return [row["symbol"] for row in self.data_client.get_stock_basic()]

    def _validate_period(self, period: str) -> None:
        if period not in SUPPORTED_PERIODS:
            raise ValueError(f"unsupported period: {period}")

    def _start_log(self, task_name: str, biz_date: date | None) -> SyncTaskLog:
        log = SyncTaskLog(
            task_name=task_name,
            source=self.data_client.source if self.client else "local",
            biz_date=biz_date,
            status="running",
            start_time=datetime.utcnow(),
        )
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)
        return log

    def _finish_log(self, log: SyncTaskLog, total: int, success: int, fail: int) -> None:
        log.status = "success" if fail == 0 else "partial_success"
        log.end_time = datetime.utcnow()
        log.total_count = total
        log.success_count = success
        log.fail_count = fail
        if not log.progress_total:
            log.progress_total = 1
        log.progress_done = log.progress_total
        log.progress_message = "同步完成"
        self.db.commit()
        self.db.refresh(log)
        publish_sync_log(log)

    def _fail_log(self, log: SyncTaskLog, exc: Exception) -> None:
        log.status = "failed"
        log.end_time = datetime.utcnow()
        log.progress_message = "同步失败"
        log.error_message = str(exc)
        self.db.commit()
        publish_sync_log(log)

    def _update_progress(
        self,
        log: SyncTaskLog | None,
        total: int | None = None,
        done: int | None = None,
        message: str | None = None,
    ) -> None:
        if log is None:
            return
        if total is not None:
            log.progress_total = max(total, 0)
        if done is not None:
            log.progress_done = max(done, 0)
        if message is not None:
            log.progress_message = message
        self.db.commit()
        self.db.refresh(log)
        publish_sync_log(log)

    def _increment_progress(self, log: SyncTaskLog | None, message: str | None = None) -> None:
        if log is None:
            return
        next_done = min((log.progress_done or 0) + 1, log.progress_total or 0)
        self._update_progress(log, done=next_done, message=message)
