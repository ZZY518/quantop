<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>华为算力产业链</h1>
          <p class="muted">
            成分来自<span class="source">东方财富核心题材·华为昇腾</span> · {{ data?.count ?? 0 }} 只 · 更新于 {{ data?.updated_at || "-" }}
          </p>
        </div>
        <button class="secondary" @click="load(true)" :disabled="loading">
          {{ loading ? "刷新中" : "刷新" }}
        </button>
      </div>

      <div class="market-summary">
        <div>
          <span>产业链等权</span>
          <strong :class="valueClass(data?.pct_chg)">{{ formatPct(data?.pct_chg) }}</strong>
        </div>
        <div>
          <span>上涨 / 下跌</span>
          <strong><span class="up">{{ data?.up ?? 0 }}</span> / <span class="down">{{ data?.down ?? 0 }}</span></strong>
        </div>
        <div>
          <span>最强环节</span>
          <strong class="up">{{ strongest ? emojiOf(strongest.segment) + " " + strongest.segment : "-" }}</strong>
        </div>
        <div>
          <span>最弱环节</span>
          <strong class="down">{{ weakest ? emojiOf(weakest.segment) + " " + weakest.segment : "-" }}</strong>
        </div>
      </div>

      <p class="error" v-if="error">{{ error }}</p>
    </section>

    <section class="section">
      <div class="seg-grid">
        <div
          v-for="item in segments"
          :key="item.segment"
          class="seg-card"
          :class="{ active: activeSegment === item.segment }"
          @click="toggleSegment(item.segment)"
        >
          <span class="seg-emoji">{{ emojiOf(item.segment) }}</span>
          <div class="seg-body">
            <div class="seg-name">{{ item.segment }}</div>
            <div class="seg-meta">{{ item.up }}↑ / {{ item.down }}↓ · {{ item.count }} 只</div>
          </div>
          <div class="seg-pct" :class="valueClass(item.pct_chg)">{{ formatPct(item.pct_chg) }}</div>
        </div>
      </div>

      <p class="muted section-note">
        点环节卡片可筛选下方明细。环节由东财二级行业映射而来，板块成分取自东方财富"核心题材"，非人工圈定。
      </p>
    </section>

    <section class="section">
      <div class="section-head">
        <div>
          <h2>🔥 热门池<span class="pool-sub">成交额 × 人气</span></h2>
          <p class="muted pool-desc">
            成交额取当日实时值前 10，人气取东方财富人气榜全市场前 {{ pool.popular_size }} 名。
            两组都上榜的个股视为「共振」，单独置顶成卡。
          </p>
        </div>
        <div class="pool-chips">
          <span>共振 <b>{{ pool.combo.length }}</b></span>
          <span>人气入选 <b>{{ pool.popular_count }}</b></span>
          <span>前 10 成交额 <b>{{ formatAmount(pool.amount_sum) }}</b></span>
        </div>
      </div>

      <div class="combo-grid" v-if="pool.combo.length">
        <div class="combo-card" v-for="item in pool.combo" :key="item.symbol">
          <div class="combo-top">
            <RouterLink class="combo-name text-link" :to="`/stock/${item.symbol}`">{{ item.name }}</RouterLink>
            <span class="combo-pct" :class="valueClass(item.pct_chg)">{{ formatPct(item.pct_chg) }}</span>
          </div>
          <div class="combo-seg">{{ emojiOf(item.segment) }} {{ item.segment }}</div>
          <div class="combo-foot">
            <span>成交额 #{{ item.amount_rank }}</span>
            <span>人气 #{{ item.hot_rank }}</span>
            <span class="combo-amount">{{ formatAmount(item.amount) }}</span>
          </div>
        </div>
      </div>
      <p class="muted pool-empty" v-else-if="!loading">
        当前没有同时进入两榜的个股，下面两列分别按成交额、人气排序。
      </p>

      <div class="pool-grid">
        <div class="pool-col">
          <div class="pool-col-head">
            <strong>成交额榜</strong>
            <span class="muted">前 {{ pool.amount_top.length }} 名</span>
          </div>
          <ul class="pool-list">
            <li v-for="item in pool.amount_top" :key="item.symbol">
              <span class="pool-rank" :class="{ lead: (item.amount_rank ?? 99) <= 3 }">{{ item.amount_rank }}</span>
              <span class="pool-main">
                <RouterLink class="pool-name text-link" :to="`/stock/${item.symbol}`">{{ item.name }}</RouterLink>
                <span class="pool-tag hot" v-if="item.in_popular_top">🔥 人气#{{ item.hot_rank }}</span>
              </span>
              <span class="pool-amount">{{ formatAmount(item.amount) }}</span>
              <span class="pool-pct" :class="valueClass(item.pct_chg)">{{ formatPct(item.pct_chg) }}</span>
            </li>
            <li v-if="!pool.amount_top.length" class="muted">暂无数据</li>
          </ul>
        </div>

        <div class="pool-col">
          <div class="pool-col-head">
            <strong>人气榜</strong>
            <span class="muted">板块内上榜 {{ pool.popular_count }} 只 · 数字为全市场名次</span>
          </div>
          <ul class="pool-list" v-if="pool.popular_top.length">
            <li v-for="item in pool.popular_top" :key="item.symbol">
              <span class="pool-rank hot" :class="{ lead: (item.hot_rank ?? 99) <= 10 }">{{ item.hot_rank }}</span>
              <span class="pool-main">
                <RouterLink class="pool-name text-link" :to="`/stock/${item.symbol}`">{{ item.name }}</RouterLink>
                <span class="pool-tag" v-if="item.in_amount_top">💧 成交#{{ item.amount_rank }}</span>
              </span>
              <span class="pool-amount">{{ formatAmount(item.amount) }}</span>
              <span class="pool-pct" :class="valueClass(item.pct_chg)">{{ formatPct(item.pct_chg) }}</span>
            </li>
          </ul>
          <p class="muted pool-empty" v-else-if="!loading">人气榜暂无本板块个股。</p>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2>
          成分股明细
          <span class="muted detail-meta" v-if="activeSegment">· 仅显示「{{ activeSegment }}」</span>
        </h2>
        <button class="secondary" v-if="activeSegment" @click="activeSegment = ''">显示全部</button>
      </div>

      <div class="table-wrap">
        <table class="quote-table">
          <thead>
            <tr>
              <th>#</th>
              <th>环节</th>
              <th>二级行业</th>
              <th>代码</th>
              <th>名称</th>
              <th>现价</th>
              <th>涨跌幅</th>
              <th>成交额</th>
              <th>人气</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, index) in visibleMembers" :key="row.symbol">
              <td class="muted">{{ index + 1 }}</td>
              <td><span class="segment-tag">{{ emojiOf(row.segment) }} {{ row.segment }}</span></td>
              <td class="muted">{{ row.industry || "-" }}</td>
              <td>
                <RouterLink class="text-link" :to="`/stock/${row.symbol}`">{{ row.symbol }}</RouterLink>
              </td>
              <td>{{ row.name }}</td>
              <td class="num">{{ row.price.toFixed(2) }}</td>
              <td class="num" :class="valueClass(row.pct_chg)">{{ formatPct(row.pct_chg) }}</td>
              <td class="num">{{ formatAmount(row.amount) }}</td>
              <td class="num muted">{{ row.hot_rank ? `#${row.hot_rank}` : "-" }}</td>
            </tr>
            <tr v-if="!loading && visibleMembers.length === 0">
              <td colspan="9" class="muted">暂无数据，请点刷新。</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p class="muted section-note">
        华为本身未上市，故不在任何板块内；板块涨跌幅为成分股等权平均。
      </p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import {
  apiGet,
  type HuaweiBoardResponse,
  type HuaweiHotPool,
  type HuaweiMember,
  type HuaweiSegment,
} from "@/lib/api";

const BOARD = "华为昇腾";
const SEGMENT_EMOJI: Record<string, string> = {
  "芯片": "🧠",
  "光模块/光电": "💡",
  "IT服务": "🖥",
  "软件/生态": "🧬",
  "服务器/整机": "🗄",
  "通信设备": "📡",
  "PCB/元件": "🔌",
  "军工电子": "🛡",
  "消费电子": "📱",
  "电子元件": "🔧",
  "设备": "⚙️",
  "自动化设备": "🤖",
  "材料": "🧱",
  "工程集成": "🏗",
  "工程咨询服务": "📐",
  "汽车零部件": "🚗",
  "医疗服务": "🩺",
  "影视院线": "🎬",
  "贸易": "🏷",
  "电网设备": "⚡",
  "水泥": "🧱",
  "通信服务": "☎️",
  "综合": "📦",
};

const EMPTY_POOL: HuaweiHotPool = {
  popular_size: 100,
  popular_count: 0,
  amount_sum: 0,
  combo: [],
  amount_top: [],
  popular_top: [],
};

const data = ref<HuaweiBoardResponse | null>(null);
const loading = ref(true);
const error = ref("");
const activeSegment = ref("");

const members = computed<HuaweiMember[]>(() => data.value?.members ?? []);
const segments = computed<HuaweiSegment[]>(() => data.value?.segments ?? []);
const pool = computed<HuaweiHotPool>(() => data.value?.hot_pool ?? EMPTY_POOL);
const strongest = computed(() => segments.value[0] ?? null);
const weakest = computed(() => (segments.value.length ? segments.value[segments.value.length - 1] : null));
const visibleMembers = computed<HuaweiMember[]>(() =>
  activeSegment.value ? members.value.filter((row) => row.segment === activeSegment.value) : members.value,
);

function emojiOf(segment: string) {
  return SEGMENT_EMOJI[segment] ?? "📊";
}

function toggleSegment(segment: string) {
  activeSegment.value = activeSegment.value === segment ? "" : segment;
}

async function load(force = false) {
  loading.value = true;
  error.value = "";
  try {
    const query = `board=${encodeURIComponent(BOARD)}${force ? "&refresh=true" : ""}`;
    data.value = await apiGet<HuaweiBoardResponse>(`/market/huawei-chain?${query}`);
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载华为板块失败";
  } finally {
    loading.value = false;
  }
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

onMounted(() => load());
</script>

<style scoped>
/* 窄屏下 section-head 是 grid 布局，避免按钮被拉成整行 */
.section-head {
  align-items: flex-start !important;
}

.section-head > button.secondary {
  justify-self: end !important;
  width: fit-content !important;
  min-width: 0 !important;
  white-space: nowrap;
}

/* 900px 以下全局样式把 section-head 变成 grid，但 justify-content 仍是 space-between，
   导致单列宽度只按内容算、按钮变成居中。这里把列撑满。 */
@media (max-width: 900px) {
  .section-head {
    justify-content: normal !important;
    grid-template-columns: minmax(0, 1fr) !important;
  }
}

.source {
  color: #0f766e;
  font-weight: 600;
}

.market-summary strong {
  white-space: nowrap;
}

.market-summary strong span {
  display: inline;
}

.seg-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.seg-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border: 1px solid #e4e9ef;
  border-radius: 14px;
  background: #fff;
  cursor: pointer;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.seg-card:hover {
  border-color: #c9d3e0;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.08);
}

.seg-card.active {
  border-color: #0f766e;
  box-shadow: 0 0 0 2px rgba(15, 118, 110, 0.14);
}

.seg-emoji {
  font-size: 22px;
  line-height: 1;
}

.seg-body {
  flex: 1;
  min-width: 0;
}

.seg-name {
  font-weight: 700;
  font-size: 15px;
  color: #18202a;
}

.seg-meta {
  font-size: 12px;
  color: #8a94a6;
  margin-top: 2px;
}

.seg-pct {
  font-weight: 800;
  font-size: 15px;
  font-variant-numeric: tabular-nums;
}

.segment-tag {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  background: #eef6f5;
  color: #0f766e;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}

.section-note {
  margin-top: 12px;
  font-size: 13px;
  line-height: 1.7;
}

.detail-meta {
  font-size: 13px;
  font-weight: 400;
  margin-left: 8px;
}

/* ---- 热门池 ---- */
.pool-sub {
  font-size: 13px;
  font-weight: 600;
  color: #b45309;
  margin-left: 8px;
  padding: 1px 8px;
  border-radius: 999px;
  background: #fef3c7;
  vertical-align: 2px;
}

.pool-desc {
  font-size: 13px;
  line-height: 1.7;
  margin: 6px 0 0;
}

.pool-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-self: end;
}

.pool-chips span {
  font-size: 12px;
  color: #5b6472;
  background: #f4f6f9;
  border: 1px solid #e4e9ef;
  border-radius: 999px;
  padding: 4px 10px;
  white-space: nowrap;
}

.pool-chips b {
  color: #18202a;
  font-weight: 700;
  margin-left: 2px;
}

.combo-grid {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  margin-bottom: 14px;
}

.combo-card {
  border: 1px solid #fbd38d;
  background: linear-gradient(180deg, #fffaf0 0%, #fff 60%);
  border-radius: 12px;
  padding: 10px 12px;
}

.combo-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.combo-name {
  font-weight: 700;
  font-size: 15px;
  color: #18202a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.combo-pct {
  font-size: 14px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.combo-seg {
  font-size: 12px;
  color: #8a94a6;
  margin-top: 4px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.combo-foot {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 10px;
  font-size: 11px;
  color: #9aa3b2;
  margin-top: 6px;
  font-variant-numeric: tabular-nums;
}

.combo-amount {
  color: #b45309;
  font-weight: 600;
}

.pool-grid {
  display: grid;
  gap: 14px;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
}

.pool-col {
  border: 1px solid #e4e9ef;
  border-radius: 14px;
  background: #fff;
  padding: 12px 14px;
}

.pool-col-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 8px;
  border-bottom: 1px solid #eef1f5;
}

.pool-col-head strong {
  font-size: 14px;
}

.pool-col-head span {
  font-size: 12px;
}

.pool-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.pool-list li {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px dashed #f0f2f6;
  font-size: 13px;
}

.pool-list li:last-child {
  border-bottom: none;
}

.pool-rank {
  flex: 0 0 22px;
  color: #9aa3b2;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.pool-rank.lead {
  color: #b45309;
  font-weight: 800;
  font-size: 13px;
}

.pool-rank.hot {
  color: #b45309;
}

.pool-main {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.pool-name {
  font-weight: 600;
  color: #18202a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pool-tag {
  font-size: 10px;
  color: #0f766e;
  background: #eef6f5;
  border-radius: 999px;
  padding: 1px 6px;
  white-space: nowrap;
}

.pool-tag.hot {
  color: #b45309;
  background: #fef3c7;
}

.pool-amount {
  color: #5b6472;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.pool-pct {
  flex: 0 0 62px;
  text-align: right;
  font-variant-numeric: tabular-nums;
  font-weight: 600;
  white-space: nowrap;
}

.pool-empty {
  font-size: 13px;
  margin: 10px 0 0;
}

@media (max-width: 900px) {
  .pool-chips {
    justify-self: start;
  }
}

/* 手机：摘要卡两列、环节卡两列，表格缩小字号 */
@media (max-width: 560px) {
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
  .seg-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }
  /* 卡片改成 2 行网格：emoji + 名称 + 涨跌 / 下方一行涨跌家数 */
  .seg-card {
    display: grid !important;
    grid-template-columns: auto minmax(0, 1fr) auto;
    align-items: center;
    column-gap: 4px;
    row-gap: 2px;
    padding: 8px !important;
  }
  .seg-emoji {
    grid-column: 1;
    grid-row: 1;
    font-size: 15px !important;
  }
  .seg-body {
    display: contents;
  }
  .seg-name {
    grid-column: 2;
    grid-row: 1;
    font-size: 12.5px !important;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .seg-meta {
    grid-column: 2 / span 2;
    grid-row: 2;
    margin-top: 0 !important;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .seg-pct {
    grid-column: 3;
    grid-row: 1;
    font-size: 12px !important;
  }
  .seg-name {
    font-size: 13px !important;
  }
  .seg-meta {
    font-size: 11px !important;
  }
  .seg-pct {
    font-size: 13px !important;
  }
  .seg-emoji {
    font-size: 18px !important;
  }
  .quote-table th,
  .quote-table td {
    padding: 8px 6px !important;
    font-size: 13px !important;
  }
  .pool-grid {
    grid-template-columns: minmax(0, 1fr) !important;
  }
  .combo-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
  }
  .pool-chips {
    gap: 6px !important;
  }
  .pool-chips span {
    font-size: 11px !important;
    padding: 3px 8px !important;
  }
}
</style>

