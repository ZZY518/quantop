<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <h1>因子评分排行</h1>
        <div class="segmented">
          <button :class="{ secondary: activeTab !== 'candidates' }" @click="activeTab = 'candidates'">趋势人气候选</button>
          <button :class="{ secondary: activeTab !== 'scores' }" @click="activeTab = 'scores'">横截面评分</button>
        </div>
      </div>

      <p class="muted" v-if="loading">数据加载中…</p>
      <p class="error" v-if="error">{{ error }}</p>

      <template v-if="activeTab === 'candidates'">
      <div class="factor-explain">
        <div>
          <h2>趋势人气候选逻辑</h2>
          <p>
            先取最新日线成交额 Top 100，再与东方财富人气榜 Top 100 取交集，最后保留宽松均线向上发散的股票。
          </p>
        </div>
        <div class="factor-formula">
          <span>入选条件</span>
          <strong>成交额前100 + 人气前100 + close&gt;MA20 + MA5/MA10&gt;MA20 + MA20&gt;MA60</strong>
        </div>
        <div class="factor-grid">
          <div>
            <strong>成交额排名</strong>
            <span>使用最新交易日成交额从高到低排序</span>
          </div>
          <div>
            <strong>人气排名</strong>
            <span>使用东方财富人气榜实时排名</span>
          </div>
          <div>
            <strong>趋势向上</strong>
            <span>MA20 斜率为正，MA60 不明显下行</span>
          </div>
          <div>
            <strong>均线发散</strong>
            <span>MA5 比 MA20 高 1% 以上，MA20 比 MA60 高 2% 以上</span>
          </div>
        </div>
      </div>

      <div class="section-head sub-head price-watch-head">
        <div>
          <h2>价格盯盘候选池 <span class="muted count-text" v-if="watchlist && watchlist.signal_date">信号基准日 {{ watchlist.signal_date }}</span></h2>
          <p class="muted">
            用上方最新已收盘日筛出的 {{ watchlist?.candidate_count ?? 0 }} 只观察股。下一交易日盘中只看两件事：价格有没有回踩到 MA5 观察价，以及有没有跌破 MA20 失效位。
          </p>
        </div>
        <div class="actions">
          <button class="secondary" :disabled="watchLoading" @click="loadWatchlist(true)">{{ watchLoading ? "更新中…" : "刷新价格" }}</button>
        </div>
      </div>

      <p class="error" v-if="watchError">{{ watchError }}</p>
      <template v-if="watchlist && watchlist.items.length">
        <div class="watch-meta">
          <span>行情时间 <strong>{{ watchlist.quote_time || "暂无行情" }}</strong></span>
          <span>页面刷新 <strong>{{ formatWatchTime(watchlist.generated_at) }}</strong></span>
          <span>点击股票代码可查看详情</span>
        </div>
        <div class="watch-pending-note" v-if="watchlist.counts.pending === watchlist.candidate_count">
          当前行情日期还等于信号基准日，当天已经收盘，所以不判定“触发”。下一个交易日开盘后会按实时最高/最低价自动更新状态。
        </div>
        <div class="watch-stale-note" v-if="watchlist.counts.stale_signal">
          日线数据还停留在 {{ watchlist.signal_date }}，实时行情已经到 {{ watchlist.quote_date || "更晚日期" }}，中间已经有交易日过去。请先同步最新日线，系统不会用旧候选池判断今天的触发。
        </div>
        <div class="watch-status-strip">
          <span class="watch-chip stale_signal" v-if="watchlist.counts.stale_signal">日线待更新 {{ watchlist.counts.stale_signal }}</span>
          <span class="watch-chip pending" v-if="watchlist.counts.pending">待下一交易日 {{ watchlist.counts.pending }}</span>
          <span class="watch-chip waiting" v-if="watchlist.counts.waiting">等待回踩 {{ watchlist.counts.waiting }}</span>
          <span class="watch-chip triggered" v-if="watchlist.counts.triggered">已回踩触发 {{ watchlist.counts.triggered }}</span>
          <span class="watch-chip invalidated" v-if="watchlist.counts.invalidated">跌破失效位 {{ watchlist.counts.invalidated }}</span>
          <span class="watch-chip below_watch" v-if="watchlist.counts.below_watch">已低于观察价 {{ watchlist.counts.below_watch }}</span>
          <span class="watch-chip no_quote" v-if="watchlist.counts.no_quote">暂无行情 {{ watchlist.counts.no_quote }}</span>
        </div>
        <div class="table-wrap candidate-table-wrap">
          <table class="quote-table factor-score-table watch-table">
            <thead>
              <tr>
                <th>股票</th>
                <th>人气排名</th>
                <th>候选池内成交额名次</th>
                <th>最新价 / 涨跌幅</th>
                <th title="上一交易日收盘后的MA5，作为下一交易日回踩观察价">回踩观察价 = MA5</th>
                <th title="正数表示最新价还在观察价上方；负数表示已经低于观察价">距离观察价</th>
                <th title="最新已收盘日的MA20；下一交易日现价跌破这里视为趋势失效">失效位 = MA20</th>
                <th>盘中状态</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in watchlist.items" :key="item.symbol">
                <td>
                  <RouterLink class="text-link" :to="`/stock/${item.symbol}`">{{ item.name }}</RouterLink>
                  <span class="watch-code">{{ item.symbol }}</span>
                </td>
                <td class="num">{{ item.hot_rank ?? "-" }}</td>
                <td class="num">{{ item.amount_rank ?? "-" }}</td>
                <td class="num">
                  {{ formatPrice(item.price) }}
                  <span :class="valueClass(item.pct_chg)" class="watch-pct" v-if="item.pct_chg != null">{{ formatPct(item.pct_chg) }}</span>
                </td>
                <td class="num watch-trigger">{{ formatPrice(item.trigger_price) }}</td>
                <td class="num" :class="valueClass(item.distance_pct)">{{ formatWatchDistance(item.distance_pct) }}</td>
                <td class="num">{{ formatPrice(item.invalidate_price) }}</td>
                <td><span class="watch-status" :class="item.status">{{ watchStatusLabel(item.status) }}</span></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="watch-legend">
          <strong>状态怎么判定：</strong>现价跌破 MA20 → 趋势失效；盘中最高/最低价跨过 MA5，且现价仍在 MA20 上方 → 已回踩触发；现价已在 MA5 下方但当日没碰到 MA5 → 已低于观察价；其余为等待回踩。这里只是价格提醒，不会自动下单。
        </p>
      </template>
      <p class="muted" v-else-if="!watchLoading && !watchError">暂无趋势候选股，暂时没有盯盘池。</p>

      <div class="section-head sub-head">
        <div>
          <h2>回踩5日均线：历史表现测试 <span class="muted count-text" v-if="ma5Backtest">最近 {{ ma5Backtest.lookback_days }} 个交易日</span></h2>
        </div>
      </div>

      <div class="backtest-explainer">
        <p>
          <strong>怎么测的：</strong>拿当前筛出的
          <b>{{ ma5Backtest?.candidate_count ?? 0 }} 只趋势候选股</b>，倒推它们过去 {{ ma5Backtest?.lookback_days ?? 500 }} 个交易日的表现。
        </p>
        <ol class="backtest-steps">
          <li>当天仍处于<strong>上升趋势</strong></li>
          <li>盘中最低价回踩到<strong>5日均线（MA5）</strong></li>
          <li>假设正好按 <strong>MA5 的价格买入</strong></li>
          <li>持有 <strong>{{ ma5Backtest?.hold_days ?? 5 }} 个交易日</strong>后，按当天收盘价卖出</li>
        </ol>
        <p class="backtest-caveat">
          这是历史统计，不是实盘收益：没扣手续费、印花税和滑点；而且是用<strong>今天的股票池</strong>回看历史，结果可能偏乐观。
        </p>
      </div>

      <div class="market-summary backtest-summary">
        <div>
          <span>当前候选股票池</span>
          <strong>{{ ma5Backtest?.candidate_count ?? 0 }} 只</strong>
          <small>用来回看历史的股票数量</small>
        </div>
        <div>
          <span>历史触发次数</span>
          <strong>{{ ma5Backtest?.trade_count ?? 0 }} 次</strong>
          <small>不是股票数量，同一只股票可多次触发</small>
        </div>
        <div>
          <span>赚钱次数占比</span>
          <strong>{{ formatRatio(ma5Backtest?.win_rate) }}</strong>
          <small v-if="ma5Backtest">{{ winCount(ma5Backtest) }} 次盈利 / {{ ma5Backtest.trade_count }} 次</small>
        </div>
        <div>
          <span>平均每次收益</span>
          <strong :class="valueClass(ma5Backtest?.avg_return_5d)">{{ formatSignedRatio(ma5Backtest?.avg_return_5d) }}</strong>
          <small>持有5个交易日 · 不是年化收益</small>
        </div>
      </div>

      <div class="backtest-spread" v-if="ma5Backtest">
        <span>单笔最好 <strong class="up">{{ formatSignedRatio(ma5Backtest.best_return_5d) }}</strong></span>
        <span>单笔最差 <strong class="down">{{ formatSignedRatio(ma5Backtest.worst_return_5d) }}</strong></span>
        <span>回看区间 <strong>最近 {{ ma5Backtest.lookback_days }} 个交易日</strong></span>
      </div>

      <p class="backtest-reading" v-if="ma5Backtest && ma5Backtest.trade_count > 0">
        <strong>怎么读：</strong>{{ ma5Backtest.trade_count }} 次机会里约 {{ winCount(ma5Backtest) }} 次赚钱，平均每次
        {{ formatSignedRatio(ma5Backtest.avg_return_5d) }}；但赚钱次数不到一半，单笔最差
        {{ formatSignedRatio(ma5Backtest.worst_return_5d) }}。平均为正不代表稳赚，要同时看胜率和波动。
      </p>

      <div class="backtest-table-title">
        <strong>最近触发明细</strong>
        <span v-if="ma5Backtest">只展示最近 {{ ma5Backtest.recent_trades.length }} 笔；全部 {{ ma5Backtest.trade_count }} 笔都参与上面统计</span>
      </div>
      <div class="table-wrap candidate-table-wrap">
        <table class="quote-table factor-score-table">
          <thead>
            <tr>
              <th>触发/买入日</th>
              <th>代码</th>
              <th>名称</th>
              <th title="在候选股票池内部的成交额排名，不是全市场排名">候选池内成交额名次</th>
              <th title="回测假设按5日均线价格成交，不是你的真实成本">假设买入价 = MA5</th>
              <th>5个交易日后卖出日</th>
              <th>卖出日收盘价</th>
              <th title="卖出日收盘价 ÷ 假设买入价 - 1，未扣手续费和滑点">单笔收益（未扣费）</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in ma5Backtest?.recent_trades || []" :key="`${row.symbol}-${row.trade_date}`">
              <td>{{ row.trade_date }}</td>
              <td>
                <RouterLink class="text-link" :to="`/stock/${row.symbol}`">{{ row.symbol }}</RouterLink>
              </td>
              <td>{{ row.name || "-" }}</td>
              <td class="num">{{ row.amount_rank }}</td>
              <td class="num">{{ formatPrice(row.buy_price) }}</td>
              <td>{{ row.exit_date }}</td>
              <td class="num">{{ formatPrice(row.exit_price) }}</td>
              <td class="num" :class="valueClass(row.return_5d)">{{ formatSignedRatio(row.return_5d) }}</td>
            </tr>
            <tr v-if="!ma5Backtest || ma5Backtest.recent_trades.length === 0">
              <td colspan="8" class="muted">暂无回测样本。</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="section-head sub-head">
        <div>
          <h2>成交额 + 人气 + 趋势候选</h2>
          <p class="muted">成交额 Top 100 与人气榜 Top 100 交集，并满足宽松均线向上发散条件，允许回踩 MA5/MA10。（按人气排名排序）</p>
        </div>
      </div>

      <div class="table-wrap candidate-table-wrap">
        <table class="quote-table factor-score-table">
          <thead>
            <tr>
              <th>代码</th>
              <th>名称</th>
              <th>日期</th>
              <th>成交额排名</th>
              <th>人气排名</th>
              <th>最新价</th>
              <th>涨跌幅</th>
              <th>成交额</th>
              <th>MA20斜率</th>
              <th>MA5/MA20</th>
              <th>MA20/MA60</th>
              <th>20日收益</th>
              <th>横截面总分</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in hotTrendCandidates" :key="`${row.symbol}-${row.trade_date}`">
              <td>
                <RouterLink class="text-link" :to="`/stock/${row.symbol}`">{{ row.symbol }}</RouterLink>
              </td>
              <td>{{ row.name || "-" }}</td>
              <td>{{ row.trade_date }}</td>
              <td class="num">{{ row.amount_rank }}</td>
              <td class="num">{{ row.hot_rank || "-" }}</td>
              <td class="num">{{ formatPrice(row.close) }}</td>
              <td class="num" :class="valueClass(row.pct_chg)">{{ formatPct(row.pct_chg) }}</td>
              <td class="num">{{ formatAmount(row.amount) }}</td>
              <td class="num up">{{ formatRatio(row.ma20_slope) }}</td>
              <td class="num up">{{ formatRatio(row.ma5_spread) }}</td>
              <td class="num up">{{ formatRatio(row.ma20_spread) }}</td>
              <td class="num" :class="valueClass(row.return_20d)">{{ formatRatio(row.return_20d) }}</td>
              <td class="num up">{{ formatScore(row.total_score) }}</td>
            </tr>
            <tr v-if="hotTrendCandidates.length === 0">
              <td colspan="13" class="muted">暂无符合条件的股票。</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="section-head sub-head">
        <div>
          <h2>评分版趋势候选</h2>
          <p class="muted">保留成交额、人气、价格站上 MA20、MA20 高于 MA60、MA20 斜率向上的底线，再按均线强度、斜率、量能和位置综合排序。（按趋势评分排序）</p>
        </div>
      </div>

      <div class="table-wrap candidate-table-wrap">
        <table class="quote-table factor-score-table">
          <thead>
            <tr>
              <th>代码</th>
              <th>名称</th>
              <th>日期</th>
              <th>趋势评分</th>
              <th>成交额排名</th>
              <th>人气排名</th>
              <th>最新价</th>
              <th>MA20斜率</th>
              <th>MA60斜率</th>
              <th>MA5/MA20</th>
              <th>MA20/MA60</th>
              <th>量能比</th>
              <th>距60日高点</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in hotTrendScoredCandidates" :key="`scored-${row.symbol}-${row.trade_date}`">
              <td>
                <RouterLink class="text-link" :to="`/stock/${row.symbol}`">{{ row.symbol }}</RouterLink>
              </td>
              <td>{{ row.name || "-" }}</td>
              <td>{{ row.trade_date }}</td>
              <td class="num up">{{ formatScore(row.trend_score) }}</td>
              <td class="num">{{ row.amount_rank }}</td>
              <td class="num">{{ row.hot_rank || "-" }}</td>
              <td class="num">{{ formatPrice(row.close) }}</td>
              <td class="num" :class="valueClass(row.ma20_slope)">{{ formatRatio(row.ma20_slope) }}</td>
              <td class="num" :class="valueClass(row.ma60_slope)">{{ formatRatio(row.ma60_slope) }}</td>
              <td class="num" :class="valueClass(row.ma5_spread)">{{ formatRatio(row.ma5_spread) }}</td>
              <td class="num" :class="valueClass(row.ma20_spread)">{{ formatRatio(row.ma20_spread) }}</td>
              <td class="num">{{ formatMultiple(row.amount_ratio_20d) }}</td>
              <td class="num" :class="valueClass(row.high_60d_dist)">{{ formatRatio(row.high_60d_dist) }}</td>
            </tr>
            <tr v-if="hotTrendScoredCandidates.length === 0">
              <td colspan="13" class="muted">暂无评分版趋势候选。</td>
            </tr>
          </tbody>
        </table>
      </div>
      </template>

      <template v-else>
      <div class="factor-explain">
        <div>
          <h2>当前评分逻辑</h2>
          <p>
            评分基于 v1 研究表的横截面排名，每个交易日、每个周期单独比较股票池内所有股票。各项分数使用
            percent rank 转成 0-100 分，排名越靠前分数越高。
          </p>
        </div>
        <div class="factor-formula">
          <span>总分</span>
          <strong>趋势 40% + 动量 30% + 流动性 20% + 风险 10%</strong>
        </div>
        <div class="factor-grid">
          <div>
            <strong>趋势</strong>
            <span>20 日收益率 return_20d，越高越好</span>
          </div>
          <div>
            <strong>动量</strong>
            <span>5 日收益率 return_5d，越高越好</span>
          </div>
          <div>
            <strong>流动性</strong>
            <span>成交额相对 20 日均值 amount_ratio_20d，越高越好</span>
          </div>
          <div>
            <strong>风险</strong>
            <span>当日收益率 return_1d 反向排名，避免追当日过热</span>
          </div>
        </div>
        <details>
          <summary>因子明细</summary>
          <div class="factor-detail">
            <span>均线：MA5、MA10、MA20、MA60</span>
            <span>技术指标：RSI6、RSI12、MACD、DIF、DEA</span>
            <span>收益率：1日、5日、20日、60日、120日</span>
            <span>波动和回撤：20日/60日波动率、60日最大回撤</span>
            <span>趋势位置：MA20/MA60斜率、距离60日/120日高点</span>
            <span>成交额：20日均额、当日成交额相对20日均额</span>
          </div>
        </details>
      </div>

      <div class="section-head sub-head">
        <h2>横截面评分</h2>
      </div>

      <div class="table-wrap">
        <table class="quote-table factor-score-table">
          <thead>
            <tr>
              <th>排名</th>
              <th>代码</th>
              <th>名称</th>
              <th>日期</th>
              <th>趋势</th>
              <th>动量</th>
              <th>流动性</th>
              <th>风险</th>
              <th>总分</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in scoreRank" :key="`${row.symbol}-${row.trade_date}`">
              <td class="muted">{{ row.rank_total || "-" }}</td>
              <td>
                <RouterLink class="text-link" :to="`/stock/${row.symbol}`">{{ row.symbol }}</RouterLink>
              </td>
              <td>{{ row.name || "-" }}</td>
              <td>{{ row.trade_date }}</td>
              <td class="num">{{ formatScore(row.score_trend) }}</td>
              <td class="num">{{ formatScore(row.score_momentum) }}</td>
              <td class="num">{{ formatScore(row.score_liquidity) }}</td>
              <td class="num">{{ formatScore(row.score_risk) }}</td>
              <td class="num up">{{ formatScore(row.total_score) }}</td>
            </tr>
            <tr v-if="scoreRank.length === 0">
              <td colspan="9" class="muted">暂无横截面评分数据，请先同步或重算 v1 因子。</td>
            </tr>
          </tbody>
        </table>
      </div>
      </template>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from "vue";
import {
  apiGet,
  type FactorScore,
  type HotTrendCandidate,
  type HotTrendScoredCandidate,
  type Ma5PullbackBacktest,
  type Ma5Watchlist,
  type Ma5WatchStatus,
} from "@/lib/api";

const activeTab = ref<"candidates" | "scores">("candidates");
const loading = ref(true);
const error = ref("");
const scoreRank = ref<Array<FactorScore & { name?: string }>>([]);
const hotTrendCandidates = ref<HotTrendCandidate[]>([]);
const hotTrendScoredCandidates = ref<HotTrendScoredCandidate[]>([]);
const ma5Backtest = ref<Ma5PullbackBacktest | null>(null);
const watchlist = ref<Ma5Watchlist | null>(null);
const watchLoading = ref(true);
const watchError = ref("");
let watchTimer: number | undefined;
let watchRequestInFlight = false;

async function loadWatchlist(manual = false) {
  if (watchRequestInFlight) return;
  watchRequestInFlight = true;
  if (manual) watchLoading.value = true;
  try {
    watchlist.value = await apiGet<Ma5Watchlist>("/market/ma5-pullback/watchlist?amount_limit=100&hot_limit=100");
    watchError.value = "";
  } catch (err) {
    watchError.value = `盯盘池加载失败：${err instanceof Error ? err.message : String(err)}`;
  } finally {
    watchRequestInFlight = false;
    watchLoading.value = false;
  }
}

/** Poll only in the A-share intraday window; outside it manual refresh is enough. */
function insideTradingWindow() {
  const now = new Date();
  const day = now.getDay();
  const minutes = now.getHours() * 60 + now.getMinutes();
  return day >= 1 && day <= 5 && ((minutes >= 9 * 60 + 15 && minutes <= 11 * 60 + 32) || (minutes >= 12 * 60 + 58 && minutes <= 15 * 60 + 5));
}

onMounted(async () => {
  void loadWatchlist(false);
  const [scores, candidates, scoredCandidates, backtest] = await Promise.allSettled([
    apiGet<Array<FactorScore & { name?: string }>>("/market/factor-scores?period=1d&limit=50"),
    apiGet<HotTrendCandidate[]>("/market/hot-trend-candidates?amount_limit=100&hot_limit=100"),
    apiGet<HotTrendScoredCandidate[]>("/market/hot-trend-scored-candidates?amount_limit=100&hot_limit=100&limit=30"),
    apiGet<Ma5PullbackBacktest>(
      "/market/ma5-pullback-backtest?amount_limit=100&hot_limit=100&hold_days=5&recent_limit=30&lookback_days=500",
    ),
  ]);
  if (scores.status === "fulfilled") scoreRank.value = scores.value;
  if (candidates.status === "fulfilled") hotTrendCandidates.value = candidates.value;
  if (scoredCandidates.status === "fulfilled") hotTrendScoredCandidates.value = scoredCandidates.value;
  if (backtest.status === "fulfilled") ma5Backtest.value = backtest.value;

  const failures = [scores, candidates, scoredCandidates, backtest].filter((item) => item.status === "rejected");
  if (failures.length > 0) {
    const reason = (failures[0] as PromiseRejectedResult).reason;
    error.value = `有 ${failures.length} 个接口加载失败：${reason instanceof Error ? reason.message : String(reason)}`;
  }
  loading.value = false;
  watchTimer = window.setInterval(() => {
    if (document.visibilityState === "visible" && insideTradingWindow()) void loadWatchlist(false);
  }, 10000);
});

onUnmounted(() => {
  if (watchTimer !== undefined) window.clearInterval(watchTimer);
});

function formatWatchTime(value: string | null) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleTimeString("zh-CN", { hour12: false });
}

function formatWatchDistance(value: number | null) {
  if (value == null) return "-";
  return `${value > 0 ? "+" : ""}${Number(value).toFixed(2)}%`;
}

function watchStatusLabel(status: Ma5WatchStatus) {
  return {
    pending: "待下一交易日",
    stale_signal: "日线待更新",
    waiting: "等待回踩",
    triggered: "已回踩触发",
    invalidated: "跌破失效位",
    below_watch: "已低于观察价",
    no_quote: "暂无行情",
  }[status] ?? status;
}

function formatScore(value: number | string | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric.toFixed(2) : "-";
}

function formatPrice(value: number | string | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric.toFixed(2) : "-";
}

function formatPct(value: number | string | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${numeric.toFixed(2)}%` : "-";
}

function formatRatio(value: number | string | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${(numeric * 100).toFixed(2)}%` : "-";
}

function formatSignedRatio(value: number | string | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "-";
  const pct = (numeric * 100).toFixed(2);
  return `${numeric > 0 ? "+" : ""}${pct}%`;
}

function winCount(data: Ma5PullbackBacktest) {
  if (data.win_rate == null) return 0;
  return Math.round(Number(data.win_rate) * data.trade_count);
}

function formatMultiple(value: number | string | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${numeric.toFixed(2)}x` : "-";
}

function formatAmount(value: number | string | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "-";
  if (numeric >= 100000000) return `${(numeric / 100000000).toFixed(2)}亿`;
  if (numeric >= 10000) return `${(numeric / 10000).toFixed(2)}万`;
  return numeric.toFixed(2);
}

function valueClass(value: number | string | null | undefined) {
  const numeric = Number(value ?? 0);
  if (numeric > 0) return "up";
  if (numeric < 0) return "down";
  return "";
}
</script>

<style scoped>
.backtest-explainer {
  background: #f8fafc;
  border: 1px solid var(--line);
  border-left: 4px solid #4f46e5;
  border-radius: 8px;
  color: var(--text);
  font-size: 14px;
  line-height: 1.75;
  margin-bottom: 12px;
  padding: 13px 16px;
}

.backtest-explainer p {
  margin: 0;
}

.backtest-steps {
  counter-reset: step;
  display: grid;
  gap: 8px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  list-style: none;
  margin: 10px 0;
  padding: 0;
}

.backtest-steps li {
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 8px;
  counter-increment: step;
  font-size: 13px;
  line-height: 1.55;
  padding: 8px 10px 8px 34px;
  position: relative;
}

.backtest-steps li::before {
  background: #eef2ff;
  border-radius: 50%;
  color: #4338ca;
  content: counter(step);
  font-size: 11px;
  font-weight: 700;
  height: 18px;
  left: 9px;
  line-height: 18px;
  position: absolute;
  text-align: center;
  top: 9px;
  width: 18px;
}

.backtest-caveat {
  background: #fffbeb;
  border-radius: 6px;
  color: #92400e !important;
  font-size: 13px;
  padding: 7px 10px;
}

.backtest-summary small {
  color: var(--muted);
  display: block;
  font-size: 12px;
  line-height: 1.5;
  margin-top: 5px;
}

.backtest-spread {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0 8px;
}

.backtest-spread span {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 999px;
  color: var(--muted);
  font-size: 13px;
  padding: 5px 12px;
}

.backtest-spread strong {
  margin-left: 4px;
}

.backtest-reading {
  background: #f0f7ff;
  border: 1px solid #cfe1f7;
  border-left: 4px solid #2563eb;
  border-radius: 8px;
  font-size: 14px;
  line-height: 1.75;
  margin: 10px 0 14px;
  padding: 10px 14px;
}

.backtest-table-title {
  align-items: baseline;
  display: flex;
  flex-wrap: wrap;
  font-size: 15px;
  gap: 6px 14px;
  justify-content: space-between;
  margin: 14px 0 8px;
}

.backtest-table-title span {
  color: var(--muted);
  font-size: 12px;
}

.price-watch-head {
  margin-top: 22px;
}

.watch-meta {
  align-items: center;
  color: var(--muted);
  display: flex;
  flex-wrap: wrap;
  font-size: 12px;
  gap: 8px 18px;
  margin-bottom: 8px;
}

.watch-meta strong {
  color: var(--text);
  font-weight: 600;
}

.watch-pending-note {
  background: #f1f5f9;
  border-radius: 8px;
  color: #475467;
  font-size: 13px;
  line-height: 1.65;
  padding: 8px 12px;
}

.watch-stale-note {
  background: #fff7ed;
  border: 1px solid #fed7aa;
  border-radius: 8px;
  color: #9a3412;
  font-size: 13px;
  line-height: 1.65;
  padding: 8px 12px;
}

.watch-status-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 10px 0;
}

.watch-chip {
  border-radius: 999px;
  font-size: 13px;
  font-weight: 700;
  padding: 4px 12px;
}

.watch-chip.pending {
  background: #f1f5f9;
  color: #475467;
}

.watch-chip.stale_signal {
  background: #ffedd5;
  color: #9a3412;
}

.watch-chip.waiting {
  background: #eff6ff;
  color: #1d4ed8;
}

.watch-chip.triggered {
  background: #fff1f2;
  color: #be123c;
}

.watch-chip.invalidated {
  background: #ecfdf5;
  color: #047857;
}

.watch-chip.below_watch {
  background: #fffbeb;
  color: #b45309;
}

.watch-chip.no_quote {
  background: #f3f4f6;
  color: #6b7280;
}

.watch-code {
  color: var(--muted);
  display: block;
  font-size: 12px;
  margin-top: 2px;
}

.watch-pct {
  display: inline-block;
  font-size: 12px;
  font-weight: 700;
  margin-left: 6px;
}

.watch-trigger {
  color: #b45309;
  font-weight: 700;
}

.watch-status {
  border-radius: 999px;
  display: inline-block;
  font-size: 12px;
  font-weight: 700;
  padding: 3px 9px;
  white-space: nowrap;
}

.watch-status.pending {
  background: #f1f5f9;
  color: #475467;
}

.watch-status.stale_signal {
  background: #ffedd5;
  color: #9a3412;
}

.watch-status.waiting {
  background: #eff6ff;
  color: #1d4ed8;
}

.watch-status.triggered {
  background: #fff1f2;
  color: #be123c;
}

.watch-status.invalidated {
  background: #ecfdf5;
  color: #047857;
}

.watch-status.below_watch {
  background: #fffbeb;
  color: #b45309;
}

.watch-status.no_quote {
  background: #f3f4f6;
  color: #6b7280;
}

.watch-legend {
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
  margin: 8px 0 18px;
}

.watch-legend strong {
  color: var(--text);
}

@media (max-width: 900px) {
  .backtest-steps {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
