<template>
  <div class="bt page">
    <header class="bt-head">
      <div>
        <h1>{{ snap?.title || "回测报告" }}</h1>
        <p class="bt-rule">{{ snap?.rule || "" }}</p>
        <p class="bt-meta" v-if="snap">
          样本：{{ snap.symbols }} 只标的 · {{ fmt(snap.cross_count) }} 次信号 · {{ fmt(snap.base_count) }} 个交易日基准 ·
          {{ snap.since }} ~ {{ snap.until }}
        </p>
      </div>
      <select v-model="name" class="bt-select" @change="load">
        <option value="macd_cross">MACD 金叉 · 全市场（520 只）</option>
        <option value="macd_cross_demo">MACD 金叉 · 8 只样本票</option>
      </select>
    </header>

    <p class="bt-error" v-if="error">{{ error }}</p>

    <section class="bt-cards" v-if="snap">
      <div class="bt-card" v-for="c in headline" :key="c.label">
        <span class="bt-card-label">{{ c.label }}</span>
        <strong class="bt-card-value" :class="c.tone">{{ c.value }}</strong>
        <span class="bt-card-sub">{{ c.sub }}</span>
      </div>
    </section>

    <section class="bt-panel" v-if="snap">
      <h2>条件对比 · 10 日后上涨占比</h2>
      <div class="bt-rows">
        <div class="bt-row" v-for="g in snap.groups" :key="g.name">
          <span class="bt-row-name">{{ g.name }}</span>
          <span class="bt-row-n">{{ fmt(g.n) }} 次</span>
          <span class="bt-bar">
            <i :style="{ width: Math.min(100, (g.win10 / 60) * 100) + '%' }" :class="{ base: g.name.startsWith('基准') }"></i>
          </span>
          <span class="bt-row-win">{{ g.win10.toFixed(1) }}%</span>
          <span class="bt-row-ex" :class="g.excess10 > 0 ? 'up' : 'down'">{{ g.excess10 > 0 ? "+" : "" }}{{ g.excess10.toFixed(2) }}pp</span>
        </div>
      </div>
      <p class="bt-note">超额 = 个股 10 日收益 − 当日全市场平均</p>
    </section>

    <section class="bt-panel" v-if="snap">
      <h2>逐年稳定性 · 金叉 vs 基准</h2>
      <div ref="chartRef" class="bt-chart"></div>
    </section>

    <section class="bt-panel" v-if="snap && snap.by_symbol && snap.by_symbol.length">
      <h2>个股明细 · 每只票各自的金叉表现</h2>
      <table class="bt-table">
        <thead>
          <tr><th>标的</th><th>金叉次数</th><th>10 日胜率</th><th>10 日平均</th><th>超额</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in snap.by_symbol" :key="row.symbol">
            <td>{{ row.name }} <span class="bt-code">{{ row.symbol }}</span></td>
            <td>{{ row.n }}</td>
            <td>{{ row.win10.toFixed(1) }}%</td>
            <td>{{ row.mean10 > 0 ? "+" : "" }}{{ row.mean10.toFixed(2) }}%</td>
            <td :class="row.excess10 > 0 ? 'up' : 'down'">{{ row.excess10 > 0 ? "+" : "" }}{{ row.excess10.toFixed(2) }}pp</td>
          </tr>
        </tbody>
      </table>
    </section>

    <ul class="bt-notes" v-if="snap">
      <li v-for="n in snap.notes" :key="n">{{ n }}</li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from "vue";
import * as echarts from "echarts";

type Group = { name: string; n: number; win10: number; mean10: number; excess10: number };
type BySymbol = { symbol: string; name: string; n: number; win10: number; mean10: number; excess10: number };
type Yearly = { year: string; n: number; cross_win: number; base_win: number; cross_mean: number; base_mean: number };
type Snap = {
  title: string;
  rule: string;
  since: string;
  until: string;
  symbols: number;
  cross_count: number;
  base_count: number;
  groups: Group[];
  yearly: Yearly[];
  by_symbol?: BySymbol[];
  scope?: string;
  notes: string[];
};

const name = ref("macd_cross");
const snap = ref<Snap | null>(null);
const error = ref("");
const chartRef = ref<HTMLDivElement | null>(null);
let chart: echarts.ECharts | null = null;

const fmt = (n: number): string => n.toLocaleString("zh-CN");

const headline = computed(() => {
  const s = snap.value;
  if (!s) return [];
  const base = s.groups.find((g) => g.name.startsWith("基准"));
  const cross = s.groups.find((g) => g.name.includes("全部"));
  if (!base || !cross) return [];
  return [
    { label: "MACD 金叉次数", value: fmt(cross.n), sub: `${s.symbols} 只标的 · ${s.since} 起`, tone: "" },
    { label: "金叉后 10 日胜率", value: `${cross.win10.toFixed(1)}%`, sub: `基准 ${base.win10.toFixed(1)}%`, tone: cross.win10 > base.win10 ? "up" : "down" },
    { label: "相对基准超额", value: `${cross.excess10 > 0 ? "+" : ""}${cross.excess10.toFixed(2)}pp`, sub: "扣掉当日全市场平均", tone: cross.excess10 > 0 ? "up" : "down" },
    { label: "对照组样本", value: fmt(base.n), sub: "所有标的 × 所有交易日", tone: "" },
  ];
});

function drawChart(): void {
  if (!snap.value || !chartRef.value) return;
  if (!chart) chart = echarts.init(chartRef.value);
  const ys = snap.value.yearly;
  chart.setOption({
    grid: { left: 44, right: 16, top: 40, bottom: 32 },
    legend: { data: ["金叉", "基准"], top: 6, textStyle: { fontSize: 12 } },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: ys.map((y) => y.year), axisLabel: { fontSize: 11 } },
    yAxis: { type: "value", min: 30, max: 70, axisLabel: { formatter: "{value}%" } },
    series: [
      { name: "金叉", type: "bar", data: ys.map((y) => y.cross_win), itemStyle: { color: "#3B7BFF", borderRadius: [4, 4, 0, 0] }, barMaxWidth: 16 },
      { name: "基准", type: "bar", data: ys.map((y) => y.base_win), itemStyle: { color: "#B9C6D8", borderRadius: [4, 4, 0, 0] }, barMaxWidth: 16 },
    ],
  });
}

async function load(): Promise<void> {
  error.value = "";
  try {
    const resp = await fetch(`/api/backtest/snapshots/${name.value}`);
    if (!resp.ok) throw new Error(`加载失败（${resp.status}）`);
    snap.value = (await resp.json()) as Snap;
    await nextTick();
    drawChart();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载失败";
  }
}

onMounted(load);
</script>

<style scoped>
.bt { display: flex; flex-direction: column; gap: 16px; }
.bt-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.bt-head h1 { font-size: 20px; margin: 0 0 6px; }
.bt-rule { margin: 0; color: #475467; font-size: 13px; }
.bt-meta { margin: 4px 0 0; color: #98a2b3; font-size: 12px; }
.bt-select { height: 32px; border: 1px solid #e4e9ef; border-radius: 8px; padding: 0 8px; background: #fff; }
.bt-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }
.bt-card { background: #fff; border: 1px solid #e4e9ef; border-radius: 14px; padding: 14px 16px; display: flex; flex-direction: column; gap: 6px; }
.bt-card-label { color: #667085; font-size: 12px; }
.bt-card-value { font-size: 26px; font-weight: 800; color: #1f2937; }
.bt-card-value.up { color: #e0403f; }
.bt-card-value.down { color: #0f9960; }
.bt-card-sub { color: #98a2b3; font-size: 12px; }
.bt-panel { background: #fff; border: 1px solid #e4e9ef; border-radius: 14px; padding: 16px; }
.bt-panel h2 { font-size: 15px; margin: 0 0 12px; }
.bt-rows { display: flex; flex-direction: column; gap: 10px; }
.bt-row { display: grid; grid-template-columns: 200px 90px 1fr 70px 80px; align-items: center; gap: 10px; font-size: 13px; }
.bt-row-name { color: #344054; }
.bt-row-n { color: #98a2b3; text-align: right; }
.bt-row-win { font-weight: 700; text-align: right; }
.bt-row-ex { text-align: right; font-variant-numeric: tabular-nums; }
.bt-row-ex.up { color: #e0403f; }
.bt-row-ex.down { color: #0f9960; }
.bt-bar { height: 12px; background: #eef2f6; border-radius: 6px; overflow: hidden; }
.bt-bar i { display: block; height: 100%; background: #3b7bff; border-radius: 6px; }
.bt-bar i.base { background: #b9c6d8; }
.bt-note { margin: 12px 0 0; color: #98a2b3; font-size: 12px; }
.bt-chart { width: 100%; height: 240px; }
.bt-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.bt-table th { text-align: right; color: #667085; font-weight: 600; padding: 6px 8px; border-bottom: 1px solid #eef2f6; }
.bt-table th:first-child, .bt-table td:first-child { text-align: left; }
.bt-table td { text-align: right; padding: 7px 8px; border-bottom: 1px solid #f4f6f9; font-variant-numeric: tabular-nums; }
.bt-table td.up { color: #e0403f; }
.bt-table td.down { color: #0f9960; }
.bt-code { color: #98a2b3; font-size: 11px; margin-left: 4px; }
.bt-notes { margin: 0; padding-left: 18px; color: #98a2b3; font-size: 12px; }
.bt-error { color: #d92d20; }
@media (max-width: 720px) {
  .bt-row { grid-template-columns: 1fr 70px; grid-template-areas: none; row-gap: 4px; }
  .bt-row > span:nth-child(n + 3) { grid-column: 1 / -1; }
}
</style>
