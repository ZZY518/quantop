const API_BASE = import.meta.env.VITE_API_BASE || "/api";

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
  pre_close?: number | null;
  change_amount?: number | null;
  pct_chg?: number | null;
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

export type UsSector = {
  symbol: string;
  name: string;
  name_en: string;
  tracked: boolean;
  trade_date: string | null;
  close: number | null;
  pct_chg: number | null;
  return_5d: number | null;
  return_20d: number | null;
  volume: number | null;
  relative_20d: number | null;
  rank: number | null;
  live_price: number | null;
  live_pct: number | null;
  session: string | null;
};

export type UsConceptLeader = {
  symbol: string;
  name: string;
  pct_chg: number;
};

export type UsConceptConstituent = UsConceptLeader & {
  price: number;
  regular_pct: number;
};

export type UsConcept = {
  name: string;
  emoji: string;
  pct_chg: number | null;
  count: number;
  up: number;
  down: number;
  session: string;
  leaders: UsConceptLeader[];
  constituents: UsConceptConstituent[];
  unlisted: string[];
};

export type UsConceptResponse = {
  session: string;
  updated_at: string;
  symbols: number;
  concepts: UsConcept[];
};

export type HuaweiMember = {
  symbol: string;
  code: string;
  name: string;
  price: number;
  pct_chg: number;
  amount: number;
  high: number;
  low: number;
  industry: string;
  segment: string;
  hot_rank: number | null;
};

export type HuaweiPoolItem = {
  symbol: string;
  code: string;
  name: string;
  segment: string;
  industry: string;
  price: number;
  pct_chg: number;
  amount: number;
  amount_rank: number | null;
  hot_rank: number | null;
  in_amount_top: boolean;
  in_popular_top: boolean;
};

export type HuaweiHotPool = {
  popular_size: number;
  popular_count: number;
  amount_sum: number;
  combo: HuaweiPoolItem[];
  amount_top: HuaweiPoolItem[];
  popular_top: HuaweiPoolItem[];
};

export type HuaweiBoard = {
  board: string;
  count: number;
};

export type HuaweiSegment = {
  segment: string;
  pct_chg: number;
  count: number;
  up: number;
  down: number;
};

export type HuaweiBoardResponse = {
  board: string;
  count: number;
  up: number;
  down: number;
  pct_chg: number | null;
  updated_at: string;
  segments: HuaweiSegment[];
  hot_pool: HuaweiHotPool;
  members: HuaweiMember[];
};

export type DataSourceHealth = {
  source: string;
  state: "ok" | "cooldown" | "failed" | "idle";
  cooldown_s: number;
  latency_ms: number | null;
  oks: number;
  fails: number;
  last_ok: string | null;
  last_fail: string | null;
  last_error: string;
};

export type DataSourceGroup = {
  key: string;
  label: string;
  note: string;
  default_chain: string[];
  chain: string[];
  env: string;
  override: string | null;
  sources: DataSourceHealth[];
};

export type QdiiIndex = {
  label: string;
  symbol: string;
  pct: number | null;
  pct_close: number | null;
  pct_after: number | null;
  session: string;
};

export type QdiiFund = {
  code: string;
  name: string;
  short: string;
  pct: number | null;
  session: string;
  pct_close: number | null;
  pct_after: number | null;
  covered: number;
  as_of: string | null;
  holdings_count: number;
};

export type QdiiFundsResponse = {
  session: string;
  updated_at: string;
  indices: QdiiIndex[];
  fx: { current: number | null; prev_close: number | null; pct: number };
  funds: QdiiFund[];
};

export type QdiiConstituent = {
  symbol: string;
  name: string;
  weight: number;
  pct: number | null;
  contribution: number | null;
  close_pct: number | null;
  after_pct: number | null;
  close_contribution: number | null;
  after_contribution: number | null;
  price: number | null;
};

export type QdiiDetail = {
  code: string;
  name: string;
  short: string;
  session: string;
  pct: number;
  pct_close: number;
  pct_after: number;
  covered: number;
  as_of: string | null;
  base_as_of: string | null;
  fx: { current: number | null; prev_close: number | null; pct: number };
  constituents: QdiiConstituent[];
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

export type Ma5WatchStatus = "pending" | "stale_signal" | "waiting" | "triggered" | "invalidated" | "below_watch" | "no_quote";

export type Ma5WatchItem = {
  symbol: string;
  name: string;
  signal_date: string;
  amount_rank: number | null;
  hot_rank: number | null;
  signal_close: number | null;
  ma5: number | null;
  ma20: number | null;
  trigger_price: number | null;
  invalidate_price: number | null;
  price: number | null;
  pct_chg: number | null;
  open: number | null;
  high: number | null;
  low: number | null;
  prev_close: number | null;
  quote_time: string | null;
  quote_date: string | null;
  status: Ma5WatchStatus;
  distance_pct: number | null;
};

export type Ma5Watchlist = {
  generated_at: string;
  signal_date: string | null;
  candidate_count: number;
  quote_time: string | null;
  quote_date: string | null;
  quote_error: string | null;
  amount_limit?: number;
  hot_limit?: number;
  counts: Record<Ma5WatchStatus, number>;
  items: Ma5WatchItem[];
};

export type DataSourceSettings = {
  current: string;
  options: string[];
};

export type SchedulerConfig = {
  id: number;
  name: string;
  task_type: string;
  cron: string;
  enabled: boolean;
  payload_json: Record<string, unknown>;
  description: string | null;
  last_run_at: string | null;
  created_at: string;
  updated_at: string;
};

export type SchedulerConfigInput = {
  name: string;
  task_type: string;
  cron: string;
  enabled: boolean;
  payload_json: Record<string, unknown>;
  description?: string | null;
};

export type StudyImage = {
  id: number;
  url: string;
  alt: string;
  position: number;
};

export type StudyNote = {
  id: number;
  note_date: string;
  title: string;
  category: string | null;
  source_url: string;
  source_site: string | null;
  transcript_html: string;
  transcript_text: string;
  screenshot_count: number;
  word_count: number;
  images: StudyImage[];
  last_synced_at: string | null;
  updated_at: string | null;
};

export type StudyDay = {
  date: string;
  note_count: number;
  screenshot_count: number;
  categories: string[];
  notes: StudyNote[];
};

export type StudyOverview = {
  source_url: string;
  source_name: string;
  total_days: number;
  total_notes: number;
  total_images: number;
  last_synced_at: string | null;
  days: StudyDay[];
};

export type StudySyncResult = {
  source_url: string;
  source_name: string;
  added: number;
  updated: number;
  unchanged: number;
  downloaded_images: number;
  errors: string[];
  total_notes: number;
  total_days: number;
  synced_at: string;
};

export function studyOverview(): Promise<StudyOverview> {
  return apiGet<StudyOverview>("/study/overview");
}

export function syncStudy(): Promise<StudySyncResult> {
  return apiPost<StudySyncResult>("/study/sync");
}

export type DailyReviewImage = {
  id: number;
  order_no: number;
  url: string;
  original_name: string;
  caption: string;
  times: string[];
  source_mtime: string | null;
};

export type DailyReviewItem = {
  id: number;
  position: number;
  order_no: number;
  kind: "logic" | "image";
  title: string | null;
  published_time: string | null;
  category: string | null;
  paragraphs: string[];
  notes: string[];
  images: DailyReviewImage[];
};

export type DailyReviewDay = {
  date: string;
  weekday: string;
  image_count: number;
  logic_count: number;
  image_only_count: number;
  updated_at: string | null;
  items: DailyReviewItem[];
};

export type DailyReviewDaySummary = {
  id: number;
  date: string;
  weekday: string;
  image_count: number;
  logic_count: number;
  image_only_count: number;
  updated_at: string | null;
};

export type DailyReviewOverview = {
  total_days: number;
  total_images: number;
  total_logic: number;
  total_image_only: number;
  date_start: string | null;
  date_end: string | null;
  api_prefix: string;
  days: DailyReviewDaySummary[];
};

export function dailyReviewOverview(): Promise<DailyReviewOverview> {
  return apiGet<DailyReviewOverview>("/reviews/overview");
}

export function dailyReview(date: string): Promise<DailyReviewDay> {
  return apiGet<DailyReviewDay>(`/reviews/days/${date}`);
}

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

export async function apiPut<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "PUT",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await errorMessage(res, "PUT", path));
  return res.json();
}

export async function apiDelete<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { method: "DELETE" });
  if (!res.ok) throw new Error(await errorMessage(res, "DELETE", path));
  return res.json();
}

async function errorMessage(res: Response, method: string, path: string): Promise<string> {
  let detail = "";
  const raw = await res.text().catch(() => "");
  try {
    const body = JSON.parse(raw);
    detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
  } catch {
    detail = raw;
  }
  return `${method} ${path} failed: ${res.status}${detail ? ` - ${detail}` : ""}`;
}

export { API_BASE };
