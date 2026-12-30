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
          <button class="secondary" :disabled="loading || refreshing" title="重新获取最新板块资金数据" @click="refreshData">
            {{ refreshing ? "获取数据中…" : loading ? "刷新中" : "刷新" }}
          </button>
        </div>
      </div>

      <div class="segmented sector-type-tabs">
        <button
          v-for="tab in boardTypes"
          :key="tab.key"
          :class="{ secondary: boardType !== tab.key }"
          @click="changeBoardType(tab.key)"
        >
          {{ tab.label }}
        </button>
      </div>

      <p v-if="error" class="error">{{ error }}</p>
      <p v-if="refreshMessage" class="muted">{{ refreshMessage }}</p>

      <div class="market-summary sector-fund-summary">
        <div>
          <span>最大流入</span>
          <strong class="up summary-amount">{{ formatAmount(rank.inflow[0]?.main_net) }}</strong>
        </div>
        <div>
          <span>最大流出</span>
          <strong class="down summary-amount">{{ formatAmount(rank.outflow[0]?.main_net) }}</strong>
        </div>
        <div>
          <span>数据分钟</span>
          <strong>{{ intraday.minute || "-" }}</strong>
        </div>
        <div>
          <span>已采集</span>
          <strong>{{ intraday.slots.length }} 分钟</strong>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <div>
          <h2>日内资金曲线</h2>
          <p class="muted">{{ chartSubtitle }}</p>
        </div>
      </div>
      <SectorFundVideoCanvas
        :data="videoFrame"
        :visible="visibleSlots"
        :top="chartTop"
        theme="light"
      />

      <div class="playback-bar" v-if="playbackTotal > 0">
        <button class="playback-btn" :title="isPlaying ? '暂停' : '回放'" @click="togglePlay">
          <svg v-if="isPlaying" width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
            <rect x="3" y="2" width="4" height="12" rx="1" /><rect x="9" y="2" width="4" height="12" rx="1" />
          </svg>
          <svg v-else width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
            <polygon points="3,2 14,8 3,14" />
          </svg>
        </button>
        <input
          class="playback-slider"
          type="range"
          :min="1"
          :max="Math.max(1, playbackTotal)"
          :value="visibleSlots"
          :title="playbackLabel"
          @input="seekTo(Number(($event.target as HTMLInputElement).value))"
        />
        <span class="playback-time">{{ playbackLabel }}</span>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <div>
          <h2>资金排行</h2>
          <p class="muted">主力净额 = 超大单 + 大单（公开数据整理，截止 {{ intraday.minute || "-" }}）</p>
        </div>
        <div class="sector-fund-actions">
          <button :disabled="videoBusy" @click="makeVideo('light')">
            {{ videoBusy ? "生成中" : `生成资金视频（${videoSessionLabel}）` }}
          </button>
        </div>
      </div>
      <p v-if="videoMessage" class="muted">{{ videoMessage }}</p>

      <div class="sector-fund-tables">
        <div class="table-wrap">
          <table class="quote-table sector-fund-table">
            <thead>
              <tr><th>#</th><th>净流入板块</th><th class="num">涨跌幅</th><th class="num">主力净额</th></tr>
            </thead>
            <tbody>
              <tr v-for="(row, index) in rank.inflow" :key="row.board_code">
                <td class="muted">{{ index + 1 }}</td>
                <td><strong>{{ row.board_name }}</strong></td>
                <td class="num" :class="valueClass(row.pct_change)">{{ formatPct(row.pct_change) }}</td>
                <td class="num up">{{ formatAmount(row.main_net) }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="table-wrap">
          <table class="quote-table sector-fund-table">
            <thead>
              <tr><th>#</th><th>净流出板块</th><th class="num">涨跌幅</th><th class="num">主力净额</th></tr>
            </thead>
            <tbody>
              <tr v-for="(row, index) in rank.outflow" :key="row.board_code">
                <td class="muted">{{ index + 1 }}</td>
                <td><strong>{{ row.board_name }}</strong></td>
                <td class="num" :class="valueClass(row.pct_change)">{{ formatPct(row.pct_change) }}</td>
                <td class="num down">{{ formatAmount(row.main_net) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import SectorFundVideoCanvas from "@/components/SectorFundVideoCanvas.vue";
import { lastValidPointIndex, type RawVideoData } from "@/lib/sectorFundVideo";
import { apiGet, apiPost } from "@/lib/api";

type RankRow = {
  board_code: string;
  board_name: string;
  board_type: string;
  minute: string;
  pct_change: number | null;
  main_net: number | null;
};

type RankData = { trade_date: string | null; minute: string | null; inflow: RankRow[]; outflow: RankRow[] };

type IntradayData = {
  trade_date: string | null;
  minute: string | null;
  slots: string[];
  series: { board_code: string; board_name: string; points: unknown[] }[];
  rank: RankData | null;
};

type CollectResult = {
  status: "collected" | "failed" | "skipped";
  trade_date?: string;
  inserted?: number;
  updated?: number;
  boards?: number;
  reason?: string;
  hot_status?: "collected" | "failed" | "skipped";
  hot_count?: number;
  hot_reason?: string;
};

const dates = ref<string[]>([]);
const boardTypes = ref<{ key: string; label: string }[]>([
  { key: "industry", label: "行业" },
  { key: "concept", label: "概念" },
  { key: "area", label: "地区" },
]);
const selectedDate = ref("");
const boardType = ref("industry");
const loading = ref(false);
const refreshing = ref(false);
const error = ref("");
const refreshMessage = ref("");
const videoBusy = ref(false);
const videoMessage = ref("");

/** 与每日推送同款：当前场次自动判定，浅色主题，时长随场次（午盘 10s / 收盘 20s） */
function localDateKey(now: Date): string {
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

const videoSession = computed<"am" | "pm">(() => {
  const now = new Date();
  // 看历史日期时按收盘口径出片
  if (selectedDate.value && selectedDate.value !== localDateKey(now)) return "pm";
  const minutes = now.getHours() * 60 + now.getMinutes();
  return minutes <= 11 * 60 + 31 ? "am" : "pm";
});

const videoSeconds = computed(() => (videoSession.value === "am" ? 10 : 20));

const videoSessionLabel = computed(() =>
  videoSession.value === "am" ? `午盘 ${videoSeconds.value}s` : `收盘 ${videoSeconds.value}s`,
);

const intraday = ref<IntradayData>({ trade_date: null, minute: null, slots: [], series: [], rank: null });
const rank = ref<RankData>({ trade_date: null, minute: null, inflow: [], outflow: [] });

const visibleSlots = ref(0);
const isPlaying = ref(false);
let timer: number | null = null;

const chartTop = 10;

const videoFrame = ref<RawVideoData | null>(null);

/** 展示画布直接用「成片同一份数据」，保证网页显示 == 视频画面 */
async function loadVideoFrame(): Promise<void> {
  const query = new URLSearchParams({
    session: videoSession.value,
    top: String(chartTop),
    board_type: boardType.value,
  });
  if (selectedDate.value) query.set("trade_date", selectedDate.value);
  videoFrame.value = await apiGet<RawVideoData>(`/market/sector-funds/video-data?${query.toString()}`);
}

const statusText = computed(() => {
  if (!intraday.value.trade_date) return "暂无数据（交易日 09:30–15:00 自动采集）";
  if (!intraday.value.slots.length) return `${intraday.value.trade_date} · 暂无采集数据`;
  const count = intraday.value.series.length;
  return `${intraday.value.trade_date} · 已采集到 ${intraday.value.minute || "-"} · 展示 ${count} 个板块`;
});

const chartSubtitle = computed(() => {
  if (playbackTotal.value > 0) {
    return `上：主力净流入 Top${chartTop} / 下：主力净流出 Top${chartTop}，共 ${playbackTotal.value} 个分钟点`;
  }
  return intraday.value.trade_date ? "该日暂无采集数据" : "等待采集";
});

/** Full-day raw slots may contain only a prefix of valid points (morning/intraday). */
const playbackTotal = computed(() => {
  if (!videoFrame.value) return 0;
  return Math.max(0, lastValidPointIndex(videoFrame.value) + 1);
});

const playbackLabel = computed(() => {
  const slots = videoFrame.value?.slots ?? intraday.value.slots;
  if (!slots.length || visibleSlots.value < 1) return "-";
  const index = Math.min(slots.length - 1, Math.max(0, visibleSlots.value - 1));
  return slots[index] ?? "-";
});

function numeric(value: unknown): number | null {
  if (value == null) return null;
  const result = Number(value);
  return Number.isFinite(result) ? result : null;
}

function formatAmount(value: unknown): string {
  const result = numeric(value);
  if (result == null) return "-";
  if (Math.abs(result) >= 100000000) return `${(result / 100000000).toFixed(2)}亿`;
  if (Math.abs(result) >= 10000) return `${(result / 10000).toFixed(2)}万`;
  return result.toFixed(2);
}

function formatPct(value: unknown): string {
  const result = numeric(value);
  if (result == null) return "-";
  return `${result >= 0 ? "+" : ""}${result.toFixed(2)}%`;
}

function valueClass(value: unknown): string {
  const result = numeric(value);
  if (result == null) return "";
  return result >= 0 ? "up" : "down";
}

async function loadBasic(): Promise<void> {
  const basic = await apiGet<{
    dates: string[];
    available_dates?: string[];
    board_types: { key: string; label: string }[];
  }>(
    "/market/sector-funds/basic",
  );
  dates.value = basic.dates;
  if (basic.board_types?.length) boardTypes.value = basic.board_types;
  if (!selectedDate.value || !basic.dates.includes(selectedDate.value)) {
    const available = basic.available_dates ?? basic.dates;
    selectedDate.value = available.find((value) => basic.dates.includes(value)) ?? basic.dates[0] ?? "";
  }
}

async function loadAll(): Promise<void> {
  loading.value = true;
  error.value = "";
  stopPlay();
  videoFrame.value = null;
  visibleSlots.value = 0;
  try {
    const query = new URLSearchParams({ board_type: boardType.value, limit: "10" });
    if (selectedDate.value) query.set("trade_date", selectedDate.value);
    const data = await apiGet<IntradayData>(`/market/sector-funds/intraday?${query.toString()}`);
    intraday.value = data;
    rank.value = data.rank || { trade_date: data.trade_date, minute: data.minute, inflow: [], outflow: [] };
    await loadVideoFrame();
    const last = lastValidPointIndex(videoFrame.value);
    visibleSlots.value = last >= 0 ? last + 1 : 0;
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : String(exc);
  } finally {
    loading.value = false;
  }
}

async function refreshData(): Promise<void> {
  if (refreshing.value || loading.value) return;
  refreshing.value = true;
  error.value = "";
  refreshMessage.value = "";
  stopPlay();
  try {
    const result = await apiPost<CollectResult>("/market/sector-funds/collect?force=true");
    if (result.status !== "collected") {
      throw new Error(result.reason || (result.status === "skipped" ? "当前非交易时段，未采集" : "未获取到数据"));
    }
    await loadBasic();
    if (result.trade_date) selectedDate.value = result.trade_date;
    await loadAll();
    refreshMessage.value =
      `已获取 ${result.trade_date || selectedDate.value} 数据：` +
      `新增 ${result.inserted ?? 0} 条、更新 ${result.updated ?? 0} 条` +
      (result.hot_status === "collected"
        ? `；人气榜已更新 ${result.hot_count ?? 0} 个板块`
        : result.hot_status
          ? "；人气榜未更新"
          : "");
  } catch (exc) {
    error.value = `获取数据失败：${exc instanceof Error ? exc.message : String(exc)}`;
  } finally {
    refreshing.value = false;
  }
}

function changeBoardType(value: string): void {
  if (boardType.value === value) return;
  boardType.value = value;
  void loadAll();
}

function seekTo(value: number): void {
  const total = playbackTotal.value;
  if (!total) return;
  visibleSlots.value = Math.min(total, Math.max(1, Math.round(value)));
}

function stopPlay(): void {
  isPlaying.value = false;
  if (timer !== null) {
    window.clearInterval(timer);
    timer = null;
  }
}

function togglePlay(): void {
  if (isPlaying.value) {
    stopPlay();
    return;
  }
  const total = playbackTotal.value;
  if (total < 2) return;
  if (visibleSlots.value >= total) visibleSlots.value = 1;
  isPlaying.value = true;
  timer = window.setInterval(() => {
    if (visibleSlots.value >= total) {
      stopPlay();
      return;
    }
    visibleSlots.value += 1;
  }, 180);
}

async function makeVideo(theme: "dark" | "light"): Promise<void> {
  videoBusy.value = true;
  videoMessage.value = "";
  try {
    const query = new URLSearchParams({
      session: videoSession.value,
      theme,
      top: "10",
      video_seconds: String(videoSeconds.value),
      board_type: boardType.value,
    });
    if (selectedDate.value) query.set("trade_date", selectedDate.value);
    const result = await apiPost<{ job_id: number }>(`/market/sector-funds/video?${query.toString()}`);
    videoMessage.value = `已提交渲染任务 #${result.job_id}（${videoSessionLabel.value} 浅色），可在「视频制作 → 视频库」查看`;
  } catch (exc) {
    videoMessage.value = exc instanceof Error ? exc.message : String(exc);
  } finally {
    videoBusy.value = false;
  }
}

onMounted(async () => {
  try {
    await loadBasic();
    await loadAll();
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : String(exc);
  }
});

onBeforeUnmount(stopPlay);
</script>

<style scoped>
.sector-funds-head {
  align-items: flex-end;
}

.sector-fund-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.sector-type-tabs {
  margin-top: 12px;
}

.sector-fund-summary {
  margin-top: 14px;
}

.sector-fund-tables {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 16px;
}

.playback-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
}

.playback-slider {
  flex: 1;
}

.playback-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 50%;
}

.playback-time {
  font-variant-numeric: tabular-nums;
  color: #667085;
  min-width: 52px;
  text-align: right;
}
</style>
