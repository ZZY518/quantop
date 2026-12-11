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

      <div class="section-head sub-head">
        <div>
          <h2>回踩 MA5 回测 <span class="muted count-text" v-if="ma5Backtest">共 {{ ma5Backtest.trade_count }} 笔 · 展示最近 {{ ma5Backtest.recent_trades.length }} 笔</span></h2>
          <p class="muted">以上方当前趋势人气候选为股票池，回看最近 500 个交易日内盘中回踩 MA5 买入、持有 5 个交易日的收益。</p>
        </div>
      </div>

      <div class="market-summary backtest-summary">
        <div>
          <span>候选/样本</span>
          <strong>{{ ma5Backtest?.candidate_count ?? 0 }} / {{ ma5Backtest?.trade_count ?? 0 }}</strong>
        </div>
        <div>
          <span>胜率</span>
          <strong>{{ formatRatio(ma5Backtest?.win_rate) }}</strong>
        </div>
        <div>
          <span>平均5日收益</span>
          <strong :class="valueClass(ma5Backtest?.avg_return_5d)">{{ formatRatio(ma5Backtest?.avg_return_5d) }}</strong>
        </div>
        <div>
          <span>最好/最差</span>
          <strong>{{ formatRatio(ma5Backtest?.best_return_5d) }} / {{ formatRatio(ma5Backtest?.worst_return_5d) }}</strong>
        </div>
      </div>

      <div class="table-wrap candidate-table-wrap">
        <table class="quote-table factor-score-table">
          <thead>
            <tr>
              <th>买入日</th>
              <th>代码</th>
              <th>名称</th>
              <th>候选内成交额排名</th>
              <th>买入价(MA5)</th>
              <th>卖出日</th>
              <th>卖出价</th>
              <th>5日收益</th>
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
              <td class="num" :class="valueClass(row.return_5d)">{{ formatRatio(row.return_5d) }}</td>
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
import { onMounted, ref } from "vue";
import { apiGet, type FactorScore, type HotTrendCandidate, type HotTrendScoredCandidate, type Ma5PullbackBacktest } from "@/lib/api";

const activeTab = ref<"candidates" | "scores">("candidates");
const loading = ref(true);
const error = ref("");
const scoreRank = ref<Array<FactorScore & { name?: string }>>([]);
const hotTrendCandidates = ref<HotTrendCandidate[]>([]);
const hotTrendScoredCandidates = ref<HotTrendScoredCandidate[]>([]);
const ma5Backtest = ref<Ma5PullbackBacktest | null>(null);

onMounted(async () => {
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
});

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
