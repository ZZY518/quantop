<template>
  <div class="page sector-funds-page">
    <section class="section">
      <div class="section-head sector-funds-head">
        <div>
          <h1>板块资金</h1>
          <p class="muted">{{ statusText }}</p>
        </div>
        <div class="sector-fund-actions">
          <select v-model="selectedDate" @change="loadAll">
            <option v-for="value in dates" :key="value" :value="value">{{ value }}</option>
          </select>
          <button class="secondary" :disabled="loading" @click="loadAll">
            {{ loading ? "刷新中" : "刷新" }}
          </button>
        </div>
      </div>

      <div class="segmented sector-type-tabs">
        <button :class="{ secondary: sectorType !== 'industry' }" @click="changeSectorType('industry')">行业</button>
        <button :class="{ secondary: sectorType !== 'concept' }" @click="changeSectorType('concept')">概念</button>
      </div>

      <p v-if="error" class="error">{{ error }}</p>

      <div class="market-summary sector-fund-summary">
        <div><span>净流入板块</span><strong class="up">{{ inflowCount }}</strong></div>
        <div><span>净流出板块</span><strong class="down">{{ outflowCount }}</strong></div>
        <div><span>最大流入</span><strong class="up summary-amount">{{ formatAmount(maxInflow?.main_net_inflow) }}</strong></div>
        <div><span>最大流出</span><strong class="down summary-amount">{{ formatAmount(maxOutflow?.main_net_inflow) }}</strong></div>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <div>
          <h2>日内资金动态</h2>
          <p class="muted">{{ intradaySubtitle }}</p>
        </div>
      </div>
      <SectorFundFlowChart :data="chartData" />

      <div class="playback-bar" v-if="intraday.slots.length > 0">
        <button class="playback-btn" @click="togglePlay" :title="isPlaying ? '暂停' : '回放'">
          <svg v-if="isPlaying" width="16" height="16" viewBox="0 0 16 16" fill="currentColor"><rect x="3" y="2" width="4" height="12" rx="1"/><rect x="9" y="2" width="4" height="12" rx="1"/></svg>
          <svg v-else width="16" height="16" viewBox="0 0 16 16" fill="currentColor"><polygon points="3,2 14,8 3,14"/></svg>
        </button>
        <input type="range" class="playback-slider"
          :min="0"
          :max="Math.max(0, intraday.slots.length - 1)"
          :value="currentSlotIndex"
          @input="seekTo(Number(($event.target as HTMLInputElement).value))"
          :title="playbackTimeLabel"
        />
        <span class="playback-time">{{ playbackTimeLabel }}</span>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2>资金排行</h2>
        <div class="segmented">
          <button :class="{ secondary: windowType !== 'today' }" @click="changeWindow('today')">今日</button>
          <button :class="{ secondary: windowType !== '5d' }" @click="changeWindow('5d')">5日</button>
          <button :class="{ secondary: windowType !== '10d' }" @click="changeWindow('10d')">10日</button>
        </div>
      </div>
      <div class="table-wrap">
        <table class="quote-table sector-fund-table">
          <thead>
            <tr>
              <th>排名</th><th>板块</th><th>涨跌幅</th><th>主力净流入</th><th>净流入占比</th><th>净流入代表股</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in rank.rows" :key="row.sector_code">
              <td class="muted">{{ row.rank }}</td>
              <td><strong>{{ row.sector_name }}</strong><span class="sector-code">{{ row.sector_code }}</span></td>
              <td class="num" :class="valueClass(row.pct_change)">{{ formatPct(row.pct_change) }}</td>
              <td class="num" :class="valueClass(row.main_net_inflow)">{{ formatAmount(row.main_net_inflow) }}</td>
              <td class="num" :class="valueClass(row.main_net_ratio)">{{ formatPct(row.main_net_ratio) }}</td>
              <td>{{ row.top_stock_name || "-" }}<span v-if="row.top_stock_code" class="sector-code">{{ row.top_stock_code }}</span></td>
            </tr>
            <tr v-if="rank.rows.length === 0"><td colspan="6" class="muted">暂无板块资金数据</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import SectorFundFlowChart from "@/components/SectorFundFlowChart.vue";
import {
  apiGet,
  type SectorFundIntraday,
  type SectorFundRank,
  type SectorFundRankItem,
} from "@/lib/api";

type SectorType = "industry" | "concept";
type WindowType = "today" | "5d" | "10d";

const sectorType = ref<SectorType>("industry");
const windowType = ref<WindowType>("today");
const dates = ref<string[]>([]);
const selectedDate = ref("");
const loading = ref(false);
const error = ref("");
let refreshTimer: number | undefined;
const isPlaying = ref(false);
const currentSlotIndex = ref(0);
let playTimer: number | undefined;

const emptyRank = (): SectorFundRank => ({ sector_type: sectorType.value, window: windowType.value, trade_date: null, captured_at: null, source: null, rows: [] });
const emptyIntraday = (): SectorFundIntraday => ({ sector_type: sectorType.value, trade_date: null, captured_at: null, slots: [], series: [], collected_slots: 0 });
const rank = ref<SectorFundRank>(emptyRank());
const intraday = ref<SectorFundIntraday>(emptyIntraday());

const inflowCount = computed(() => rank.value.rows.filter((row) => numberValue(row.main_net_inflow) > 0).length);
const outflowCount = computed(() => rank.value.rows.filter((row) => numberValue(row.main_net_inflow) < 0).length);
const maxInflow = computed(() => [...rank.value.rows].sort((a, b) => numberValue(b.main_net_inflow) - numberValue(a.main_net_inflow))[0]);
const maxOutflow = computed(() => [...rank.value.rows].sort((a, b) => numberValue(a.main_net_inflow) - numberValue(b.main_net_inflow))[0]);
const statusText = computed(() => rank.value.captured_at ? `数据时间 ${formatDateTime(rank.value.captured_at)} · ${rank.value.rows.length} 个板块` : "等待首个资金快照");
const intradaySubtitle = computed(() => intraday.value.trade_date ? `${intraday.value.trade_date} · 已采集 ${intraday.value.collected_slots}/50 个时间点` : "等待交易时段采集");

const chartData = computed(() => {
  const data = intraday.value;
  if (data.series.length === 0) return data;
  return {
    ...data,
    series: data.series.map(s => {
      let carry: number | null = null;
      return {
        ...s,
        points: s.points.map(p => {
          const raw = Number(p.main_net_inflow);
          if (!isNaN(raw) && raw !== null && raw !== 0) carry = raw;
          return { ...p, main_net_inflow: carry };
        }),
      };
    }),
  };
});


const playbackTimeLabel = computed(() => {
  const total = intraday.value.slots.length || 0;
  if (total === 0) return "";
  const slot = intraday.value.slots[currentSlotIndex.value] || "";
  return `${slot} (${currentSlotIndex.value + 1}/${total})`;
});

async function loadDates() {
  dates.value = await apiGet<string[]>(`/market/sector-funds/dates?sector_type=${sectorType.value}`);
  if (!selectedDate.value || !dates.value.includes(selectedDate.value)) selectedDate.value = dates.value[0] || "";
}

async function loadAll() {
  pausePlay();
  loading.value = true;
  error.value = "";
  try {
    const dateQuery = selectedDate.value ? `&trade_date=${selectedDate.value}` : "";
    const [rankResult, intradayResult] = await Promise.all([
      apiGet<SectorFundRank>(`/market/sector-funds/rank?sector_type=${sectorType.value}&window=${windowType.value}&limit=500${dateQuery}`),
      apiGet<SectorFundIntraday>(`/market/sector-funds/intraday?sector_type=${sectorType.value}${selectedDate.value ? `&trade_date=${selectedDate.value}` : ""}`),
    ]);
    rank.value = rankResult;
    intraday.value = intradayResult;
    if (!selectedDate.value && intradayResult.trade_date) selectedDate.value = intradayResult.trade_date;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载板块资金失败";
  } finally {
    loading.value = false;
  }
}

async function changeSectorType(value: SectorType) {
  sectorType.value = value;
  selectedDate.value = "";
  await loadDates();
  await loadAll();
}

async function changeWindow(value: WindowType) {
  windowType.value = value;
  await loadAll();
}

function numberValue(value: number | string | null | undefined) {
  const result = Number(value ?? 0);
  return Number.isFinite(result) ? result : 0;
}

function formatAmount(value: number | string | null | undefined) {
  if (value == null) return "-";
  const result = numberValue(value);
  if (Math.abs(result) >= 100000000) return `${(result / 100000000).toFixed(2)}亿`;
  if (Math.abs(result) >= 10000) return `${(result / 10000).toFixed(2)}万`;
  return result.toFixed(2);
}

function formatPct(value: number | string | null | undefined) {
  if (value == null) return "-";
  return `${numberValue(value).toFixed(2)}%`;
}

function valueClass(value: number | string | null | undefined) {
  const result = numberValue(value);
  if (result > 0) return "up";
  if (result < 0) return "down";
  return "";
}

function formatDateTime(value: string) {
  return value.replace("T", " ").slice(0, 16);
}

function togglePlay() {
  if (!intraday.value.slots.length) return;
  if (isPlaying.value) { pausePlay(); } else { startPlay(); }
}

function startPlay() {
  if (currentSlotIndex.value >= intraday.value.slots.length - 1) currentSlotIndex.value = 0;
  isPlaying.value = true;
  playTimer = window.setInterval(() => {
    if (currentSlotIndex.value >= intraday.value.slots.length - 1) { pausePlay(); return; }
    currentSlotIndex.value++;
  }, 600);
}

function pausePlay() {
  isPlaying.value = false;
  if (playTimer !== undefined) { window.clearInterval(playTimer); playTimer = undefined; }
}

function seekTo(index: number) {
  currentSlotIndex.value = Math.max(0, Math.min(index, intraday.value.slots.length - 1));
}

onMounted(async () => {
  await loadDates();
  await loadAll();
  refreshTimer = window.setInterval(loadAll, 60000);
});
onBeforeUnmount(() => {
  window.clearInterval(refreshTimer);
  if (playTimer !== undefined) window.clearInterval(playTimer);
});

watch(() => intraday.value, () => {
  pausePlay();
  currentSlotIndex.value = 0;
}, { deep: false });
</script>
