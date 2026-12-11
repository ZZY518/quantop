<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>QDII 基金估算</h1>
          <p class="muted">
            用基金披露持仓 × 成分股行情估算净值变动 · 数据 {{ updatedAt || "-" }}
          </p>
        </div>
        <div class="segmented">
          <span class="session-chip" :class="sessionClass">{{ sessionLabel }}</span>
          <button class="secondary" @click="load(true)" :disabled="loading">{{ loading ? "刷新中" : "刷新" }}</button>
        </div>
      </div>

      <div class="index-grid">
        <div v-for="item in data?.indices ?? []" :key="item.symbol" class="index-card">
          <span>{{ item.label }}</span>
          <strong :class="valueClass(item.pct)">{{ formatPct(item.pct) }}</strong>
          <em class="muted">{{ item.symbol }}</em>
        </div>
        <div class="index-card">
          <span>汇率 USD/CNY</span>
          <strong :class="valueClass(fxPct)">{{ formatPct(fxPct) }}</strong>
          <em class="muted">{{ data?.fx?.current?.toFixed(4) || "-" }}</em>
        </div>
      </div>

      <p class="muted mode-note">{{ sessionNote }}</p>

      <p class="error" v-if="error">{{ error }}</p>
    </section>

    <section class="section">
      <div class="fund-list">
        <div
          v-for="fund in funds"
          :key="fund.code"
          class="fund-row"
          :class="{ active: selected?.code === fund.code }"
          @click="openFund(fund)"
        >
          <div class="fund-main">
            <span class="fund-name">{{ fund.name }}</span>
            <span class="session-tag" :class="sessionClass">{{ sessionLabel }}</span>
            <span class="fund-code">{{ fund.code }}</span>
            <span class="fund-badge">持仓覆盖 {{ fund.covered }}%</span>
          </div>
          <strong class="fund-pct" :class="valueClass(fund.pct)">
            {{ formatPct(fund.pct) }}
          </strong>
        </div>
      </div>

      <p class="muted section-note">
        估算基于基金最近披露的持仓（{{ funds[0]?.as_of || "-" }} 季报前十大 + 半年报/年报全量），
        未披露部分按已披露比例外推。持仓滞后于实际调仓，结果仅供参考，不构成投资建议。
      </p>
    </section>

    <section class="section" v-if="detail">
      <div class="section-head">
        <div>
          <h2>
            {{ detail.name }}
            <span class="muted detail-meta">
              估算 {{ formatPct(detail.pct) }} · 覆盖 {{ detail.covered }}% ·
              持仓 {{ detail.constituents.length }} 只
            </span>
          </h2>
        </div>
        <button class="secondary" @click="selected = null; detail = null">收起</button>
      </div>

      <div class="table-wrap">
        <table class="quote-table">
          <thead>
            <tr>
              <th>#</th>
              <th>代码</th>
              <th>名称</th>
              <th>权重</th>
              <th>最新价</th>
              <th>{{ sessionLabel }}涨跌</th>
              <th>贡献</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in detail.constituents" :key="item.symbol">
              <td class="muted">{{ index + 1 }}</td>
              <td>
                <RouterLink class="text-link" :to="`/stock/${item.symbol}`">{{ item.symbol }}</RouterLink>
              </td>
              <td>{{ item.name || "-" }}</td>
              <td class="num">{{ item.weight.toFixed(2) }}%</td>
              <td class="num">{{ item.price?.toFixed(2) ?? "-" }}</td>
              <td class="num" :class="valueClass(item.pct)">
                {{ formatPct(item.pct) }}
              </td>
              <td class="num" :class="valueClass(item.contribution)">
                {{ formatPct(item.contribution) }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { apiGet, type QdiiDetail, type QdiiFund, type QdiiFundsResponse } from "@/lib/api";

const data = ref<QdiiFundsResponse | null>(null);
const loading = ref(true);
const error = ref("");
const selected = ref<QdiiFund | null>(null);
const detail = ref<QdiiDetail | null>(null);

const funds = computed(() => data.value?.funds ?? []);
const fxPct = computed(() => data.value?.fx?.pct ?? 0);
// 时段由后端按美东时间判定，前端只负责显示对应文案
const sessionLabel = computed(() => {
  switch (data.value?.session) {
    case "pre_market":
      return "盘前";
    case "regular":
      return "盘中";
    case "after_hours":
      return "盘后";
    default:
      return "收盘";
  }
});
const sessionClass = computed(() => `session-${data.value?.session ?? "closed"}`);
const sessionNote = computed(() => {
  switch (data.value?.session) {
    case "pre_market":
      return "当前为美股盘前：用盘前价相对最近一次收盘计算，反映盘前时段的变化。";
    case "regular":
      return "当前为美股盘中：用最新成交价相对昨收计算，随行情实时变动。";
    case "after_hours":
      return "当前为美股盘后：用盘后价相对当日收盘计算，反映盘后时段的变化。";
    default:
      return "美股已收盘：用当日收盘价相对昨收计算，对应今晚披露的净值。";
  }
});
const updatedAt = computed(() => {
  const raw = data.value?.updated_at;
  if (!raw) return "";
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return raw;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
});

async function load(force = false) {
  loading.value = true;
  error.value = "";
  try {
    data.value = await apiGet<QdiiFundsResponse>(`/market/qdii-funds${force ? "?refresh=true" : ""}`);
    const current = selected.value?.code;
    selected.value = current ? data.value.funds.find((item) => item.code === current) ?? null : null;
    if (current && selected.value) await openFund(selected.value);
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载 QDII 基金失败";
  } finally {
    loading.value = false;
  }
}

async function openFund(fund: QdiiFund) {
  if (selected.value?.code === fund.code) {
    selected.value = null;
    detail.value = null;
    return;
  }
  selected.value = fund;
  detail.value = null;
  try {
    detail.value = await apiGet<QdiiDetail>(`/market/qdii-funds/${fund.code}`);
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载基金持仓失败";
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
.index-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  margin-top: 16px;
}

.index-card {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 16px;
  border: 1px solid #e4e9ef;
  border-radius: 14px;
  background: #fff;
}

.index-card span {
  font-size: 13px;
  color: #667085;
}

.index-card strong {
  font-size: 22px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.index-card em {
  font-style: normal;
  font-size: 12px;
}

.mode-note {
  margin-top: 10px;
  font-size: 13px;
}

/* 时段标签：盘前/盘中/盘后/收盘 */
.session-chip {
  display: inline-flex;
  align-items: center;
  height: 30px;
  padding: 0 12px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
}

.session-tag {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  line-height: 1.6;
  white-space: nowrap;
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

.fund-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.fund-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  border: 1px solid #e4e9ef;
  border-radius: 12px;
  background: #fff;
  cursor: pointer;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.fund-row:hover {
  border-color: #c9d3e0;
  box-shadow: 0 3px 12px rgba(15, 23, 42, 0.07);
}

.fund-row.active {
  border-color: #0f766e;
  box-shadow: 0 0 0 2px rgba(15, 118, 110, 0.14);
}

.fund-main {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.fund-name {
  font-weight: 700;
  font-size: 15px;
  color: #18202a;
}

.fund-code {
  font-size: 12px;
  color: #98a2b3;
  font-variant-numeric: tabular-nums;
}

.fund-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #f2f5f9;
  color: #667085;
}

.fund-pct {
  font-size: 17px;
  font-weight: 800;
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

/* 手机：指数卡两列，基金行压紧，按钮不铺满 */
@media (max-width: 560px) {
  .segmented {
    flex-wrap: wrap;
    width: 100%;
  }
  .segmented button {
    width: auto !important;
  }
  .index-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
    gap: 8px !important;
    margin-top: 12px;
  }
  .index-card {
    padding: 10px 12px !important;
    gap: 2px;
  }
  .index-card span {
    font-size: 12px;
  }
  .index-card strong {
    font-size: 18px;
  }
  .mode-note {
    font-size: 12px !important;
    line-height: 1.6;
  }
  .fund-row {
    padding: 12px 14px !important;
    gap: 8px !important;
  }
  .fund-main {
    flex-wrap: wrap;
    gap: 6px;
  }
  .fund-name {
    font-size: 14px;
  }
  .fund-pct {
    font-size: 18px;
  }
  .quote-table th,
  .quote-table td {
    padding: 8px 6px !important;
    font-size: 13px !important;
  }
}
</style>

