<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>美股板块</h1>
          <p class="muted">
            11 个 GICS 一级行业，用对应 SPDR 行业 ETF 作为板块指数代理。
            <span class="live-chip" :class="sessionClass">{{ sessionLabel }}</span>
            最新价/涨跌幅为实时行情，5 日 / 20 日 / 相对强度截至 {{ asOf || "-" }}。
          </p>
        </div>
        <div class="segmented">
          <button class="secondary" @click="syncAll" :disabled="syncing || loading">
            {{ syncing ? "同步中…" : "同步板块数据" }}
          </button>
          <button class="secondary" @click="load" :disabled="loading">
            {{ loading ? "刷新中" : "刷新" }}
          </button>
        </div>
      </div>
      <p class="muted" v-if="syncMessage">{{ syncMessage }}</p>
      <p class="error" v-if="error">{{ error }}</p>
    </section>

    <section class="section">
      <div class="market-summary">
        <div>
          <span>上涨板块</span>
          <strong class="up">{{ upCount }}</strong>
        </div>
        <div>
          <span>下跌板块</span>
          <strong class="down">{{ downCount }}</strong>
        </div>
        <div>
          <span>领涨</span>
          <strong class="up">{{ leader?.name || "-" }}</strong>
        </div>
        <div>
          <span>领跌</span>
          <strong class="down">{{ laggard?.name || "-" }}</strong>
        </div>
      </div>

      <div class="table-wrap">
        <table class="quote-table">
          <thead>
            <tr>
              <th>排名</th>
              <th>板块</th>
              <th>ETF</th>
              <th>最新价</th>
              <th>涨跌幅</th>
              <th>5日</th>
              <th>20日</th>
              <th>相对强度(20日)</th>
              <th>成交量</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in sortedRows" :key="row.symbol">
              <td class="muted">{{ row.rank ?? "-" }}</td>
              <td>{{ row.name }}</td>
              <td>
                <RouterLink class="text-link" :to="`/stock/${row.symbol}`">{{ row.symbol }}</RouterLink>
              </td>
              <td class="num">{{ formatPrice(displayPrice(row)) }}</td>
              <td class="num" :class="valueClass(displayPct(row))">{{ formatPct(displayPct(row)) }}</td>
              <td class="num" :class="valueClass(row.return_5d)">{{ formatPct(row.return_5d) }}</td>
              <td class="num" :class="valueClass(row.return_20d)">{{ formatPct(row.return_20d) }}</td>
              <td class="num" :class="valueClass(row.relative_20d)">{{ formatPct(row.relative_20d) }}</td>
              <td class="num">{{ formatVolume(row.volume) }}</td>
            </tr>
            <tr v-if="!loading && sortedRows.length === 0">
              <td colspan="9" class="muted">暂无板块数据，请点右上角「同步板块数据」。</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="muted">
        相对强度 = 板块 20 日收益 − 11 个板块 20 日收益的中位数，用来判断强者恒强的相对位置。
        板块用 ETF 代理，与官方行业指数存在权重和跟踪误差。
      </p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { apiGet, apiPost, type SyncLog, type UsSector } from "@/lib/api";

const rows = ref<UsSector[]>([]);
const loading = ref(true);
const syncing = ref(false);
const error = ref("");
const syncMessage = ref("");

const tracked = computed(() => rows.value.filter((row) => row.tracked));
const trackedCount = computed(() => tracked.value.length);
const asOf = computed(() => tracked.value[0]?.trade_date ?? "");
const sessionLabel = computed(() => {
  const session = tracked.value.find((row) => row.session)?.session;
  switch (session) {
    case "pre_market":
      return "盘前";
    case "regular":
      return "盘中";
    case "after_hours":
      return "盘后";
    default:
      return tracked.value.some((row) => row.live_price != null) ? "收盘" : "无实时";
  }
});
const sessionClass = computed(() => `session-${tracked.value.find((row) => row.session)?.session ?? "closed"}`);

// 有实时行情就显示实时的，没有才回落到日线
function displayPrice(row: UsSector) {
  return row.live_price ?? row.close;
}
function displayPct(row: UsSector): number | null {
  return row.live_pct ?? row.pct_chg;
}

const upCount = computed(() => tracked.value.filter((row) => (displayPct(row) ?? 0) > 0).length);
const downCount = computed(() => tracked.value.filter((row) => (displayPct(row) ?? 0) < 0).length);
const byChange = computed(() =>
  tracked.value
    .filter((row) => displayPct(row) != null)
    .sort((a, b) => (displayPct(b) as number) - (displayPct(a) as number)),
);
const leader = computed(() => byChange.value[0] ?? null);
const laggard = computed(() => byChange.value[byChange.value.length - 1] ?? null);
const sortedRows = computed(() =>
  [...rows.value].sort((a, b) => {
    if (a.rank == null && b.rank == null) return a.symbol.localeCompare(b.symbol);
    if (a.rank == null) return 1;
    if (b.rank == null) return -1;
    return a.rank - b.rank;
  }),
);

async function load() {
  loading.value = true;
  error.value = "";
  try {
    rows.value = await apiGet<UsSector[]>("/market/us-sectors");
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载美股板块失败";
  } finally {
    loading.value = false;
  }
}

async function syncAll() {
  syncing.value = true;
  error.value = "";
  syncMessage.value = "同步已启动，11 个板块大约需要 1 分钟…";
  try {
    const log = await apiPost<SyncLog>("/sync/us-sectors");
    await waitForLog(log.id);
    await load();
    syncMessage.value = "同步完成";
  } catch (err) {
    error.value = err instanceof Error ? err.message : "同步美股板块失败";
  } finally {
    syncing.value = false;
  }
}

async function waitForLog(logId: number) {
  for (let attempt = 0; attempt < 90; attempt += 1) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    const logs = await apiGet<SyncLog[]>("/sync/logs?limit=20");
    const log = logs.find((item) => item.id === logId);
    if (!log) continue;
    if (log.status !== "running") {
      if (log.error_message) error.value = `部分板块同步失败：${log.error_message}`;
      return;
    }
    syncMessage.value = `同步中 ${log.progress_done}/${log.progress_total} · ${log.progress_message || ""}`;
  }
}

function formatPrice(value: number | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric.toFixed(2) : "-";
}

function formatPct(value: number | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${numeric >= 0 ? "+" : ""}${numeric.toFixed(2)}%` : "-";
}

function formatVolume(value: number | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "-";
  if (numeric >= 1_000_000_000) return `${(numeric / 1_000_000_000).toFixed(2)}B`;
  if (numeric >= 1_000_000) return `${(numeric / 1_000_000).toFixed(2)}M`;
  if (numeric >= 1_000) return `${(numeric / 1_000).toFixed(1)}K`;
  return numeric.toFixed(0);
}

function valueClass(value: number | null | undefined) {
  const numeric = Number(value ?? 0);
  if (numeric > 0) return "up";
  if (numeric < 0) return "down";
  return "";
}

onMounted(load);
</script>

<style scoped>
.section-head {
  align-items: flex-start !important;
}

/* 头部文案变长后，右侧两个按钮会被压缩换行，这里锁死不换行 */
.segmented {
  flex: 0 0 auto;
}

.segmented button {
  flex: 0 0 auto;
  white-space: nowrap;
}

.live-chip {
  display: inline-block;
  padding: 1px 8px;
  margin: 0 4px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  vertical-align: 1px;
}

.session-pre_market {
  color: #b45309;
  background: #fef3c7;
}

.session-regular {
  color: #0f766e;
  background: #d1fae5;
}

.session-after_hours {
  color: #1d4ed8;
  background: #dbeafe;
}

.session-closed {
  color: #5b6472;
  background: #eef1f5;
}

/* 手机：摘要卡两列、按钮不铺满、表格缩字 */
@media (max-width: 560px) {
  .segmented {
    flex-wrap: wrap;
    width: 100%;
    justify-content: flex-end;
  }
  .segmented button {
    width: auto !important;
  }
  .market-summary {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }
  .market-summary div {
    padding: 10px !important;
    min-width: 0 !important;
  }
  .market-summary strong {
    font-size: 18px !important;
    margin-top: 4px !important;
  }
  .market-summary span {
    font-size: 12px !important;
  }
  .quote-table th,
  .quote-table td {
    padding: 8px 6px !important;
    font-size: 13px !important;
  }
}
</style>

