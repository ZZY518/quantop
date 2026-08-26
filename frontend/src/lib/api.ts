const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000/api";

export type Stock = {
  symbol: string;
  name: string;
  market: string;
  exchange: string;
  industry: string | null;
  list_date: string | null;
  status: string;
};

export type Daily = {
  symbol: string;
  trade_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  pre_close: number | null;
  change_amount: number | null;
  pct_chg: number | null;
  volume: number;
  amount: number;
};

export type ChartBar = {
  symbol: string;
  period: string;
  trade_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  amount: number;
  ma5: number | null;
  ma10: number | null;
  ma20: number | null;
  ma60: number | null;
  macd: number | null;
  macd_signal: number | null;
  macd_hist: number | null;
};

export type Factor = {
  symbol: string;
  name?: string;
  trade_date: string;
  ma5: number | null;
  ma10: number | null;
  ma20: number | null;
  ma60: number | null;
  rsi6: number | null;
  rsi12: number | null;
  macd: number | null;
  macd_signal: number | null;
  macd_hist: number | null;
  return_1d: number | null;
  return_5d: number | null;
  return_20d: number | null;
  return_60d: number | null;
  return_120d: number | null;
  volatility_20d: number | null;
  volatility_60d: number | null;
  ma20_slope: number | null;
  ma60_slope: number | null;
  high_60d_dist: number | null;
  high_120d_dist: number | null;
  amount_ma20: number | null;
  amount_ratio_20d: number | null;
  max_drawdown_60d: number | null;
  score_trend: number | null;
  score_momentum: number | null;
  score_risk: number | null;
  total_score: number | null;
};

export type HotRank = {
  rank: number;
  symbol: string;
  name: string;
  has_local_stock: boolean;
  latest_price: number | null;
  change_amount: number | null;
  pct_chg: number | null;
  source: string;
  fetched_at: string;
};

export type SyncLog = {
  id: number;
  task_name: string;
  source: string;
  biz_date: string | null;
  status: string;
  start_time: string;
  end_time: string | null;
  total_count: number;
  success_count: number;
  fail_count: number;
  progress_total: number;
  progress_done: number;
  progress_message: string | null;
  error_message: string | null;
};

export type FactorScore = {
  symbol: string;
  name?: string;
  period: string;
  trade_date: string;
  score_version: string;
  score_trend: number | null;
  score_momentum: number | null;
  score_liquidity: number | null;
  score_risk: number | null;
  total_score: number | null;
  rank_total: number | null;
};

export type HotTrendCandidate = {
  symbol: string;
  name?: string;
  trade_date: string;
  amount_rank: number;
  hot_rank: number | null;
  close: number;
  pct_chg: number | null;
  amount: number;
  ma5: number | null;
  ma10: number | null;
  ma20: number | null;
  ma60: number | null;
  ma20_slope: number | null;
  ma60_slope: number | null;
  ma5_spread: number | null;
  ma20_spread: number | null;
  return_20d: number | null;
  score_trend: number | null;
  total_score: number | null;
  rank_total: number | null;
};

export type HotTrendScoredCandidate = HotTrendCandidate & {
  trend_score: number;
  ma10_spread: number | null;
  price_ma20_spread: number | null;
  high_60d_dist: number | null;
  amount_ratio_20d: number | null;
};

export type Ma5PullbackTrade = {
  symbol: string;
  name?: string;
  trade_date: string;
  exit_date: string;
  amount_rank: number;
  buy_price: number;
  exit_price: number;
  return_5d: number;
  close: number;
  ma5: number;
  ma20: number | null;
  ma20_slope: number | null;
};

export type Ma5PullbackBacktest = {
  hold_days: number;
  amount_limit: number;
  hot_limit: number;
  lookback_days: number;
  candidate_count: number;
  trade_count: number;
  win_rate: number | null;
  avg_return_5d: number | null;
  best_return_5d: number | null;
  worst_return_5d: number | null;
  latest_trade_date: string | null;
  recent_trades: Ma5PullbackTrade[];
};

export type DataSourceSettings = {
  current: string;
  options: string[];
};

export type SectorFundRankItem = {
  rank: number;
  sector_code: string;
  sector_name: string;
  pct_change: number | string | null;
  main_net_inflow: number | string | null;
  main_net_ratio: number | string | null;
  top_stock_name: string | null;
  top_stock_code: string | null;
};

export type SectorFundRank = {
  sector_type: "industry" | "concept";
  window: "today" | "5d" | "10d";
  trade_date: string | null;
  captured_at: string | null;
  source: string | null;
  rows: SectorFundRankItem[];
};

export type SectorFundPoint = {
  time: string;
  main_net_inflow: number | string | null;
  pct_change: number | string | null;
};

export type SectorFundSeries = {
  sector_code: string;
  sector_name: string;
  latest_main_net_inflow: number | string | null;
  latest_pct_change: number | string | null;
  points: SectorFundPoint[];
};

export type SectorFundIntraday = {
  sector_type: "industry" | "concept";
  trade_date: string | null;
  captured_at: string | null;
  slots: string[];
  series: SectorFundSeries[];
  collected_slots: number;
};

export async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) throw new Error(await errorMessage(res, "GET", path));
  return res.json();
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await errorMessage(res, "POST", path));
  return res.json();
}

export async function apiDelete<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await errorMessage(res, "DELETE", path));
  return res.json();
}

async function errorMessage(res: Response, method: string, path: string): Promise<string> {
  let detail = "";
  try {
    const body = await res.json();
    detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
  } catch {
    detail = await res.text();
  }
  return `${method} ${path} failed: ${res.status}${detail ? ` - ${detail}` : ""}`;
}

export { API_BASE };
