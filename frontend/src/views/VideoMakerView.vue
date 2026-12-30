<template>
  <div class="video-maker page">
    <section class="studio-panel">
      <div class="panel-head">
        <h1>持仓视频</h1>
        <span class="status-badge">{{ statusText }}</span>
      </div>

      <div class="controls">
        <div class="control stock-control">
          <span>股票</span>
          <div class="stock-autocomplete">
            <input v-model="stockSearch" class="stock-search" placeholder="搜索代码/名称" @focus="dropdownOpen = true" @blur="onStockBlur" @keydown.enter="onStockEnter" @keydown.esc="dropdownOpen = false" />
            <div v-if="dropdownOpen && filteredStockOptions.length" class="stock-dropdown">
              <button
                v-for="item in filteredStockOptions"
                :key="item.symbol"
                type="button"
                class="stock-option"
                :class="{ active: item.symbol === selectedSymbol }"
                @mousedown.prevent="onStockPick(item)"
              >
                <span class="stock-option-name">{{ item.name }}</span>
                <span class="stock-option-symbol">{{ item.symbol }}</span>
              </button>
              <div v-if="!filteredStockOptions.length" class="stock-option stock-option-empty">未找到</div>
            </div>
          </div>
        </div>

        <div class="control date-control">
          <span>买入日期</span>
          <div class="date-row">
            <button
              type="button"
              class="date-field"
              :disabled="!bars.length"
              @click="calendarOpen = !calendarOpen"
            >
              <span>{{ buyDate ? formatDateCN(buyDate) : "选择日期" }}</span>
              <span class="date-arrow">▾</span>
            </button>
            <button
              type="button"
              class="since-listing"
              :disabled="!bars.length"
              @click="pickSinceListing"
            >
              上市以来
            </button>
          </div>
          <p v-if="dateHint" class="date-hint">{{ dateHint }}</p>
          <div v-if="calendarOpen && bars.length" class="calendar-pop" @click.stop>
            <div class="calendar-head">
              <button type="button" @click="calendarPrevMonth">‹</button>
              <div class="calendar-title">
                <select :value="calendarCursor.year" @change="onCalendarYearChange">
                  <option v-for="year in calendarYears" :key="year" :value="year">
                    {{ year }}年
                  </option>
                </select>
                <span>{{ calendarCursor.month + 1 }}月</span>
              </div>
              <button type="button" @click="calendarNextMonth">›</button>
            </div>
            <div class="calendar-week">
              <span v-for="week in calendarWeekdays" :key="week">{{ week }}</span>
            </div>
            <div class="calendar-grid">
              <span
                v-for="(cell, index) in calendarCells"
                :key="index"
                class="calendar-cell"
              >
                <button
                  v-if="cell"
                  type="button"
                  :disabled="cell.disabled"
                  :class="{ selected: cell.date === buyDate }"
                  @click="pickCalendarDate(cell.date)"
                >
                  {{ cell.day }}
                </button>
              </span>
            </div>
          </div>
        </div>

        <label class="control">
          <span>初始资金</span>
          <input v-model.number="initialCapital" type="number" min="10000" max="100000000" step="10000" />
        </label>

        <div class="control">
          <span>买入价</span>
          <div class="segmented">
            <button
              type="button"
              :class="{ active: priceMode === 'close' }"
              @click="priceMode = 'close'"
            >
              收盘价
            </button>
            <button
              type="button"
              :class="{ active: priceMode === 'open' }"
              @click="priceMode = 'open'"
            >
              开盘价
            </button>
          </div>
        </div>

        <label class="control">
          <span>视频时长</span>
          <select v-model.number="videoSeconds">
            <option :value="15">15 秒</option>
            <option :value="20">20 秒</option>
            <option :value="30">30 秒</option>
          </select>
        </label>

        <div class="control">
          <span>清晰度</span>
          <div class="segmented three">
            <button
              type="button"
              :class="{ active: videoQuality === '1080' }"
              @click="videoQuality = '1080'"
            >
              1080P
            </button>
            <button
              type="button"
              :class="{ active: videoQuality === '2k' }"
              @click="videoQuality = '2k'"
            >
              2K
            </button>
            <button
              type="button"
              :class="{ active: videoQuality === '4k' }"
              @click="videoQuality = '4k'"
            >
              4K
            </button>
          </div>
        </div>

        <div class="control">
          <span>模板</span>
          <div class="segmented">
            <button
              v-for="item in themeOptions"
              :key="item.value"
              type="button"
              :class="{ active: theme === item.value }"
              @click="theme = item.value"
            >
              {{ item.label }}
            </button>
          </div>
        </div>

        <div class="control timeline-control">
          <span>节奏比例</span>
          <div class="timeline-grid">
            <label>
              <span>开头</span>
              <input type="range" min="2" max="20" step="1" v-model.number="introPct" />
              <b class="phase-value">{{ phaseDisplay.intro }}%</b>
            </label>
            <label>
              <span>曲线</span>
              <input type="range" min="30" max="80" step="1" v-model.number="linePct" />
              <b class="phase-value">{{ phaseDisplay.line }}%</b>
            </label>
            <label>
              <span>统计</span>
              <input type="range" min="10" max="35" step="1" v-model.number="statsPct" />
              <b class="phase-value">{{ phaseDisplay.stats }}%</b>
            </label>
            <label>
              <span>结尾</span>
              <input type="range" min="5" max="30" step="1" v-model.number="endPct" />
              <b class="phase-value">{{ phaseDisplay.end }}%</b>
            </label>
          </div>
          <span class="timeline-hint">开头 {{ phaseDisplay.intro }}% · 曲线 {{ phaseDisplay.line }}% · 统计 {{ phaseDisplay.stats }}% · 结尾 {{ phaseDisplay.end }}% = 100%</span>
        </div>

        <div class="control timeline-control">
          <span>垂直偏移</span>
          <div class="offset-row">
            <input type="range" min="-100" max="200" step="1" v-model.number="contentOffset" />
            <b class="phase-value">{{ contentOffset }}px</b>
          </div>
        </div>
      </div>

      <div class="render-actions">
        <button class="primary" :disabled="!metrics || serverRendering" @click="startServerRender">
          {{ serverRendering ? "服务端生成中" : "生成视频" }}
        </button>
        <button class="secondary" :disabled="!selectedStock || syncing" @click="syncCurrentStock">
          {{ syncing ? "同步中" : "同步最新日线" }}
        </button>
        <button
          class="secondary"
          :disabled="!selectedStock || syncingListingHistory"
          @click="syncListingHistory"
        >
          {{ syncingListingHistory ? "同步中" : "同步上市以来" }}
        </button>
        <button class="secondary" :disabled="!metrics" @click="downloadCover">封面图</button>
        <button class="secondary" :disabled="!metrics" @click="copyCaption">复制文案</button>
        <span v-if="copyStatus" class="copy-status">{{ copyStatus }}</span>
        <span v-if="syncStatus" class="sync-status">{{ syncStatus }}</span>
        <span v-if="serverStatus" class="server-status">{{ serverStatus }}</span>
      </div>

      <div v-if="serverRendering || serverVideoUrl" class="output-box server-output">
        <template v-if="serverRendering">
          <div class="progress-track">
            <div class="progress-fill" :style="{ width: `${serverProgressPercent}%` }"></div>
          </div>
          <span>{{ serverProgressPercent }}%</span>
          <span v-if="serverStatus" class="server-status">{{ serverStatus }}</span>
        </template>
        <template v-else>
          <span class="output-done">服务端视频已生成</span>
          <a class="primary download" :href="serverVideoUrl" :download="serverVideoName">下载视频</a>
        </template>
      </div>

      <section v-if="videoList.length" class="video-list-panel">
        <div class="panel-head">
          <h1>已生成视频</h1>
          <span class="status-badge">{{ videoList.length }} 个</span>
        </div>
        <ul class="video-list">
          <li v-for="item in videoList" :key="item.id">
            <div class="video-item-info">
              <strong>{{ item.stock_name }} {{ item.symbol }}</strong>
              <span>{{ item.buy_date }} · {{ formatFileSize(item.size) }} · {{ formatDateTime(item.finished_at) }}</span>
            </div>
            <div class="video-item-actions">
              <a
                class="secondary"
                :href="`${API_BASE}/video/jobs/${item.id}/download`"
                :download="item.filename"
              >下载</a>
              <button
                class="secondary danger"
                :disabled="deletingId === item.id"
                @click="deleteVideo(item)"
              >
                {{ deletingId === item.id ? "删除中" : "删除" }}
              </button>
            </div>
          </li>
        </ul>
      </section>

      <p v-if="errorMessage" class="error">{{ errorMessage }}</p>
    </section>

    <section class="preview-panel">
      <div class="preview-shell">
        <canvas ref="previewCanvas" width="720" height="1280" class="preview-canvas"></canvas>
      </div>
      <div class="metric-strip" v-if="metrics">
        <div>
          <span>累计收益</span>
          <strong :class="metrics.totalReturnPct >= 0 ? 'up' : 'down'">
            {{ formatSignedPct(metrics.totalReturnPct) }}
          </strong>
        </div>
        <div>
          <span>总资金</span>
          <strong>{{ formatMoney(metrics.currentValue) }}</strong>
        </div>
        <div>
          <span>最大回撤</span>
          <strong class="down">{{ formatSignedPct(metrics.maxDrawdownPct) }}</strong>
        </div>
        <div>
          <span>年化波动</span>
          <strong>{{ formatSignedPct(metrics.volatilityPct) }}</strong>
        </div>
        <div>
          <span>持有</span>
          <strong>{{ metrics.days }} 日</strong>
        </div>
      </div>
    </section>

    <canvas
      ref="recorderCanvas"
      :width="videoWidth"
      :height="videoHeight"
      class="hidden-canvas"
      aria-hidden="true"
    ></canvas>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { apiDelete, apiGet, apiPost, API_BASE, type Daily, type Stock } from "@/lib/api";
import { useRoute } from "vue-router";

type ThemeKey = "dark" | "warm" | "tech";

type HoldPoint = {
  date: string;
  close: number;
  returnPct: number;
};

type HoldMetrics = {
  buyDate: string;
  lastDate: string;
  days: number;
  naturalDays: number;
  buyPrice: number;
  lastPrice: number;
  initialCapital: number;
  currentValue: number;
  totalReturnPct: number;
  annualReturnPct: number;
  maxDrawdownPct: number;
  volatilityPct: number;
  maxGainPct: number;
  maxLossPct: number;
  bestDayPct: number;
  worstDayPct: number;
  points: HoldPoint[];
  stockName: string;
};

type VideoTheme = {
  bgTop: string;
  bgBottom: string;
  panel: string;
  panelSolid: string;
  panelBorder: string;
  text: string;
  muted: string;
  grid: string;
  accent: string;
  up: string;
  down: string;
  line: string;
  glow: string;
};

const THEMES: Record<ThemeKey, VideoTheme> = {
  dark: {
    bgTop: "#07151d",
    bgBottom: "#0c211b",
    panel: "rgba(255,255,255,0.07)",
    panelSolid: "#0d222a",
    panelBorder: "rgba(255,255,255,0.14)",
    text: "#f2f7f4",
    muted: "rgba(242,247,244,0.68)",
    grid: "rgba(255,255,255,0.10)",
    accent: "#ef4444",
    up: "#ef4444",
    down: "#5ee6a2",
    line: "#30d5c8",
    glow: "rgba(48,213,200,0.22)",
  },
  warm: {
    bgTop: "#f8f3ea",
    bgBottom: "#efe7d8",
    panel: "rgba(255,255,255,0.78)",
    panelSolid: "#fffaf1",
    panelBorder: "rgba(51,36,18,0.14)",
    text: "#241c13",
    muted: "#7a6b58",
    grid: "rgba(51,36,18,0.14)",
    accent: "#dc2626",
    up: "#ef4444",
    down: "#15803d",
    line: "#dc2626",
    glow: "rgba(220,38,38,0.16)",
  },
  tech: {
    bgTop: "#071019",
    bgBottom: "#0d1420",
    panel: "rgba(255,255,255,0.07)",
    panelSolid: "#0d1c2b",
    panelBorder: "rgba(255,255,255,0.14)",
    text: "#eaf6ff",
    muted: "#9db2c5",
    grid: "rgba(255,255,255,0.10)",
    accent: "#f87171",
    up: "#ef4444",
    down: "#34d399",
    line: "#38bdf8",
    glow: "rgba(56,189,248,0.20)",
  },
};

const themeOptions: Array<{ value: ThemeKey; label: string }> = [
  { value: "dark", label: "深色" },
  { value: "warm", label: "暖白" },
  { value: "tech", label: "科技" },
];

declare global {
  interface Window {
    __renderVideoFrame?: (frameIndex: number, totalFrames: number) => string;
    __videoRendererReady?: boolean;
  }
}

type ServerJob = {
  id: number;
  status: string;
  progress_done: number;
  progress_total: number;
  progress_message: string | null;
  error_message: string | null;
};

type VideoItem = {
  id: number;
  symbol: string;
  buy_date: string;
  stock_name: string;
  filename: string;
  size: number;
  created_at: string | null;
  finished_at: string | null;
};

const route = useRoute();
const renderMode = route.query.render === "1";

const filteredStockOptions = computed(() => {
  const keyword = stockSearch.value.trim().toLowerCase();
  if (!keyword) return stocks.value.slice(0, 200);
  const filtered = stocks.value.filter(
    (item) =>
      item.name.toLowerCase().includes(keyword) ||
      item.symbol.toLowerCase().includes(keyword),
  );
  const exactName = filtered.find((item) => item.name.toLowerCase() === keyword);
  const exactSymbol = filtered.find((item) => item.symbol.toLowerCase() === keyword);
  const sorted = [...filtered].sort((a, b) => {
    const aName = a.name.toLowerCase() === keyword ? 0 : 1;
    const bName = b.name.toLowerCase() === keyword ? 0 : 1;
    return aName - bName || a.name.localeCompare(b.name);
  });
  return (exactName || exactSymbol ? [exactName || exactSymbol!, ...sorted.filter((item) => item !== exactName && item !== exactSymbol)] : sorted).slice(0, 200);
});

const stocks = ref<Stock[]>([]);
const stockSearch = ref("");
const dropdownOpen = ref(false);
const bars = ref<Daily[]>([]);
const selectedStock = ref<Stock | null>(null);
const selectedSymbol = ref("");
const buyDate = ref("");
const calendarOpen = ref(false);
const calendarCursor = ref({ year: 2020, month: 2 });
const initialCapital = ref(1000000);
const priceMode = ref<"open" | "close">("close");
const videoSeconds = ref(15);
const videoQuality = ref<"1080" | "2k" | "4k">("1080");
const theme = ref<ThemeKey>("dark");
const syncing = ref(false);
const syncingListingHistory = ref(false);
const syncingListingDate = ref(false);
const errorMessage = ref("");
const statusText = ref("等待数据");
const copyStatus = ref("");
const syncStatus = ref("");
const dateHint = ref("");
const serverRendering = ref(false);
const serverStatus = ref("");
const serverProgress = ref(0);
const serverProgressTotal = ref(0);
const serverVideoUrl = ref("");
const serverVideoName = ref("");
const videoList = ref<VideoItem[]>([]);
const deletingId = ref(0);
const introPct = ref(5);
const linePct = ref(75);
const statsPct = ref(10);
const endPct = ref(10);
const contentOffset = ref(0);
const badge = ref("");

const previewCanvas = ref<HTMLCanvasElement | null>(null);
const recorderCanvas = ref<HTMLCanvasElement | null>(null);

let previewRaf = 0;
let previewStart = performance.now();
let sampledSeriesCache: HoldPoint[] = [];
let sampledSeriesKey = "";

const metrics = computed<HoldMetrics | null>(() => {
  if (!selectedStock.value || !bars.value.length || !buyDate.value) return null;
  const startIndex = bars.value.findIndex((item) => item.trade_date === buyDate.value);
  if (startIndex < 0) return null;

  const holdBars = bars.value.slice(startIndex);
  const first = holdBars[0];
  const buyPrice = Number(priceMode.value === "close" ? first.close : first.open);
  if (!buyPrice || !Number.isFinite(buyPrice)) return null;

  const points: HoldPoint[] = [];
  const dailyReturns: number[] = [];
  let peakValue = buyPrice;
  let maxDrawdown = 0;
  let maxGain = 0;
  let maxLoss = 0;
  let bestDay = -Infinity;
  let worstDay = Infinity;

  holdBars.forEach((bar, index) => {
    const close = Number(bar.close);
    const returnPct = (close / buyPrice - 1) * 100;
    peakValue = Math.max(peakValue, close);
    maxDrawdown = Math.min(maxDrawdown, close / peakValue - 1);
    maxGain = Math.max(maxGain, returnPct);
    maxLoss = Math.min(maxLoss, returnPct);
    points.push({ date: bar.trade_date, close, returnPct });

    if (index === 0) return;
    // 单日涨跌幅用后端给的值，避免前端自己拿相邻收盘价推算
    const dailyPct = bar.pct_chg != null ? Number(bar.pct_chg) : 0;
    dailyReturns.push(dailyPct / 100);
    bestDay = Math.max(bestDay, dailyPct);
    worstDay = Math.min(worstDay, dailyPct);
  });

  const lastPrice = Number(holdBars[holdBars.length - 1].close);
  const totalReturnPct = (lastPrice / buyPrice - 1) * 100;
  const days = holdBars.length;
  const naturalDays = Math.max(1, Math.round((Date.parse(points[points.length - 1].date) - Date.parse(points[0].date)) / 86400000));
  const annualReturnPct = days > 1 ? (Math.pow(1 + totalReturnPct / 100, 252 / days) - 1) * 100 : 0;
  const volatilityPct = dailyReturns.length > 1 ? (standardDeviation(dailyReturns) * Math.sqrt(252)) * 100 : 0;

  return {
    buyDate: buyDate.value,
    lastDate: points[points.length - 1].date,
    days,
    naturalDays,
    buyPrice,
    lastPrice,
    initialCapital: initialCapital.value,
    currentValue: initialCapital.value * (1 + totalReturnPct / 100),
    totalReturnPct,
    annualReturnPct,
    maxDrawdownPct: maxDrawdown * 100,
    volatilityPct,
    maxGainPct: maxGain,
    maxLossPct: maxLoss,
    bestDayPct: Number.isFinite(bestDay) ? bestDay : 0,
    worstDayPct: Number.isFinite(worstDay) ? worstDay : 0,
    points,
    stockName: selectedStock.value.name,
  };
});

const calendarWeekdays = ["一", "二", "三", "四", "五", "六", "日"];

const calendarYears = computed(() => {
  const firstYear = Number(bars.value[0]?.trade_date.slice(0, 4) || 2020);
  const lastYear = Number(bars.value[bars.value.length - 1]?.trade_date.slice(0, 4) || 2026);
  const years: number[] = [];
  for (let year = firstYear; year <= lastYear; year += 1) years.push(year);
  return years;
});

const calendarCells = computed<Array<{ day: number; date: string; disabled: boolean } | null>>(() => {
  const { year, month } = calendarCursor.value;
  const firstDay = new Date(year, month, 1);
  const leadingBlanks = (firstDay.getDay() + 6) % 7;
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const firstDate = bars.value[0]?.trade_date ?? "";
  const lastDate = bars.value[bars.value.length - 1]?.trade_date ?? "";
  const cells: Array<{ day: number; date: string; disabled: boolean } | null> = [];

  for (let index = 0; index < leadingBlanks; index += 1) cells.push(null);
  for (let day = 1; day <= daysInMonth; day += 1) {
    const date = `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
    cells.push({
      day,
      date,
      disabled: date < firstDate || date > lastDate,
    });
  }
  return cells;
});

const videoWidth = computed(() => (videoQuality.value === "4k" ? 2160 : videoQuality.value === "2k" ? 1440 : 1080));
const videoHeight = computed(() => Math.round((videoWidth.value * 16) / 9));

const serverProgressPercent = computed(() => {
  if (!serverProgressTotal.value) return 0;
  return Math.min(100, Math.round((serverProgress.value / serverProgressTotal.value) * 100));
});

const phaseTimeline = computed(() => {
  const total = Math.max(1, introPct.value + linePct.value + statsPct.value + endPct.value);
  const introEnd = introPct.value / total;
  const lineEnd = introEnd + linePct.value / total;
  const statsEnd = lineEnd + statsPct.value / total;
  const endEnd = Math.min(1, statsEnd + endPct.value / total);
  return {
    introEnd,
    lineStart: introEnd,
    lineEnd,
    statsStart: lineEnd,
    statsEnd,
    endStart: statsEnd,
    endEnd,
  };
});

const phaseDisplay = computed(() => {
  const total = Math.max(1, introPct.value + linePct.value + statsPct.value + endPct.value);
  const values = [
    introPct.value / total * 100,
    linePct.value / total * 100,
    statsPct.value / total * 100,
    endPct.value / total * 100,
  ];
  const rounded = values.map((value) => Math.round(value));
  let diff = 100 - rounded.reduce((sum, value) => sum + value, 0);
  if (diff !== 0) {
    const index = values.indexOf(Math.max(...values));
    rounded[index] += diff;
  }
  return {
    intro: rounded[0],
    line: rounded[1],
    stats: rounded[2],
    end: rounded[3],
  };
});

onMounted(async () => {
  try {
    stocks.value = await apiGet<Stock[]>("/stocks");
    statusText.value = `${stocks.value.length} 只标的`;
    const preferred = stocks.value.find((item) => item.symbol === "600519.SH") ?? stocks.value[0];
    const requestedSymbol = String(route.query.symbol || "");
    const initial = stocks.value.find((item) => item.symbol === requestedSymbol) ?? preferred;
    if (initial) await selectStock(initial);
    loadVideos();
    if (renderMode) {
      applyRenderQuery();
      await nextTick();
      window.__renderVideoFrame = (frameIndex: number, totalFrames: number) => {
        const canvas = recorderCanvas.value;
        const ctx = canvas?.getContext("2d");
        const currentMetrics = metrics.value;
        if (!canvas || !ctx || !currentMetrics) return "";
        const progressValue = Math.max(0, Math.min(1, frameIndex / Math.max(1, totalFrames - 1)));
        renderScene(ctx, canvas.width, canvas.height, progressValue, currentMetrics, theme.value);
        return canvas.toDataURL("image/png");
      };
      window.__videoRendererReady = true;
      return;
    }
  } catch (error) {
    errorMessage.value = errorMessageText(error);
    statusText.value = "数据服务未连接";
    if (renderMode) {
      window.__renderVideoFrame = () => "";
      window.__videoRendererReady = true;
      return;
    }
  }
  startPreviewLoop();
});

onBeforeUnmount(() => {
  stopPreviewLoop();
  delete window.__renderVideoFrame;
  delete window.__videoRendererReady;
});

watch([metrics, theme, videoSeconds, videoQuality], () => {
  if (!renderMode) startPreviewLoop();
});

watch(stockSearch, () => {
  const matches = filteredStockOptions.value;
  if (matches.length === 1 && matches[0].symbol !== selectedSymbol.value) {
    selectedSymbol.value = matches[0].symbol;
    void selectStock(matches[0]);
  }
});

function standardDeviation(values: number[]) {
  if (values.length < 2) return 0;
  const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
  const variance = values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1);
  return Math.sqrt(variance);
}

async function selectStock(stock: Stock) {
  selectedStock.value = stock;
  selectedSymbol.value = stock.symbol;
  bars.value = [];
  buyDate.value = "";
  errorMessage.value = "";
  copyStatus.value = "";
  dateHint.value = "";

  try {
    const rows = await apiGet<Daily[]>(`/stocks/${stock.symbol}/bars?period=1d&limit=12000`);
    if (!rows.length) {
      statusText.value = "暂无日线数据";
      return;
    }
    bars.value = rows;
    const fallback = rows.find((item) => item.trade_date >= "2020-03-02")?.trade_date
      ?? rows[Math.max(0, rows.length - 751)]?.trade_date
      ?? rows[0].trade_date;
    buyDate.value = fallback;
    syncCalendarCursor(fallback);
    statusText.value = `本地日线库 ${rows.length} 条 · 最新 ${rows[rows.length - 1].trade_date}`;
  } catch (error) {
    errorMessage.value = errorMessageText(error);
    statusText.value = "行情加载失败";
  }
}

function onStockPick(stock: Stock) {
  stockSearch.value = "";
  dropdownOpen.value = false;
  void selectStock(stock);
}

function onStockEnter() {
  const first = filteredStockOptions.value[0];
  if (first) {
    stockSearch.value = "";
    dropdownOpen.value = false;
    void selectStock(first);
  }
}

function onStockBlur() {
  setTimeout(() => {
    dropdownOpen.value = false;
  }, 150);
}

async function syncCurrentStock() {
  if (!selectedStock.value || syncing.value) return;
  syncing.value = true;
  syncStatus.value = "同步中";
  errorMessage.value = "";
  try {
    await apiPost(`/stocks/${selectedStock.value.symbol}/sync?period=1d`);
    await selectStock(selectedStock.value);
    syncStatus.value = "已更新";
  } catch (error) {
    errorMessage.value = errorMessageText(error);
    syncStatus.value = "同步失败";
  } finally {
    syncing.value = false;
    setTimeout(() => {
      syncStatus.value = "";
    }, 2200);
  }
}

async function syncListingHistory() {
  if (!selectedStock.value || syncingListingHistory.value) return;
  syncingListingHistory.value = true;
  syncStatus.value = "同步上市历史中";
  errorMessage.value = "";
  try {
    await apiPost(`/stocks/${selectedStock.value.symbol}/sync-listing-history`);
    const updatedStock = await apiGet<Stock>(`/stocks/${selectedStock.value.symbol}`);
    await selectStock(updatedStock);
    const first = bars.value[0];
    if (first) {
      buyDate.value = first.trade_date;
      syncCalendarCursor(first.trade_date);
      dateHint.value = "";
    }
    syncStatus.value = "上市历史已同步";
  } catch (error) {
    errorMessage.value = errorMessageText(error);
    syncStatus.value = "同步失败";
  } finally {
    syncingListingHistory.value = false;
    setTimeout(() => {
      syncStatus.value = "";
    }, 2600);
  }
}

function applyRenderQuery() {
  const query = route.query;
  if (typeof query.buy_date === "string" && bars.value.some((item) => item.trade_date === query.buy_date)) {
    buyDate.value = query.buy_date;
    syncCalendarCursor(query.buy_date);
  }
  if (typeof query.initial_capital === "string") {
    const capital = Number(query.initial_capital);
    if (Number.isFinite(capital)) initialCapital.value = capital;
  }
  if (query.price_mode === "open") priceMode.value = "open";
  if (typeof query.video_seconds === "string") {
    const seconds = Number(query.video_seconds);
    if (Number.isFinite(seconds)) videoSeconds.value = Math.max(5, Math.min(120, seconds));
  }
  if (typeof query.quality === "string" && ["1080", "2k", "4k"].includes(query.quality)) {
    videoQuality.value = query.quality as "1080" | "2k" | "4k";
  }
  if (typeof query.theme === "string" && query.theme in THEMES) {
    theme.value = query.theme as ThemeKey;
  }
  if (typeof query.intro_pct === "string") {
    const value = Number(query.intro_pct);
    if (Number.isFinite(value)) introPct.value = clamp(value, 2, 20);
  }
  if (typeof query.line_pct === "string") {
    const value = Number(query.line_pct);
    if (Number.isFinite(value)) linePct.value = clamp(value, 30, 80);
  }
  if (typeof query.stats_pct === "string") {
    const value = Number(query.stats_pct);
    if (Number.isFinite(value)) statsPct.value = clamp(value, 10, 35);
  }
  if (typeof query.end_pct === "string") {
    const value = Number(query.end_pct);
    if (Number.isFinite(value)) endPct.value = clamp(value, 5, 30);
  }
  if (typeof query.badge === "string") {
    badge.value = query.badge.slice(0, 12);
  }
  if (typeof query.content_offset === "string") {
    const value = Number(query.content_offset);
    if (Number.isFinite(value)) contentOffset.value = clamp(value, -100, 200);
  }
}

async function startServerRender() {
  if (!selectedStock.value || !buyDate.value || serverRendering.value) return;
  serverRendering.value = true;
  serverStatus.value = "提交服务端任务";
  serverProgress.value = 0;
  serverProgressTotal.value = 0;
  serverVideoUrl.value = "";
  serverVideoName.value = "";
  errorMessage.value = "";
  try {
    const job = await apiPost<ServerJob>("/video/jobs", {
      symbol: selectedStock.value.symbol,
      buy_date: buyDate.value,
      initial_capital: initialCapital.value,
      price_mode: priceMode.value,
      video_seconds: videoSeconds.value,
      quality: videoQuality.value,
      theme: theme.value,
      intro_pct: introPct.value,
      line_pct: linePct.value,
      stats_pct: statsPct.value,
      end_pct: endPct.value,
      content_offset: contentOffset.value,
    });
    serverStatus.value = `任务已提交 #${job.id}`;
    const result = await pollServerJob(job.id);
    if (result.status === "succeeded") {
      serverStatus.value = "服务端视频已生成";
      const safeStockName = (selectedStock.value.name || selectedStock.value.symbol).replace(/[\\/:*?"<>|]/g, "_");
      serverVideoUrl.value = `${API_BASE}/video/jobs/${job.id}/download`;
      serverVideoName.value = `${safeStockName}_${selectedStock.value.symbol}_${buyDate.value}.mp4`;
      // 桌面/安卓：自动触发下载；iOS/微信被拦截时可用下方手动下载按钮
      const anchor = document.createElement("a");
      anchor.href = serverVideoUrl.value;
      anchor.download = serverVideoName.value;
      anchor.click();
      loadVideos();
    } else {
      serverStatus.value = result.error_message ? `失败: ${result.error_message}` : "服务端渲染失败";
    }
  } catch (error) {
    errorMessage.value = errorMessageText(error);
    serverStatus.value = "服务端渲染失败";
  } finally {
    serverRendering.value = false;
  }
}

async function pollServerJob(jobId: number): Promise<ServerJob> {
  const attempts = 240;
  for (let index = 0; index < attempts; index += 1) {
    await new Promise((resolve) => setTimeout(resolve, 1500));
    const job = await apiGet<ServerJob>(`/jobs/${jobId}`);
    serverProgress.value = job.progress_done;
    serverProgressTotal.value = job.progress_total;
    if (job.progress_message) serverStatus.value = job.progress_message;
    if (["succeeded", "failed", "canceled"].includes(job.status)) return job;
  }
  throw new Error("服务端渲染超时");
}

async function loadVideos() {
  try {
    videoList.value = await apiGet<VideoItem[]>("/video/jobs");
  } catch {
    videoList.value = [];
  }
}

async function deleteVideo(item: VideoItem) {
  if (deletingId.value) return;
  if (!window.confirm(`删除 ${item.stock_name} ${item.symbol} 的视频？`)) return;
  deletingId.value = item.id;
  try {
    await apiDelete(`/video/jobs/${item.id}`);
    videoList.value = videoList.value.filter((entry) => entry.id !== item.id);
  } catch (error) {
    errorMessage.value = errorMessageText(error);
  } finally {
    deletingId.value = 0;
  }
}

function formatFileSize(bytes: number) {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${bytes} B`;
}

function formatDateTime(iso: string | null) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

async function syncListingDate() {
  if (!selectedStock.value || syncingListingDate.value) return;
  syncingListingDate.value = true;
  syncStatus.value = "正在获取上市日";
  dateHint.value = "";
  errorMessage.value = "";
  try {
    const result = await apiPost<{ symbol: string; list_date: string | null }>(
      `/stocks/${selectedStock.value.symbol}/sync-listing-date`,
    );
    if (result.list_date && selectedStock.value) {
      selectedStock.value = { ...selectedStock.value, list_date: result.list_date };
      const firstDate = bars.value[0]?.trade_date;
      if (firstDate && firstDate > result.list_date) {
        dateHint.value = `本地数据从 ${firstDate} 开始，未覆盖上市日 ${result.list_date}，需要先获取上市历史`;
      } else {
        dateHint.value = "";
      }
      syncStatus.value = `上市日 ${result.list_date}`;
    }
  } catch (error) {
    errorMessage.value = errorMessageText(error);
    syncStatus.value = "获取上市日失败";
  } finally {
    syncingListingDate.value = false;
    setTimeout(() => {
      syncStatus.value = "";
    }, 2600);
  }
}

function syncCalendarCursor(dateValue: string) {
  const [year, month] = dateValue.split("-");
  calendarCursor.value = { year: Number(year), month: Number(month) - 1 };
}

function onCalendarYearChange(event: Event) {
  const year = Number((event.target as HTMLSelectElement).value);
  calendarCursor.value = { year, month: calendarCursor.value.month };
}

function calendarPrevMonth() {
  const previous = new Date(calendarCursor.value.year, calendarCursor.value.month - 1, 1);
  calendarCursor.value = { year: previous.getFullYear(), month: previous.getMonth() };
}

function calendarNextMonth() {
  const next = new Date(calendarCursor.value.year, calendarCursor.value.month + 1, 1);
  calendarCursor.value = { year: next.getFullYear(), month: next.getMonth() };
}

function pickCalendarDate(dateValue: string) {
  const next = bars.value.find((item) => item.trade_date >= dateValue)
    ?? bars.value[bars.value.length - 1];
  if (next) {
    buyDate.value = next.trade_date;
    syncCalendarCursor(next.trade_date);
  }
  calendarOpen.value = false;
}

async function pickSinceListing() {
  const first = bars.value[0];
  if (!first) return;

  let listDate = selectedStock.value?.list_date;
  if (!listDate) {
    await syncListingHistory();
    listDate = selectedStock.value?.list_date;
  }
  if (!listDate) return;

  if (first.trade_date <= listDate) {
    const actual = bars.value.find((item) => item.trade_date >= listDate) ?? first;
    buyDate.value = actual.trade_date;
    syncCalendarCursor(actual.trade_date);
    dateHint.value = "";
  } else {
    dateHint.value = `本地数据从 ${first.trade_date} 开始，未覆盖上市日 ${listDate}，需要先获取上市历史`;
  }
  calendarOpen.value = false;
}

function startPreviewLoop() {
  stopPreviewLoop();
  previewStart = performance.now();
  const loop = (now: number) => {
    const canvas = previewCanvas.value;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const elapsed = (now - previewStart) / 1000;
    const duration = videoSeconds.value || 15;
    const p = (elapsed % duration) / duration;
    renderScene(ctx, canvas.width, canvas.height, p, metrics.value, theme.value);
    previewRaf = requestAnimationFrame(loop);
  };
  previewRaf = requestAnimationFrame(loop);
}

function stopPreviewLoop() {
  if (previewRaf) cancelAnimationFrame(previewRaf);
  previewRaf = 0;
}

function downloadCover() {
  const canvas = recorderCanvas.value;
  const ctx = canvas?.getContext("2d");
  const currentMetrics = metrics.value;
  if (!canvas || !ctx || !currentMetrics) return;
  renderScene(ctx, canvas.width, canvas.height, 1, currentMetrics, theme.value);
  canvas.toBlob((blob) => {
    if (!blob || !selectedStock.value) return;
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `持有收益封面_${selectedStock.value.symbol}_${buyDate.value}.jpg`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, "image/jpeg", 0.92);
}

async function copyCaption() {
  const currentMetrics = metrics.value;
  if (!currentMetrics || !selectedStock.value) return;
  const holdUntil = formatCurrentYearMonthCN();
  const caption = [
    `假如${formatYearMonthCN(currentMetrics.buyDate)}买入${formatCapitalShort(currentMetrics.initialCapital)} ${selectedStock.value.name}，一直持有到${holdUntil}：`,
    `累计收益 ${formatSignedPct(currentMetrics.totalReturnPct)}`,
    `年化收益 ${formatSignedPct(currentMetrics.annualReturnPct)}`,
    `最大回撤 ${formatSignedPct(currentMetrics.maxDrawdownPct)}`,
    `年化波动 ${formatSignedPct(currentMetrics.volatilityPct)}`,
    `${formatDateCN(currentMetrics.buyDate)} - ${formatDateCN(currentMetrics.lastDate)}`,
    "#长期持有 #收益曲线 #A股 #投资",
  ].join("\n");

  let ok = false;
  // Clipboard API 仅在 https/localhost 下可用；http 环境走传统复制
  if (window.isSecureContext && navigator.clipboard) {
    try {
      await navigator.clipboard.writeText(caption);
      ok = true;
    } catch {
      ok = false;
    }
  }
  if (!ok) ok = copyTextLegacy(caption);

  copyStatus.value = ok ? "已复制" : "复制失败";
  setTimeout(() => {
    copyStatus.value = "";
  }, 1800);
}

function copyTextLegacy(text: string) {
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.top = "-1000px";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  document.body.removeChild(textarea);
  return ok;
}

const backgroundLayerCache = new Map<string, HTMLCanvasElement>();
const starFieldCache: Array<{
  x: number;
  y: number;
  radius: number;
  speed: number;
  phase: number;
  color: string;
  glow: boolean;
}> = [];

function getStarField() {
  if (starFieldCache.length) return starFieldCache;
  const colors = ["#ffffff", "#d8f4ff", "#ffeac2", "#cfe7ff", "#b5e6ff"];
  for (let index = 0; index < 150; index += 1) {
    const glow = index % 13 === 0;
    starFieldCache.push({
      x: hashValue(index * 2 + 1) * 1080,
      y: hashValue(index * 2 + 2) * 1920,
      radius: glow ? 1.8 + hashValue(index * 3 + 3) * 1.6 : 0.6 + hashValue(index * 3 + 3) * 1.4,
      speed: 0.6 + hashValue(index * 4 + 4) * 2.2,
      phase: hashValue(index * 5 + 5) * Math.PI * 2,
      color: colors[index % colors.length],
      glow,
    });
  }
  return starFieldCache;
}

function getBackgroundLayer(themeKey: ThemeKey, width: number, height: number) {
  const key = `${themeKey}:${width}:${height}`;
  const cached = backgroundLayerCache.get(key);
  if (cached) return cached;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    const theme = THEMES[themeKey];
    const gradient = ctx.createLinearGradient(0, 0, 0, height);
    gradient.addColorStop(0, theme.bgTop);
    gradient.addColorStop(1, theme.bgBottom);
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, width, height);
  }
  backgroundLayerCache.set(key, canvas);
  return canvas;
}

function drawBackground(ctx: CanvasRenderingContext2D, themeKey: ThemeKey, width: number, height: number) {
  ctx.drawImage(getBackgroundLayer(themeKey, width, height), 0, 0, 1080, 1920);
}

function drawGlow(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  radius: number,
  color: string,
  alpha: number,
) {
  const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius);
  gradient.addColorStop(0, returnColorWithAlpha(color, alpha));
  gradient.addColorStop(1, returnColorWithAlpha(color, 0));
  ctx.fillStyle = gradient;
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fill();
}

function renderScene(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  progressValue: number,
  currentMetrics: HoldMetrics | null,
  themeKey: ThemeKey,
) {
  ctx.save();
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.scale(width / 1080, height / 1920);
  drawVideoFrame(ctx, progressValue, currentMetrics, THEMES[themeKey], themeKey, width, height);
  ctx.restore();
}

function drawVideoFrame(
  ctx: CanvasRenderingContext2D,
  p: number,
  currentMetrics: HoldMetrics | null,
  theme: VideoTheme,
  themeKey: ThemeKey,
  width: number,
  height: number,
) {
  drawBackground(ctx, themeKey, width, height);
  drawStarfield(ctx, theme, p);

  if (!currentMetrics) {
    ctx.fillStyle = theme.text;
    ctx.font = '700 44px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText("等待行情数据", 80, 300);
    return;
  }

  const timeline = phaseTimeline.value;
  const intro = easeOutCubic(phase(p, 0, timeline.introEnd));
  const lineProgress = phase(p, timeline.lineStart, timeline.lineEnd);
  const statsProgress = easeOutCubic(phase(p, timeline.statsStart, timeline.statsEnd));
  const endProgress = easeInOutCubic(phase(p, timeline.endStart, timeline.endEnd));
  const returnColor = currentMetrics.totalReturnPct >= 0 ? theme.up : theme.down;

  ctx.save();
  ctx.globalAlpha = intro;
  ctx.translate(0, 170 + contentOffset.value);
  drawHeader(ctx, currentMetrics, theme);
  drawChart(ctx, currentMetrics, theme, lineProgress, returnColor, p);
  drawStats(ctx, currentMetrics, theme, statsProgress);
  ctx.restore();

  drawFooter(ctx, theme);

  if (endProgress > 0) drawEndCard(ctx, currentMetrics, theme, endProgress);
}

function drawStarfield(ctx: CanvasRenderingContext2D, theme: VideoTheme, p: number) {
  const isNight = theme.bgTop === "#07151d" || theme.bgTop === "#071019";
  if (!isNight) return;

  const stars = getStarField();
  for (const star of stars) {
    const twinkle = 0.5 + 0.5 * Math.sin(p * Math.PI * 2 * star.speed + star.phase);
    ctx.globalAlpha = 0.25 + 0.7 * twinkle;
    ctx.fillStyle = star.color;
    ctx.beginPath();
    ctx.arc(star.x, star.y, star.radius, 0, Math.PI * 2);
    ctx.fill();

    if (star.glow && twinkle > 0.55) {
      const cross = 4 + star.radius * 3;
      const crossAlpha = 0.18 + 0.35 * twinkle;
      ctx.globalAlpha = crossAlpha;
      ctx.strokeStyle = star.color;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(star.x - cross, star.y);
      ctx.lineTo(star.x + cross, star.y);
      ctx.moveTo(star.x, star.y - cross);
      ctx.lineTo(star.x, star.y + cross);
      ctx.stroke();
    }
  }
  ctx.globalAlpha = 1;
}

function drawHeader(ctx: CanvasRenderingContext2D, metrics: HoldMetrics, theme: VideoTheme) {
  ctx.fillStyle = theme.accent;
  ctx.globalAlpha = 0.16;
  ctx.beginPath();
  ctx.arc(84, 128, 56, 0, Math.PI * 2);
  ctx.fill();
  ctx.globalAlpha = 1;

  const title = `假如${formatYearMonthCN(metrics.buyDate)}买入${formatCapitalShort(metrics.initialCapital)} ${metrics.stockName}`;
  const titleSize = title.length > 18 ? 48 : title.length > 12 ? 58 : 68;
  ctx.fillStyle = theme.text;
  ctx.font = `800 ${titleSize}px "Microsoft YaHei", Arial, sans-serif`;
  const titleLines = wrapText(ctx, title, 900);
  titleLines.forEach((line, index) => {
    ctx.fillText(line, 80, 178 + index * (titleSize + 12));
  });

  ctx.fillStyle = theme.text;
  ctx.font = '700 44px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`一直持有到${formatCurrentYearMonthCN()}，会怎样？`, 82, 294);

  // 右上角标签，例如「创月新高」，给自媒体当标题钩子
  if (badge.value) {
    const label = badge.value;
    ctx.font = '800 34px "Microsoft YaHei", Arial, sans-serif';
    const textWidth = ctx.measureText(label).width;
    const padX = 20;
    const boxWidth = textWidth + padX * 2;
    const boxHeight = 56;
    const boxX = 1000 - boxWidth;
    const boxY = 96;
    ctx.fillStyle = theme.accent;
    ctx.globalAlpha = 0.22;
    roundedPath(ctx, boxX, boxY, boxWidth, boxHeight, 28);
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.fillStyle = theme.text;
    ctx.fillText(label, boxX + padX, boxY + 40);
  }
}

function getSampledPoints(metrics: HoldMetrics) {
  const key = `${metrics.buyDate}|${metrics.lastDate}|${metrics.points.length}`;
  if (key !== sampledSeriesKey) {
    sampledSeriesCache = downsample(metrics.points, 800);
    sampledSeriesKey = key;
  }
  return sampledSeriesCache;
}

function drawChart(
  ctx: CanvasRenderingContext2D,
  metrics: HoldMetrics,
  theme: VideoTheme,
  lineProgress: number,
  returnColor: string,
  timeProgress: number,
) {
  const left = 80;
  const right = 1000;
  const top = 384;
  const bottom = 1144;
  const width = right - left;
  const height = bottom - top;

  ctx.fillStyle = theme.panel;
  roundedPath(ctx, left - 16, top - 58, width + 32, height + 82, 28);
  ctx.fill();
  ctx.strokeStyle = theme.panelBorder;
  ctx.lineWidth = 2;
  ctx.stroke();

  ctx.fillStyle = theme.muted;
  ctx.font = '600 28px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("累计收益曲线", left, top - 18);

  const points = getSampledPoints(metrics);
  const currentIndex = Math.min(
    points.length - 1,
    Math.max(0, Math.floor((points.length - 1) * lineProgress)),
  );
  const timeline = phaseTimeline.value;
  const lineStart = timeline.lineStart;
  const lineEnd = timeline.lineEnd;
  const zoomK = easeInOutCubic(phase(timeProgress, lineStart + (lineEnd - lineStart) * 0.25, lineEnd));
  const baseWindow = Math.min(120, points.length);
  const windowSize = Math.max(2, Math.round(baseWindow + (points.length - baseWindow) * zoomK));
  const fillK = easeOutCubic(phase(timeProgress, lineStart, lineStart + (lineEnd - lineStart) * 0.6));
  const windowStart = Math.max(0, currentIndex - windowSize + 1);
  const windowEnd = currentIndex;
  const windowPoints = points.slice(windowStart, windowEnd + 1);
  const headX = left + width * (0.66 + 0.34 * zoomK);
  const currentHead = left + (headX - left) * fillK;
  const windowXOf = (index: number) =>
    left + (index / Math.max(1, windowPoints.length - 1)) * (currentHead - left);
  const axisXOf = (index: number) => left + (index / Math.max(1, windowPoints.length - 1)) * width;
  const dateTicks = buildMonthlyTicks(windowPoints, windowPoints, Math.max(4, Math.floor(width / 180)));
  const rawMin = Math.min(0, ...windowPoints.map((point) => point.returnPct));
  const rawMax = Math.max(0, ...windowPoints.map((point) => point.returnPct));
  const pad = Math.max((rawMax - rawMin) * 0.08, Math.max(Math.abs(rawMax), Math.abs(rawMin)) * 0.03, 1);
  const min = rawMin - pad;
  const max = rawMax + pad;
  const ticks = niceTicks(min, max, 5);

  ctx.save();
  ctx.beginPath();
  roundedPath(ctx, left - 16, top - 58, width + 32, height + 82, 28);
  ctx.clip();

  ctx.strokeStyle = theme.grid;
  ctx.lineWidth = 2;
  ctx.setLineDash([10, 12]);
  for (const tick of ticks) {
    const y = top + height - ((tick - min) / (max - min)) * height;
    ctx.beginPath();
    ctx.moveTo(left - 20, y);
    ctx.lineTo(right + 8, y);
    ctx.stroke();
  }
  ctx.setLineDash([]);

  const yOf = (value: number) => top + height - ((value - min) / (max - min)) * height;
  const zeroY = yOf(0);
  ctx.strokeStyle = theme.accent;
  ctx.lineWidth = 3;
  ctx.setLineDash([16, 12]);
  ctx.beginPath();
  ctx.moveTo(left - 20, zeroY);
  ctx.lineTo(right + 8, zeroY);
  ctx.stroke();
  ctx.setLineDash([]);

  if (lineProgress > 0.01 && windowPoints.length > 1) {
    const gradient = ctx.createLinearGradient(0, top, 0, bottom);
    gradient.addColorStop(0, returnColorWithAlpha(returnColor, 0.28));
    gradient.addColorStop(1, returnColorWithAlpha(returnColor, 0.01));

    ctx.beginPath();
    windowPoints.forEach((point, index) => {
      const x = windowXOf(index);
      const y = yOf(point.returnPct);
      if (index === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    const lastVisibleIndex = windowPoints.length - 1;
    ctx.lineTo(windowXOf(lastVisibleIndex), bottom);
    ctx.lineTo(windowXOf(0), bottom);
    ctx.closePath();
    ctx.fillStyle = gradient;
    ctx.fill();

    ctx.lineWidth = 3;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    let pathColor = "";
    let pathStarted = false;
    for (let index = 1; index < windowPoints.length; index += 1) {
      const previous = windowPoints[index - 1];
      const point = windowPoints[index];
      const color = point.returnPct >= 0 ? theme.up : theme.down;
      const x = windowXOf(index);
      const y = yOf(point.returnPct);
      if (!pathStarted) {
        ctx.beginPath();
        ctx.moveTo(windowXOf(index - 1), yOf(previous.returnPct));
        pathColor = color;
        pathStarted = true;
      } else if (color !== pathColor) {
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(windowXOf(index - 1), yOf(previous.returnPct));
        pathColor = color;
      }
      ctx.strokeStyle = color;
      ctx.lineTo(x, y);
    }
    if (pathStarted) ctx.stroke();

    const currentPoint = points[currentIndex];
    const currentX = windowXOf(windowPoints.length - 1);
    const currentY = yOf(currentPoint.returnPct);
    const currentValue = metrics.initialCapital * (1 + currentPoint.returnPct / 100);
    const currentColor = currentPoint.returnPct >= 0 ? theme.up : theme.down;

    const tailGradient = ctx.createLinearGradient(currentX - 52, currentY, currentX, currentY);
    tailGradient.addColorStop(0, returnColorWithAlpha(currentColor, 0));
    tailGradient.addColorStop(1, returnColorWithAlpha(currentColor, 0.6));
    ctx.strokeStyle = tailGradient;
    ctx.lineWidth = 6;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(currentX - 52, currentY);
    ctx.lineTo(currentX - 10, currentY);
    ctx.stroke();

    drawGlow(ctx, currentX, currentY, 46, currentColor, 0.55);
    ctx.fillStyle = currentColor;
    ctx.beginPath();
    ctx.arc(currentX, currentY, 20, 0, Math.PI * 2);
    ctx.fill();

    drawGlow(ctx, currentX, currentY, 18, currentColor, 0.35);
    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.arc(currentX, currentY, 9, 0, Math.PI * 2);
    ctx.fill();

    ctx.strokeStyle = returnColorWithAlpha(currentColor, 0.55);
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.arc(currentX, currentY, 26, 0, Math.PI * 2);
    ctx.stroke();

    const readoutW = 330;
    const readoutH = 104;
    const readoutGapX = 40;
    const readoutGapY = 58;

    let readoutX = currentX + readoutGapX;
    if (readoutX + readoutW > right - 8) readoutX = right - 8 - readoutW;
    readoutX = Math.max(left + 8, readoutX);

    const readoutCoversHead = currentX > readoutX - 12 && currentX < readoutX + readoutW + 12;
    let readoutY: number;
    if (readoutCoversHead) {
      const aboveDot = currentY - readoutH - readoutGapY;
      readoutY = aboveDot >= top + 8 ? aboveDot : currentY + readoutGapY;
    } else {
      readoutY = currentY - readoutH / 2;
    }
    readoutY = Math.max(top + 8, Math.min(readoutY, bottom - readoutH - 8));

    const readoutAnchorX = currentX < readoutX ? readoutX : readoutX + readoutW;
    const readoutAnchorY = Math.max(
      readoutY + 18,
      Math.min(currentY, readoutY + readoutH - 18),
    );
    ctx.strokeStyle = returnColorWithAlpha(currentColor, 0.35);
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(currentX, currentY);
    ctx.lineTo(readoutAnchorX, readoutAnchorY);
    ctx.stroke();

    ctx.save();
    ctx.translate(readoutX, readoutY);
    ctx.fillStyle = theme.panelSolid;
    roundedPath(ctx, 0, 0, readoutW, readoutH, 20);
    ctx.fill();
    ctx.strokeStyle = theme.panelBorder;
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = theme.muted;
    ctx.font = '600 26px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "left";
    ctx.fillText("当前收益", 20, 40);
    ctx.fillText("总资金", 20, 82);

    const readoutRight = readoutW - 20;
    const labelWidth = Math.max(
      ctx.measureText("当前收益").width,
      ctx.measureText("总资金").width,
    );
    const valueMaxWidth = readoutW - 20 - labelWidth - 28;

    const pctText = formatSignedPct(currentPoint.returnPct);
    const pctSize = fitFontSize(ctx, pctText, 34, valueMaxWidth, '800 "Microsoft YaHei", Arial, sans-serif');
    ctx.textAlign = "right";
    ctx.fillStyle = currentColor;
    ctx.font = `${pctSize} ${'800 "Microsoft YaHei", Arial, sans-serif'}`;
    ctx.fillText(pctText, readoutRight, 42);

    const moneyText = `¥${formatMoney(currentValue)}`;
    const moneySize = fitFontSize(ctx, moneyText, 34, valueMaxWidth, '800 "Microsoft YaHei", Arial, sans-serif');
    ctx.fillStyle = theme.text;
    ctx.font = `${moneySize} ${'800 "Microsoft YaHei", Arial, sans-serif'}`;
    ctx.fillText(moneyText, readoutRight, 84);
    ctx.restore();
    ctx.textAlign = "left";

    if (lineProgress > 0.94) {
      ctx.fillStyle = theme.text;
      ctx.font = '700 28px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText("现在", currentX - 92, currentY + 10);
    }

    if (windowStart === 0) {
      const first = windowPoints[0];
      const firstX = windowXOf(0);
      const firstY = yOf(first.returnPct);
      ctx.fillStyle = theme.accent;
      ctx.beginPath();
      ctx.arc(firstX, firstY, 12, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = theme.text;
      ctx.font = '700 28px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText("买入", firstX - 28, firstY + 52);
    }
  }

  ctx.restore();

  ctx.fillStyle = theme.muted;
  ctx.font = '600 28px "Microsoft YaHei", Arial, sans-serif';
  for (const tick of ticks) {
    const y = top + height - ((tick - min) / (max - min)) * height;
    ctx.fillText(formatTick(tick), left - 74, y + 10);
  }

  ctx.strokeStyle = theme.grid;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(left, bottom + 16);
  ctx.lineTo(right, bottom + 16);
  ctx.stroke();

  ctx.fillStyle = theme.text;
  ctx.font = '600 26px "Microsoft YaHei", Arial, sans-serif';
  for (const tick of dateTicks) {
    let index = windowPoints.findIndex((point) => point.date >= tick.date);
    if (index < 0) index = windowPoints.length - 1;
    const x = axisXOf(index);
    ctx.strokeStyle = theme.grid;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(x, bottom + 12);
    ctx.lineTo(x, bottom + 20);
    ctx.stroke();
    ctx.textAlign = x < 110 ? "left" : x > right - 110 ? "right" : "center";
    ctx.fillText(tick.label, x, bottom + 46);
  }
  ctx.textAlign = "left";
}

function drawStats(
  ctx: CanvasRenderingContext2D,
  metrics: HoldMetrics,
  theme: VideoTheme,
  statsProgress: number,
) {
  const cards = [
    {
      label: "累计收益",
      value: formatSignedPct(metrics.totalReturnPct),
      sub: `${formatMoney(metrics.currentValue)} / ${formatMoney(metrics.initialCapital)}`,
      color: metrics.totalReturnPct >= 0 ? theme.up : theme.down,
    },
    {
      label: "年化收益",
      value: formatSignedPct(metrics.annualReturnPct),
      sub: `持有 ${metrics.days} 个交易日`,
      color: metrics.annualReturnPct >= 0 ? theme.up : theme.down,
    },
    {
      label: "最大回撤",
      value: formatSignedPct(metrics.maxDrawdownPct),
      sub: `最大浮亏 ${formatSignedPct(metrics.maxLossPct)}`,
      color: theme.down,
    },
    {
      label: "年化波动",
      value: formatSignedPct(metrics.volatilityPct),
      sub: `最高浮盈 ${formatSignedPct(metrics.maxGainPct)}`,
      color: theme.text,
    },
  ];

  const cardWidth = 430;
  const cardHeight = 164;
  const gap = 40;
  const startY = 1216;

  cards.forEach((card, index) => {
    const col = index % 2;
    const row = Math.floor(index / 2);
    const appear = clamp((statsProgress * 2.4 - index * 0.18), 0, 1);
    const x = 80 + col * (cardWidth + gap);
    const y = startY + row * (cardHeight + 26) + (1 - easeOutCubic(appear)) * 26;
    ctx.save();
    ctx.globalAlpha = appear;
    ctx.fillStyle = theme.panel;
    roundedPath(ctx, x, y, cardWidth, cardHeight, 24);
    ctx.fill();
    ctx.strokeStyle = theme.panelBorder;
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = theme.muted;
    ctx.font = '600 28px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(card.label, x + 26, y + 44);
    const cardValueSize = fitFontSize(ctx, card.value, 54, cardWidth - 52, '800 "Microsoft YaHei", Arial, sans-serif');
    ctx.fillStyle = card.color;
    ctx.font = `${cardValueSize} ${'800 "Microsoft YaHei", Arial, sans-serif'}`;
    ctx.fillText(card.value, x + 26, y + 108);
    ctx.fillStyle = theme.muted;
    ctx.font = '500 26px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(card.sub, x + 26, y + 142);
    ctx.restore();
  });
}

function drawFooter(ctx: CanvasRenderingContext2D, theme: VideoTheme) {
  ctx.fillStyle = theme.accent;
  ctx.font = '700 32px "Microsoft YaHei", Arial, sans-serif';
  ctx.textAlign = "center";
  ctx.fillText("历史数据不构成投资建议", 540, 1800);
  ctx.textAlign = "left";
}

function drawEndCard(
  ctx: CanvasRenderingContext2D,
  metrics: HoldMetrics,
  theme: VideoTheme,
  endProgress: number,
) {
  ctx.save();
  ctx.fillStyle = `rgba(0,0,0,${0.62 * endProgress})`;
  ctx.fillRect(0, 0, 1080, 1920);
  ctx.globalAlpha = endProgress;

  const y = 810 + (1 - easeOutCubic(endProgress)) * 80;
  ctx.fillStyle = theme.panelSolid;
  roundedPath(ctx, 90, y, 900, 620, 32);
  ctx.fill();
  ctx.strokeStyle = theme.panelBorder;
  ctx.lineWidth = 3;
  ctx.stroke();

  ctx.fillStyle = theme.accent;
  ctx.font = '700 34px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("如果最大回撤发生的时候没有卖出", 150, y + 86);
  const drawdownText = formatSignedPct(metrics.maxDrawdownPct);
  const drawdownSize = fitFontSize(ctx, drawdownText, 74, 760, '800 "Microsoft YaHei", Arial, sans-serif');
  ctx.fillStyle = theme.text;
  ctx.font = `${drawdownSize} ${'800 "Microsoft YaHei", Arial, sans-serif'}`;
  ctx.fillText(drawdownText, 150, y + 188);
  ctx.fillStyle = theme.muted;
  ctx.font = '500 34px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`持有 ${metrics.days} 个交易日 · 年化波动 ${formatSignedPct(metrics.volatilityPct)}`, 150, y + 262);
  const endReturnText = formatSignedPct(metrics.totalReturnPct);
  const endReturnSize = fitFontSize(ctx, endReturnText, 76, 760, '800 "Microsoft YaHei", Arial, sans-serif');
  ctx.fillStyle = metrics.totalReturnPct >= 0 ? theme.up : theme.down;
  ctx.font = `${endReturnSize} ${'800 "Microsoft YaHei", Arial, sans-serif'}`;
  ctx.fillText(endReturnText, 150, y + 382);
  const endMoneyText = `总资金 ${formatMoney(metrics.currentValue)}`;
  const endMoneySize = fitFontSize(ctx, endMoneyText, 38, 760, '600 "Microsoft YaHei", Arial, sans-serif');
  ctx.fillStyle = theme.text;
  ctx.font = `${endMoneySize} ${'600 "Microsoft YaHei", Arial, sans-serif'}`;
  ctx.fillText(endMoneyText, 150, y + 452);
  ctx.fillStyle = theme.muted;
  ctx.font = '500 34px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("波动和收益，往往是一起发生的", 150, y + 520);
  ctx.fillStyle = theme.accent;
  ctx.fillText("历史数据不构成投资建议", 150, y + 588);
  ctx.restore();
}

function formatDateCN(value: string) {
  const [year, month, day] = value.split("-");
  return `${year}年${Number(month)}月${Number(day)}日`;
}

function formatYearMonthCN(value: string) {
  const [year, month] = value.split("-");
  return `${year}年${Number(month)}月`;
}

function formatCurrentYearMonthCN() {
  const now = new Date();
  return `${now.getFullYear()}年${now.getMonth() + 1}月`;
}

function formatCapitalShort(value: number) {
  if (value >= 10000) {
    const wan = value / 10000;
    const text = Number.isInteger(wan) ? wan.toFixed(0) : wan.toFixed(1);
    return `${text}万`;
  }
  return `${Math.round(value)}元`;
}

function formatMoney(value: number) {
  if (Math.abs(value) >= 10000) {
    const wan = (value / 10000).toFixed(2).replace(/\.?0+$/, "");
    return `${wan}万`;
  }
  return new Intl.NumberFormat("zh-CN", {
    maximumFractionDigits: 0,
  }).format(value);
}

function formatSignedPct(value: number) {
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(2)}%`;
}

function formatTick(value: number) {
  const sign = value > 0 ? "+" : "";
  return `${sign}${value >= 100 || value <= -100 ? value.toFixed(0) : value.toFixed(1)}%`;
}

function fitFontSize(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxSize: number,
  maxWidth: number,
  fontFamily: string,
  minSize = 16,
) {
  let size = maxSize;
  while (size > minSize) {
    ctx.font = `${size} ${fontFamily}`;
    if (ctx.measureText(text).width <= maxWidth) break;
    size -= 1;
  }
  return size;
}

function errorMessageText(error: unknown) {
  return error instanceof Error ? error.message : String(error);
}

function returnColorWithAlpha(color: string, alpha: number) {
  const hex = color.replace("#", "");
  const r = Number.parseInt(hex.slice(0, 2), 16);
  const g = Number.parseInt(hex.slice(2, 4), 16);
  const b = Number.parseInt(hex.slice(4, 6), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

function hashValue(value: number) {
  const raw = Math.sin(value * 127.1 + 311.7) * 43758.5453;
  return raw - Math.floor(raw);
}

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value));
}

function phase(p: number, start: number, end: number) {
  return clamp((p - start) / (end - start), 0, 1);
}

function easeOutCubic(t: number) {
  return 1 - Math.pow(1 - t, 3);
}

function easeInOutCubic(t: number) {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

function niceTicks(min: number, max: number, count: number) {
  const span = max - min || 1;
  const step0 = span / count;
  const magnitude = 10 ** Math.floor(Math.log10(step0));
  const norm = step0 / magnitude;
  const step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * magnitude;
  const start = Math.ceil(min / step) * step;
  const ticks: number[] = [];
  for (let value = start; value <= max + step * 0.001; value += step) ticks.push(value);
  return ticks;
}

function buildMonthlyTicks(
  fullPoints: HoldPoint[],
  sampledPoints: HoldPoint[],
  maxTicks: number,
) {
  const monthly: Array<{ date: string; label: string }> = [];
  if (!fullPoints.length) return monthly;

  let currentMonth = fullPoints[0].date.slice(0, 7);
  monthly.push({ date: fullPoints[0].date, label: currentMonth });

  for (let index = 1; index < fullPoints.length; index += 1) {
    const month = fullPoints[index].date.slice(0, 7);
    if (month !== currentMonth) {
      monthly.push({ date: fullPoints[index].date, label: month });
      currentMonth = month;
    }
  }

  const lastMonth = fullPoints[fullPoints.length - 1].date.slice(0, 7);
  if (monthly[monthly.length - 1]?.label !== lastMonth) {
    monthly.push({ date: fullPoints[fullPoints.length - 1].date, label: lastMonth });
  }

  if (monthly.length <= maxTicks || sampledPoints.length <= 1) return monthly;

  const step = (monthly.length - 1) / (maxTicks - 1);
  const sampled: Array<{ date: string; label: string }> = [];
  for (let index = 0; index < maxTicks; index += 1) {
    sampled.push(monthly[Math.round(index * step)]);
  }
  sampled[sampled.length - 1] = monthly[monthly.length - 1];
  return sampled;
}

function downsample(points: HoldPoint[], max: number) {
  if (points.length <= max) return points;
  const step = (points.length - 1) / (max - 1);
  const sampled: HoldPoint[] = [];
  for (let index = 0; index < max; index += 1) {
    sampled.push(points[Math.round(index * step)]);
  }
  sampled[sampled.length - 1] = points[points.length - 1];
  return sampled;
}

function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number) {
  const lines: string[] = [];
  let line = "";
  for (const char of Array.from(text)) {
    if (ctx.measureText(line + char).width <= maxWidth) {
      line += char;
    } else {
      if (line) lines.push(line);
      line = char;
    }
  }
  if (line) lines.push(line);
  return lines;
}

function roundedPath(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  width: number,
  height: number,
  radius: number,
) {
  const r = Math.min(radius, width / 2, height / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + width - r, y);
  ctx.quadraticCurveTo(x + width, y, x + width, y + r);
  ctx.lineTo(x + width, y + height - r);
  ctx.quadraticCurveTo(x + width, y + height, x + width - r, y + height);
  ctx.lineTo(x + r, y + height);
  ctx.quadraticCurveTo(x, y + height, x, y + height - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}
</script>

<style scoped>
.video-maker {
  display: grid;
  gap: 20px;
  grid-template-columns: minmax(320px, 420px) minmax(0, 1fr);
  align-items: start;
}

.studio-panel,
.preview-panel {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 18px;
}

.panel-head {
  align-items: center;
  display: flex;
  gap: 12px;
  justify-content: space-between;
  margin-bottom: 16px;
}

.panel-head h1 {
  font-size: 22px;
  margin: 0;
}

.status-badge {
  color: var(--muted);
  font-size: 12px;
  text-align: right;
}

.controls {
  display: grid;
  gap: 14px;
}

.control {
  display: grid;
  gap: 6px;
}

.control > span {
  color: var(--muted);
  font-size: 13px;
}

.control input,
.control select {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 6px;
  color: var(--text);
  font-size: 14px;
  height: 38px;
  padding: 0 10px;
  width: 100%;
}

.stock-control {
  position: relative;
}

.stock-autocomplete {
  position: relative;
}

.stock-search {
  width: 100%;
}

.stock-dropdown {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 6px;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.14);
  left: 0;
  max-height: 320px;
  overflow-y: auto;
  position: absolute;
  right: 0;
  top: calc(100% + 4px);
  z-index: 50;
}

.stock-option {
  align-items: center;
  background: transparent;
  border: 0;
  border-radius: 0;
  color: var(--text);
  cursor: pointer;
  display: flex;
  font-size: 14px;
  gap: 10px;
  height: 36px;
  justify-content: space-between;
  padding: 0 12px;
  text-align: left;
  width: 100%;
}

.stock-option:hover,
.stock-option.active {
  background: #eef2f6;
}

.stock-option-name {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stock-option-symbol {
  color: var(--muted);
  flex-shrink: 0;
  font-size: 12px;
}

.stock-option-empty {
  color: var(--muted);
  cursor: default;
  justify-content: center;
}

.date-control {
  position: relative;
}

.date-field {
  align-items: center;
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 6px;
  color: var(--text);
  display: flex;
  flex: 1 1 180px;
  font-size: 14px;
  height: 38px;
  justify-content: space-between;
  min-width: 0;
  padding: 0 10px;
  width: auto;
}

.date-field:disabled {
  cursor: not-allowed;
  opacity: 0.65;
}

.date-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.since-listing {
  background: #eef1f3;
  border: 1px solid var(--line);
  color: var(--text);
  flex: 0 0 auto;
  height: 38px;
  padding: 0 10px;
  white-space: nowrap;
}

.date-hint {
  color: #b42318;
  font-size: 12px;
  line-height: 1.45;
  margin: 6px 0 0;
}

.date-arrow {
  color: var(--muted);
  font-size: 12px;
}

.calendar-pop {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 8px;
  box-shadow: 0 10px 30px rgba(20, 30, 40, 0.16);
  left: 0;
  padding: 10px;
  position: absolute;
  top: 66px;
  width: 100%;
  z-index: 30;
}

.calendar-head {
  align-items: center;
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
}

.calendar-head strong {
  font-size: 14px;
}

.calendar-title {
  align-items: center;
  display: flex;
  flex: 1;
  gap: 6px;
  justify-content: center;
  min-width: 0;
}

.calendar-title select {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 6px;
  color: var(--text);
  flex: 0 0 auto;
  font-size: 13px;
  height: 30px;
  min-width: 76px;
  padding: 0 6px;
  width: auto;
}

.calendar-head button {
  background: #eef1f3;
  color: var(--text);
  flex: 0 0 auto;
  height: 30px;
  padding: 0;
  width: 30px;
}

.calendar-week {
  color: var(--muted);
  display: grid;
  font-size: 12px;
  grid-template-columns: repeat(7, 1fr);
  margin-bottom: 4px;
  text-align: center;
}

.calendar-grid {
  display: grid;
  gap: 2px;
  grid-template-columns: repeat(7, 1fr);
}

.calendar-cell {
  min-height: 32px;
}

.calendar-cell button {
  background: transparent;
  border: 0;
  border-radius: 6px;
  color: var(--text);
  font-size: 13px;
  height: 32px;
  padding: 0;
  width: 100%;
}

.calendar-cell button:hover:not(:disabled) {
  background: #eef5f3;
}

.calendar-cell button:disabled {
  color: #cbd5e1;
  cursor: not-allowed;
  opacity: 0.7;
}

.calendar-cell button.selected {
  background: var(--accent);
  color: #ffffff;
}

.stock-list {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 8px;
  box-shadow: 0 10px 30px rgba(20, 30, 40, 0.14);
  max-height: 280px;
  overflow-y: auto;
  position: absolute;
  top: 68px;
  width: 100%;
  z-index: 20;
}

.stock-option {
  align-items: center;
  background: transparent;
  border: 0;
  border-bottom: 1px solid var(--line);
  border-radius: 0;
  color: var(--text);
  display: flex;
  height: 42px;
  justify-content: space-between;
  padding: 0 12px;
  width: 100%;
}

.stock-option:last-child {
  border-bottom: 0;
}

.stock-option:hover {
  background: #f0f5f3;
}

.stock-option small {
  color: var(--muted);
}

.segmented {
  display: grid;
  gap: 6px;
  grid-template-columns: repeat(2, 1fr);
}

.segmented.three {
  grid-template-columns: repeat(3, 1fr);
}

.segmented button {
  background: #f3f5f7;
  border: 1px solid var(--line);
  color: var(--text);
  height: 38px;
}

.segmented button.active {
  background: var(--accent);
  border-color: var(--accent);
  color: #ffffff;
}

.timeline-grid {
  display: grid;
  gap: 8px;
}

.timeline-grid label {
  align-items: center;
  color: var(--muted);
  display: grid;
  font-size: 13px;
  gap: 8px;
  grid-template-columns: 48px 1fr 42px;
}

.offset-row {
  align-items: center;
  display: grid;
  gap: 10px;
  grid-template-columns: 1fr 60px;
  margin-top: 4px;
}

.offset-row input {
  accent-color: var(--accent);
  cursor: pointer;
  height: 18px;
  width: 100%;
}

.phase-value {
  color: var(--text);
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.timeline-grid input {
  accent-color: var(--accent);
  cursor: pointer;
  height: 18px;
  width: 100%;
}

.timeline-hint {
  color: var(--muted);
  font-size: 12px;
}

.render-actions {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 18px;
}

.render-actions .primary {
  background: var(--accent);
  color: #ffffff;
  min-width: 120px;
}

.render-actions .secondary {
  background: #eef1f3;
  color: var(--text);
}

.copy-status {
  color: var(--accent);
  font-size: 13px;
}

.sync-status {
  color: #2563eb;
  font-size: 13px;
}

.server-status {
  color: #0f766e;
  font-size: 13px;
}

.output-box {
  align-items: center;
  background: #f7faf9;
  border: 1px solid var(--line);
  border-radius: 8px;
  display: flex;
  gap: 12px;
  margin-top: 14px;
  min-height: 46px;
  padding: 8px 12px;
}

.output-box span {
  color: var(--muted);
  font-size: 13px;
}

.output-box .download {
  margin-left: auto;
}

.progress-track {
  background: #e5ebed;
  border-radius: 999px;
  flex: 1;
  height: 8px;
  overflow: hidden;
}

.progress-fill {
  background: var(--accent);
  border-radius: inherit;
  height: 100%;
  transition: width 160ms linear;
}

.preview-panel {
  display: grid;
  gap: 14px;
  justify-items: center;
}

.preview-shell {
  aspect-ratio: 9 / 16;
  background: #08141b;
  border: 1px solid var(--line);
  border-radius: 8px;
  max-width: 320px;
  overflow: hidden;
  width: 100%;
}

.preview-canvas {
  display: block;
  height: 100%;
  width: 100%;
}

.metric-strip {
  display: grid;
  gap: 8px;
  grid-template-columns: repeat(auto-fit, minmax(88px, 1fr));
  width: 100%;
}

.metric-strip div {
  background: #f8faf9;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 10px;
}

.metric-strip span {
  color: var(--muted);
  display: block;
  font-size: 12px;
}

.metric-strip strong {
  display: block;
  font-size: 16px;
  margin-top: 4px;
}

.hidden-canvas {
  height: 960px;
  left: -2000px;
  pointer-events: none;
  position: fixed;
  top: 0;
  width: 540px;
}

.video-list-panel {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 8px;
  grid-column: 1 / -1;
  padding: 18px;
}

.video-list {
  display: grid;
  gap: 8px;
  list-style: none;
  margin: 0;
  padding: 0;
}

.video-list li {
  align-items: center;
  background: #f8faf9;
  border: 1px solid var(--line);
  border-radius: 8px;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: space-between;
  padding: 10px 12px;
}

.video-item-info {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.video-item-info strong {
  font-size: 14px;
}

.video-item-info span {
  color: var(--muted);
  font-size: 12px;
}

.video-item-actions {
  align-items: center;
  display: flex;
  gap: 8px;
}

.video-item-actions .secondary {
  background: #eef1f3;
  color: var(--text);
  display: inline-block;
  font-size: 13px;
  padding: 6px 12px;
  text-decoration: none;
}

.video-item-actions .danger {
  color: #b42318;
}

.error {
  color: #b42318;
  font-size: 13px;
  margin: 12px 0 0;
}

@media (max-width: 1100px) {
  .video-maker {
    grid-template-columns: 1fr;
  }

  .preview-shell {
    max-width: 300px;
  }
}
</style>
