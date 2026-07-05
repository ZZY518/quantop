<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <h1>因子评分排行</h1>
      </div>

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
              <td colspan="9" class="muted">暂无横截面评分数据，请先同步或重算 v3 因子。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { apiGet, type FactorScore } from "@/lib/api";

const scoreRank = ref<Array<FactorScore & { name?: string }>>([]);

onMounted(async () => {
  scoreRank.value = await apiGet<Array<FactorScore & { name?: string }>>("/market/factor-scores?period=1d&limit=50");
});

function formatScore(value: number | string | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric.toFixed(2) : "-";
}
</script>
