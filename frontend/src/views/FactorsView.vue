<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <h1>因子评分排行</h1>
        <div class="segmented">
          <button :class="{ secondary: activeTab !== 'cross' }" @click="activeTab = 'cross'">横截面评分</button>
          <button :class="{ secondary: activeTab !== 'legacy' }" @click="activeTab = 'legacy'">旧版评分</button>
        </div>
      </div>

      <div v-if="activeTab === 'cross'" class="table-wrap">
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

      <RankTable v-else :rows="legacyRank" mode="score" />
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import RankTable from "@/components/RankTable.vue";
import { apiGet, type Factor, type FactorScore } from "@/lib/api";

const activeTab = ref<"cross" | "legacy">("cross");
const legacyRank = ref<Array<Factor & { name?: string }>>([]);
const scoreRank = ref<Array<FactorScore & { name?: string }>>([]);

onMounted(async () => {
  [scoreRank.value, legacyRank.value] = await Promise.all([
    apiGet<Array<FactorScore & { name?: string }>>("/market/factor-scores?period=1d&limit=50"),
    apiGet<Array<Factor & { name?: string }>>("/market/rank?rank_type=score&limit=50"),
  ]);
});

function formatScore(value: number | string | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric.toFixed(2) : "-";
}
</script>
