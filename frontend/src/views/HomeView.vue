<template>
  <div class="page">
    <section class="section">
      <h1>市场总览</h1>
      <div class="grid">
        <MetricCard label="数据库股票数" :value="stocks.length" />
        <MetricCard label="最新交易日" :value="latestDate || '-'" />
        <MetricCard label="最近同步状态" :value="latestLog?.status || '-'" />
        <MetricCard label="总成交额" :value="formatAmount(totalAmount)" />
      </div>
    </section>

    <section class="grid">
      <div class="section">
        <div class="section-head">
          <h2>成交额 Top 10</h2>
          <RouterLink class="text-link" to="/market">查看市场</RouterLink>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>代码</th>
                <th>名称</th>
                <th>涨跌幅</th>
                <th>成交额</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in amountLeaders" :key="row.symbol">
                <td>
                  <RouterLink class="text-link" :to="`/stock/${row.symbol}`">{{ row.symbol }}</RouterLink>
                </td>
                <td>{{ row.name || "-" }}</td>
                <td :class="valueClass(row.pct_chg)">{{ formatPct(row.pct_chg) }}</td>
                <td>{{ formatAmount(row.amount) }}</td>
              </tr>
              <tr v-if="amountLeaders.length === 0">
                <td colspan="4" class="muted">暂无行情数据，请先执行同步。</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="section">
        <div class="section-head">
          <h2>评分 Top 10</h2>
          <RouterLink class="text-link" to="/factors">因子排行</RouterLink>
        </div>
        <RankTable :rows="scoreRank" mode="score" />
      </div>
    </section>

    <section class="grid">
      <div class="section">
        <div class="section-head">
          <h2>涨跌分布</h2>
          <RouterLink class="text-link" to="/market">市场行情</RouterLink>
        </div>
        <div class="market-summary">
          <div>
            <span>上涨</span>
            <strong class="up">{{ upCount }}</strong>
          </div>
          <div>
            <span>下跌</span>
            <strong class="down">{{ downCount }}</strong>
          </div>
          <div>
            <span>平盘</span>
            <strong>{{ flatCount }}</strong>
          </div>
          <div>
            <span>覆盖股票</span>
            <strong>{{ quotes.length }}</strong>
          </div>
        </div>
      </div>

      <div class="section">
        <div class="section-head">
          <h2>最近同步</h2>
          <RouterLink class="text-link" to="/sync">同步任务</RouterLink>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>任务</th>
                <th>状态</th>
                <th>进度</th>
                <th>时间</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="log in logs.slice(0, 5)" :key="log.id">
                <td>{{ log.task_name }}</td>
                <td><span :class="{ running: log.status === 'running' }">{{ log.status }}</span></td>
                <td>{{ progressText(log) }}</td>
                <td>{{ formatTime(log.start_time) }}</td>
              </tr>
              <tr v-if="logs.length === 0">
                <td colspan="4" class="muted">暂无同步日志。</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import MetricCard from "@/components/MetricCard.vue";
import RankTable from "@/components/RankTable.vue";
import { apiGet, type Daily, type Factor, type Stock, type SyncLog } from "@/lib/api";

const stocks = ref<Stock[]>([]);
const quotes = ref<Array<Daily & { name?: string }>>([]);
const scoreRank = ref<Array<Factor & { name?: string }>>([]);
const logs = ref<SyncLog[]>([]);

const latestDate = computed(() => quotes.value[0]?.trade_date ?? "");
const latestLog = computed(() => logs.value[0] ?? null);
const upCount = computed(() => quotes.value.filter((row) => Number(row.pct_chg ?? 0) > 0).length);
const downCount = computed(() => quotes.value.filter((row) => Number(row.pct_chg ?? 0) < 0).length);
const flatCount = computed(() => quotes.value.length - upCount.value - downCount.value);
const totalAmount = computed(() => quotes.value.reduce((sum, row) => sum + Number(row.amount || 0), 0));
const amountLeaders = computed(() =>
  [...quotes.value].sort((a, b) => Number(b.amount ?? 0) - Number(a.amount ?? 0)).slice(0, 10),
);

onMounted(async () => {
  [stocks.value, quotes.value, scoreRank.value, logs.value] = await Promise.all([
    apiGet<Stock[]>("/stocks"),
    apiGet<Array<Daily & { name?: string }>>("/market/quotes"),
    apiGet<Array<Factor & { name?: string }>>("/market/rank?rank_type=score&limit=10"),
    apiGet<SyncLog[]>("/sync/logs?limit=5"),
  ]);
});

function valueClass(value: number | null | undefined) {
  const numeric = Number(value ?? 0);
  if (numeric > 0) return "up";
  if (numeric < 0) return "down";
  return "";
}

function formatPct(value: number | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${numeric.toFixed(2)}%` : "-";
}

function formatAmount(value: number | string | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "-";
  if (numeric >= 100000000) return `${(numeric / 100000000).toFixed(2)}亿`;
  if (numeric >= 10000) return `${(numeric / 10000).toFixed(2)}万`;
  return numeric.toFixed(2);
}

function progressText(log: SyncLog) {
  const status = log.status.trim().toLowerCase();
  if (status === "success" || status === "partial_success") return "100%";
  if (!log.progress_total) return status === "running" ? "准备中" : "-";
  const percent = Math.min(100, Math.max(0, Math.round((log.progress_done / log.progress_total) * 100)));
  return `${percent}%`;
}

function formatTime(value: string) {
  return value.replace("T", " ").slice(0, 19);
}
</script>
