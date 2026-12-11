<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>美股概念板块</h1>
          <p class="muted">
            {{ sessionLabel }} · {{ data?.symbols ?? 0 }} 只成分股 · 更新于 {{ updatedAt || "-" }}
          </p>
        </div>
        <button class="secondary" @click="load(true)" :disabled="loading">
          {{ loading ? "刷新中" : "刷新" }}
        </button>
      </div>

      <div class="market-summary">
        <div>
          <span>上涨概念</span>
          <strong class="up">{{ upCount }}</strong>
        </div>
        <div>
          <span>下跌概念</span>
          <strong class="down">{{ downCount }}</strong>
        </div>
        <div>
          <span>最强</span>
          <strong class="up">{{ strongest?.emoji }} {{ strongest?.name || "-" }}</strong>
        </div>
        <div>
          <span>最弱</span>
          <strong class="down">{{ weakest?.emoji }} {{ weakest?.name || "-" }}</strong>
        </div>
      </div>

      <p class="error" v-if="error">{{ error }}</p>
    </section>

    <section class="section">
      <div class="concept-grid">
        <div
          v-for="concept in concepts"
          :key="concept.name"
          class="concept-card"
          :class="{ flat: concept.pct_chg == null, active: selected?.name === concept.name }"
          @click="toggle(concept)"
        >
          <span class="concept-emoji">{{ concept.emoji }}</span>
          <div class="concept-body">
            <div class="concept-name">{{ concept.name }}</div>
            <div class="concept-meta">{{ concept.up }}↑ / {{ concept.down }}↓ · {{ concept.count }} 只</div>
          </div>
          <div class="concept-pct" :class="valueClass(concept.pct_chg)">
            {{ formatPct(concept.pct_chg) }}
          </div>
        </div>
      </div>

      <p class="muted section-note">
        点卡片查看全部成分股。概念成分由本工具人工维护（沿用 A 股概念口径 + 美股同赛道标的），不是官方分类；
        涨跌幅为成分股等权平均（与东财/同花顺概念板块口径一致），当前为{{ sessionLabel }}时段，
        主数字直接取数据源的{{ sessionLabel }}涨跌幅（相对最近一次常规收盘），「常规时段涨跌」是同一天常规交易的涨跌幅。
      </p>
    </section>

    <section class="section" v-if="selected">
      <div class="section-head">
        <div>
          <h2>
            {{ selected.emoji }} {{ selected.name }}
            <span class="muted detail-meta">
              {{ selected.count }} 只成分股 · 等权 {{ formatPct(selected.pct_chg) }} ·
              {{ selected.up }} 涨 / {{ selected.down }} 跌
            </span>
          </h2>
        </div>
        <button class="secondary" @click="selected = null">收起</button>
      </div>

      <div class="table-wrap">
        <table class="quote-table">
          <thead>
            <tr>
              <th>#</th>
              <th>代码</th>
              <th>名称</th>
              <th>最新价</th>
              <th>{{ sessionLabel }}涨跌</th>
              <th>常规时段涨跌</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in selected.constituents" :key="item.symbol">
              <td class="muted">{{ index + 1 }}</td>
              <td>
                <RouterLink class="text-link" :to="`/stock/${item.symbol}`">{{ item.symbol }}</RouterLink>
              </td>
              <td>{{ item.name || "-" }}</td>
              <td class="num">{{ item.price.toFixed(2) }}</td>
              <td class="num" :class="valueClass(item.pct_chg)">{{ formatPct(item.pct_chg) }}</td>
              <td class="num" :class="valueClass(item.regular_pct)">{{ formatPct(item.regular_pct) }}</td>
            </tr>
            <tr v-if="selected.constituents.length === 0">
              <td colspan="6" class="muted">暂未取到该概念的成分行情。</td>
            </tr>
          </tbody>
        </table>
      </div>

      <p class="muted unlisted-note" v-if="selected.unlisted.length">
        该赛道的未上市龙头：{{ selected.unlisted.join("、") }}（未上市，无法交易，不计入板块涨跌）
      </p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { apiGet, type UsConcept, type UsConceptResponse } from "@/lib/api";

const data = ref<UsConceptResponse | null>(null);
const loading = ref(true);
const error = ref("");
const selected = ref<UsConcept | null>(null);

const concepts = computed<UsConcept[]>(() => data.value?.concepts ?? []);
const upCount = computed(() => concepts.value.filter((item) => (item.pct_chg ?? 0) > 0).length);
const downCount = computed(() => concepts.value.filter((item) => (item.pct_chg ?? 0) < 0).length);
const strongest = computed(() => concepts.value.find((item) => item.pct_chg != null) ?? null);
const weakest = computed(() => [...concepts.value].reverse().find((item) => item.pct_chg != null) ?? null);
const updatedAt = computed(() => {
  const raw = data.value?.updated_at;
  if (!raw) return "";
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return raw;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
});
const sessionLabel = computed(() => {
  switch (data.value?.session) {
    case "pre_market":
      return "美股盘前";
    case "regular":
      return "美股盘中";
    case "after_hours":
      return "美股盘后";
    default:
      return "美股收盘";
  }
});

function toggle(concept: UsConcept) {
  selected.value = selected.value?.name === concept.name ? null : concept;
}

async function load(force = false) {
  loading.value = true;
  error.value = "";
  try {
    data.value = await apiGet<UsConceptResponse>(`/market/us-concepts${force ? "?refresh=true" : ""}`);
    const current = selected.value?.name;
    selected.value = current ? data.value.concepts.find((item) => item.name === current) ?? null : null;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载美股概念板块失败";
  } finally {
    loading.value = false;
  }
}

function formatPct(value: number | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${numeric >= 0 ? "+" : ""}${numeric.toFixed(2)}%` : "-";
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
.concept-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.concept-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border: 1px solid #e4e9ef;
  border-radius: 14px;
  background: #fff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  cursor: pointer;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, transform 0.15s ease;
}

.concept-card:hover {
  border-color: #c9d3e0;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.08);
}

.concept-card.active {
  border-color: #0f766e;
  box-shadow: 0 0 0 2px rgba(15, 118, 110, 0.14);
}

.concept-card.flat {
  opacity: 0.55;
}

.concept-emoji {
  font-size: 22px;
  line-height: 1;
}

.concept-body {
  flex: 1;
  min-width: 0;
}

.concept-name {
  font-weight: 700;
  font-size: 15px;
  color: #18202a;
}

.concept-meta {
  font-size: 12px;
  color: #8a94a6;
  margin-top: 2px;
}

.concept-pct {
  font-weight: 800;
  font-size: 15px;
  font-variant-numeric: tabular-nums;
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

.unlisted-note {
  margin-top: 12px;
  font-size: 13px;
}

/* 手机：概念卡两列、摘要卡两列、表格缩字 */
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
  .concept-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 8px !important;
  }
  /* 卡片改成 2 行网格：emoji + 名称 + 涨跌 / 下方一行涨跌家数 */
  .concept-card {
    display: grid !important;
    grid-template-columns: auto minmax(0, 1fr) auto;
    align-items: center;
    column-gap: 6px;
    row-gap: 2px;
    padding: 8px 10px !important;
  }
  .concept-emoji {
    grid-column: 1;
    grid-row: 1;
    font-size: 16px;
  }
  .concept-body {
    display: contents;
  }
  .concept-name {
    grid-column: 2;
    grid-row: 1;
    font-size: 12.5px !important;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .concept-pct {
    font-size: 12.5px !important;
  }
  .concept-meta {
    grid-column: 2 / span 2;
    grid-row: 2;
    margin-top: 0 !important;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .concept-pct {
    grid-column: 3;
    grid-row: 1;
  }
  .section-head > button {
    width: auto !important;
    justify-self: end;
  }
  .quote-table th,
  .quote-table td {
    padding: 8px 6px !important;
    font-size: 13px !important;
  }
}
</style>

