<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>新高选股</h1>
          <p class="muted">
            按「创 N 日新高」筛选，勾选后一键批量生成视频 · 数据截至
            <strong>{{ data?.as_of || "-" }}</strong> · 池子 {{ data?.universe ?? 0 }} 只 · 命中
            <strong>{{ data?.count ?? 0 }}</strong> 只
          </p>
        </div>
        <button class="secondary" @click="load" :disabled="loading">
          {{ loading ? "刷新中" : "刷新" }}
        </button>
      </div>

      <div class="filters">
        <div class="segmented">
          <button v-for="option in dayOptions" :key="option" :class="{ secondary: days !== option }" @click="setDays(option)">
            {{ option === 0 ? "历史新高" : `${option} 日新高` }}
          </button>
        </div>
        <div class="segmented">
          <button :class="{ secondary: basis !== 'close' }" @click="setBasis('close')">收盘口径</button>
          <button :class="{ secondary: basis !== 'high' }" @click="setBasis('high')">最高价口径</button>
        </div>
        <div class="segmented">
          <button v-for="option in sortOptions" :key="option.value" :class="{ secondary: sort !== option.value }" @click="setSort(option.value)">
            {{ option.label }}
          </button>
        </div>
      </div>
      <p class="muted hint">
        收盘口径：最新收盘价高于前 {{ days }} 个交易日的最高收盘价（更严）；最高价口径：盘中最高价突破前
        {{ days }} 日最高价（含冲高回落）。
      </p>
      <p class="error" v-if="error">{{ error }}</p>
    </section>

    <section class="section">
      <div class="section-head">
        <h2>
          上榜标的
          <span class="muted count-text" v-if="hits.length">已选 {{ selected.length }} / {{ hits.length }}</span>
        </h2>
        <button class="secondary" @click="toggleAll">{{ allSelected ? "取消全选" : "全选" }}</button>
      </div>

      <div class="table-wrap">
        <table class="quote-table">
          <thead>
            <tr>
              <th class="pick">选</th>
              <th>代码</th>
              <th>名称</th>
              <th>收盘</th>
              <th>涨跌幅</th>
              <th>成交额</th>
              <th>前高</th>
              <th>突破</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in hits" :key="row.symbol" :class="{ picked: selected.includes(row.symbol) }">
              <td class="pick">
                <input type="checkbox" :value="row.symbol" v-model="selected" />
              </td>
              <td>
                <RouterLink class="text-link" :to="`/stock/${row.symbol}`">{{ row.symbol }}</RouterLink>
              </td>
              <td>{{ row.name }}</td>
              <td class="num">{{ formatPrice(row.close) }}</td>
              <td class="num" :class="valueClass(row.pct_chg)">{{ formatPct(row.pct_chg) }}</td>
              <td class="num">{{ formatAmount(row.amount) }}</td>
              <td class="num muted">{{ formatPrice(row.prev_high) }}</td>
              <td class="num" :class="valueClass(row.break_pct)">{{ formatPct(row.break_pct) }}</td>
            </tr>
            <tr v-if="!loading && hits.length === 0">
              <td colspan="8" class="muted">没有符合条件的标的，换个天数或口径试试。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="section">
      <h2>批量生成视频</h2>
      <p class="muted hint">
        每个标的会生成一条竖向短视频（1080×1920），内容是「从起点买入持有到现在」的走势复盘，
        起点可用「回看交易日」调整。
      </p>
      <div class="actions">
        <label class="field">
          <span>回看交易日</span>
          <input v-model.number="lookback" type="number" min="5" max="250" />
        </label>
        <label class="field">
          <span>时长(秒)</span>
          <select v-model.number="seconds">
            <option :value="15">15</option>
            <option :value="30">30</option>
            <option :value="45">45</option>
          </select>
        </label>
        <label class="field">
          <span>清晰度</span>
          <select v-model="quality">
            <option value="1080">1080P</option>
            <option value="2k">2K</option>
          </select>
        </label>
        <label class="field">
          <span>主题</span>
          <select v-model="theme">
            <option value="dark">深色</option>
            <option value="warm">暖色</option>
            <option value="tech">科技</option>
          </select>
        </label>
        <button @click="generate" :disabled="creating || selected.length === 0">
          {{ creating ? "提交中" : `生成个股视频（${selected.length}）` }}
        </button>
        <button class="secondary" @click="generateRank" :disabled="creating || hits.length === 0">
          生成榜单视频
        </button>
      </div>
      <p class="muted" v-if="message">{{ message }}</p>
      <p class="error" v-if="error">{{ error }}</p>
      <p class="muted hint" v-if="lastJobs.length">
        最近提交：{{ lastJobs.map((job) => `${job.symbol}#${job.id}`).join("、") }} —— 到
        <RouterLink class="text-link" to="/video">视频页</RouterLink> 看进度和下载。
      </p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { apiGet, apiPost } from "@/lib/api";

type NewHighHit = {
  symbol: string;
  name: string;
  close: number;
  high: number | null;
  pct_chg: number | null;
  amount: number;
  prev_high: number;
  prev_high_date: string;
  break_pct: number | null;
};

type NewHighResult = {
  as_of: string | null;
  days: number;
  basis: string;
  universe: number;
  count: number;
  hits: NewHighHit[];
};

const dayOptions = [20, 60, 120, 0];
const days = ref(20);
const basis = ref<"close" | "high">("close");
const sortOptions = [
  { value: "pct", label: "按涨幅" },
  { value: "amount", label: "按成交额" },
  { value: "break", label: "按突破幅度" },
] as const;
const sort = ref<"pct" | "amount" | "break">("pct");
const data = ref<NewHighResult | null>(null);
const loading = ref(true);
const error = ref("");
const selected = ref<string[]>([]);
const lookback = ref(60);
const seconds = ref(30);
const quality = ref("1080");
const theme = ref("dark");
const creating = ref(false);
const message = ref("");
const lastJobs = ref<Array<{ id: number; symbol: string; buy_date: string }>>([]);

const hits = computed(() => data.value?.hits ?? []);
const allSelected = computed(() => hits.value.length > 0 && selected.value.length === hits.value.length);

function setDays(value: number) {
  if (days.value === value) return;
  days.value = value;
  load();
}

function setSort(value: "pct" | "amount" | "break") {
  if (sort.value === value) return;
  sort.value = value;
  load();
}

function setBasis(value: "close" | "high") {
  if (basis.value === value) return;
  basis.value = value;
  load();
}

function toggleAll() {
  selected.value = allSelected.value ? [] : hits.value.map((row) => row.symbol);
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    data.value = await apiGet<NewHighResult>(
      `/market/new-highs?days=${days.value}&basis=${basis.value}&sort=${sort.value}&limit=100`,
    );
    selected.value = selected.value.filter((symbol) => hits.value.some((row) => row.symbol === symbol));
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载新高列表失败";
  } finally {
    loading.value = false;
  }
}

async function generateRank() {
  creating.value = true;
  error.value = "";
  message.value = "";
  try {
    const result = await apiPost<{ job_id: number; count: number }>("/video/rank-job", {
      days: days.value,
      basis: basis.value,
      sort: "pct",
      limit: Math.min(10, hits.value.length || 10),
      video_seconds: seconds.value,
      quality: quality.value,
      theme: theme.value,
      title:
        days.value === 0
          ? "历史新高"
          : days.value <= 22
            ? "创月新高"
            : days.value <= 66
              ? "创季新高"
              : "创半年新高",
    });
    lastJobs.value = [];
    message.value = `榜单视频已提交（任务 #${result.job_id}，${result.count} 只），到视频页下载。`;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "提交榜单视频失败";
  } finally {
    creating.value = false;
  }
}

async function generate() {
  if (selected.value.length === 0) return;
  creating.value = true;
  error.value = "";
  message.value = "";
  try {
    const result = await apiPost<{ count: number; jobs: Array<{ id: number; symbol: string; buy_date: string }> }>(
      "/video/jobs/batch",
      {
        symbols: selected.value,
        lookback_trading_days: lookback.value,
        badge: days.value <= 22 ? "创月新高" : days.value <= 66 ? "创季新高" : "创半年新高",
        video_seconds: seconds.value,
        quality: quality.value,
        theme: theme.value,
      },
    );
    lastJobs.value = result.jobs ?? [];
    message.value = `已提交 ${result.count} 个视频任务，正在后台渲染（每个约 1～2 分钟）。`;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "提交失败";
  } finally {
    creating.value = false;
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

function formatAmount(value: number | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "-";
  if (numeric >= 100000000) return `${(numeric / 100000000).toFixed(2)}亿`;
  if (numeric >= 10000) return `${(numeric / 10000).toFixed(0)}万`;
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
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 8px;
}

.filters .segmented {
  flex-wrap: wrap;
}

.hint {
  font-size: 13px;
  line-height: 1.7;
  margin: 8px 0 0;
}

.pick {
  width: 44px;
  text-align: center;
}

.picked {
  background: #f4fbfa;
}

.section-head > button.secondary {
  justify-self: end;
  width: fit-content;
  white-space: nowrap;
}

@media (max-width: 560px) {
  .segmented button,
  .actions button {
    width: auto !important;
  }
  .quote-table th,
  .quote-table td {
    padding: 8px 6px !important;
    font-size: 13px !important;
  }
}
</style>
