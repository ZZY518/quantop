<template>
  <div class="bt page">
    <header class="bt-head">
      <div>
        <h1>{{ title }}</h1>
        <p class="bt-rule">{{ snap ? plainRule(snap.rule) : "" }}</p>
        <p class="bt-meta" v-if="snap">
          测了 {{ snap.symbols }} 只票 · 共出现 {{ fmt(snap.cross_count) }} 次金叉 · 区间 {{ snap.since }} ~ {{ snap.until }}
        </p>
      </div>
      <div class="bt-tools">
        <select v-model="name" class="bt-select" @change="load">
          <option value="macd_cross_demo">8 只大票（看得清）</option>
          <option value="macd_cross">520 只票（全市场）</option>
          <option v-if="customName" :value="customName">{{ customLabel }}</option>
        </select>
        <div class="bt-custom">
          <input
            v-model.trim="customInput"
            class="bt-input"
            placeholder="输入代码或名称：600519.SH、贵州茅台"
            @keydown.enter="runCustom"
          />
          <button :disabled="running" @click="runCustom">{{ running ? "回测中…" : "回测我的票" }}</button>
        </div>
        <p class="bt-hint" v-if="customNote">{{ customNote }}</p>
      </div>
    </header>

    <p class="bt-error" v-if="error">{{ error }}</p>

    <!-- 一句话结论 -->
    <section class="bt-verdict" v-if="verdict" :class="verdict.tone">
      <span class="bt-verdict-tag">{{ verdict.tag }}</span>
      <h2>{{ verdict.title }}</h2>
      <p>{{ verdict.detail }}</p>
    </section>

    <!-- 三个大白话数字 -->
    <section class="bt-cards" v-if="snap && base && cross">
      <div class="bt-card">
        <span class="bt-card-label">一共出现多少次金叉</span>
        <strong class="bt-card-value">{{ fmt(cross.n) }} 次</strong>
        <span class="bt-card-sub">{{ snap.symbols }} 只票 · 十几年加起来</span>
      </div>
      <div class="bt-card">
        <span class="bt-card-label">金叉后 10 天，赚钱的概率</span>
        <strong class="bt-card-value up">{{ cross.win10.toFixed(1) }}%</strong>
        <span class="bt-card-sub">买进去放 10 个交易日</span>
      </div>
      <div class="bt-card">
        <span class="bt-card-label">随便挑一天买，赚钱的概率</span>
        <strong class="bt-card-value">{{ base.win10.toFixed(1) }}%</strong>
        <span class="bt-card-sub">这是对照组，用来比较</span>
      </div>
      <div class="bt-card">
        <span class="bt-card-label">金叉比随便买强多少</span>
        <strong class="bt-card-value" :class="cross.win10 >= base.win10 ? 'up' : 'down'">
          {{ signed(cross.win10 - base.win10, 1) }} 个百分点
        </strong>
        <span class="bt-card-sub">{{ Math.abs(cross.win10 - base.win10) <= 1 ? "基本等于没差别" : "有差别，但不大" }}</span>
      </div>
    </section>

    <!-- 金叉前 5 日涨幅 -->
    <section class="bt-panel" v-if="snap && snap.prior5">
      <h2>金叉之前，股票已经涨了多少？</h2>
      <p class="bt-hint">
        金叉日前 5 个交易日：平均 <b>{{ signed(snap.prior5.mean, 2) }}%</b>、
        中位 {{ signed(snap.prior5.median, 2) }}%，有 <b>{{ snap.prior5.positive.toFixed(1) }}%</b> 的金叉之前 5 天是涨的
        （随便挑一天，这个比例是 {{ snap.prior5.base_positive.toFixed(1) }}%）。
      </p>
      <div class="bt-prior">
        <div class="bt-prior-row">
          <span>四分位</span>
          <span>25% 分位 {{ signed(snap.prior5.p25, 2) }}% · 75% 分位 {{ signed(snap.prior5.p75, 2) }}%</span>
        </div>
        <div class="bt-prior-row">
          <span>基准（全部交易日）</span>
          <span>平均 {{ signed(snap.prior5.base_mean, 2) }}%</span>
        </div>
      </div>
      <table class="bt-table">
        <thead>
          <tr><th>金叉前 5 日涨幅</th><th>出现次数</th><th>占比</th><th>金叉后 10 日胜率</th><th>平均</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in snap.prior5.buckets" :key="row.label">
            <td>{{ row.label }}</td>
            <td>{{ fmt(row.n) }}</td>
            <td>{{ row.share.toFixed(1) }}%</td>
            <td :class="row.win10 >= 50 ? 'up' : 'down'">{{ row.win10.toFixed(1) }}%</td>
            <td :class="row.mean10 >= 0 ? 'up' : 'down'">{{ signed(row.mean10, 2) }}%</td>
          </tr>
        </tbody>
      </table>
      <p class="bt-note">
        十次金叉里八九次，前面已经涨了几天。所以金叉更像是「涨了一段之后的确认标记」，不是抄底信号。
      </p>
    </section>

    <!-- 加条件有用吗 -->
    <section class="bt-panel" v-if="snap">
      <h2>那么，加上那些“条件”有用吗？</h2>
      <p class="bt-hint">横条越长 = 赚钱概率越高；灰色那条是“随便买”的对照线。</p>
      <div class="bt-rows">
        <div class="bt-row" v-for="g in plainGroups" :key="g.name">
          <span class="bt-row-name">{{ g.label }}</span>
          <span class="bt-row-n">{{ fmt(g.n) }} 次</span>
          <span class="bt-bar">
            <i :style="{ width: Math.min(100, (g.win10 / 65) * 100) + '%' }" :class="{ base: g.isBase }"></i>
            <b class="bt-bar-mark" v-if="base" :style="{ left: Math.min(100, (base.win10 / 65) * 100) + '%' }"></b>
          </span>
          <span class="bt-row-win">{{ g.win10.toFixed(1) }}%</span>
          <span class="bt-row-tag" :class="g.tone">{{ g.tag }}</span>
        </div>
      </div>
      <p class="bt-note">“随便买”的对照线 = {{ base ? base.win10.toFixed(1) : "-" }}%。凡是贴着这条线、甚至比它低的，都说明这个条件没帮上忙。</p>
    </section>

    <!-- 逐年 -->
    <section class="bt-panel" v-if="snap">
      <h2>换个角度看：每一年的表现（蓝色 = 金叉，灰色 = 随便买）</h2>
      <div ref="chartRef" class="bt-chart"></div>
      <p class="bt-note">如果金叉真的有用，蓝柱应该年年都在灰柱上面。图上没有这回事。</p>
    </section>

    <!-- 个股明细 -->
    <section class="bt-panel" v-if="snap && snap.by_symbol && snap.by_symbol.length">
      <h2>每只票各自的表现（差别其实很大）</h2>
      <table class="bt-table">
        <thead>
          <tr><th>票</th><th>金叉几次</th><th>赚钱概率</th><th>平均涨跌</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in snap.by_symbol" :key="row.symbol">
            <td>{{ row.name }}</td>
            <td>{{ row.n }}</td>
            <td :class="row.win10 >= 50 ? 'up' : 'down'">{{ row.win10.toFixed(1) }}%</td>
            <td :class="row.mean10 >= 0 ? 'up' : 'down'">{{ signed(row.mean10, 2) }}%</td>
          </tr>
        </tbody>
      </table>
      <p class="bt-note">
        有的票 48%，有的票 58%——单看一只票很容易得出相反的结论，所以要看多只票一起的结果。
      </p>
    </section>

    <!-- 名词解释 -->
    <section class="bt-panel" v-if="snap">
      <h2>看不懂的词，点开看人话版</h2>
      <details class="bt-faq">
        <summary>金叉是什么？</summary>
        <p>MACD 这个指标里有两条线（DIF、DEA）。短线从下往上穿过长线，就叫“金叉”，很多人把它当成“要涨了”的信号。</p>
      </details>
      <details class="bt-faq">
        <summary>为什么要和“随便买”比？</summary>
        <p>因为股票长期看是往上走的。如果只在“金叉”那几天买赚钱概率是 51%，但随便哪天买也有 50%，那金叉就没带来额外好处。所以必须有一个对照组，不然数字看着漂亮其实没用。</p>
      </details>
      <details class="bt-faq">
        <summary>“个百分点”是什么意思？</summary>
        <p>就是两个百分比直接相减。51% 和 50% 差 1 个百分点。差 1 个点基本等于观察到的随机波动，别当回事。</p>
      </details>
      <details class="bt-faq">
        <summary>“买进去放 10 天”是让我第 10 天再买吗？</summary>
        <p>不是。是以金叉当天收盘价为起点，看后面第 10 个交易日的价格。它只是个“观察窗口”，用来看这个信号之后一段时间表现如何。</p>
      </details>
      <details class="bt-faq">
        <summary>这些数据哪来的、能复算吗？</summary>
        <p>{{ snap.symbols }} 只股票的前复权日线，{{ snap.since }} 到 {{ snap.until }}；对照组样本 {{ fmt(snap.base_count) }} 个（每只票每一天都算一个）。脚本在项目 scripts/backtest_macd_cross.py，快照在 data/backtest/。</p>
      </details>
      <p class="bt-notes" v-for="n in snap.notes" :key="n">{{ n }}</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from "vue";
import * as echarts from "echarts";

type Group = { name: string; n: number; win10: number; mean10: number; excess10: number };
type Yearly = { year: string; n: number; cross_win: number; base_win: number; cross_mean: number; base_mean: number };
type BySymbol = { symbol: string; name: string; n: number; win10: number; mean10: number; excess10: number };
type Prior5Bucket = { label: string; n: number; share: number; win10: number; mean10: number };
type Prior5 = {
  n: number;
  mean: number;
  median: number;
  positive: number;
  p25: number;
  p75: number;
  base_mean: number;
  base_positive: number;
  buckets: Prior5Bucket[];
};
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
  prior5?: Prior5;
  notes: string[];
};

const name = ref("macd_cross_demo");
const customInput = ref("");
const customName = ref("");
const customLabel = ref("");
const customNote = ref("");
const running = ref(false);
const snap = ref<Snap | null>(null);
const error = ref("");
const chartRef = ref<HTMLDivElement | null>(null);
let chart: echarts.ECharts | null = null;

const fmt = (n: number): string => n.toLocaleString("zh-CN");
const signed = (v: number, digits: number): string => `${v > 0 ? "+" : ""}${v.toFixed(digits)}`;

const title = computed(() => {
  const s = snap.value;
  if (!s) return "MACD 金叉有用吗？";
  return `MACD 金叉有用吗？拿 ${s.symbols} 只票算一遍`;
});

const plainRule = (rule: string): string => "做法：金叉当天收盘买进去，放 10 个交易日，看赚不赚钱";

const base = computed(() => snap.value?.groups.find((g) => g.name.startsWith("基准")) ?? null);
const cross = computed(() => snap.value?.groups.find((g) => g.name.includes("全部")) ?? null);

const verdict = computed(() => {
  const b = base.value;
  const c = cross.value;
  if (!b || !c) return null;
  const diff = c.win10 - b.win10;
  const same = Math.abs(diff) <= 1;
  return {
    tone: same ? "neutral" : diff > 0 ? "good" : "bad",
    tag: same ? "结论" : diff > 0 ? "有一点用" : "没用",
    title: same
      ? `MACD 金叉基本没用：${c.win10.toFixed(1)}% vs 随便买 ${b.win10.toFixed(1)}%`
      : `MACD 金叉比随便买${diff > 0 ? "强" : "弱"} ${Math.abs(diff).toFixed(1)} 个百分点`,
    detail: `一共 ${fmt(c.n)} 次金叉，金叉后 10 天赚钱的概率 ${c.win10.toFixed(1)}%；同样放 10 天、随便挑一天买是 ${b.win10.toFixed(1)}%。差 ${Math.abs(diff).toFixed(1)} 个百分点，${same ? "也就是抛硬币的水平。" : "差距不大，别当稳赚的信号。"}`,
  };
});

const prettyLabel = (raw: string): string => {
  if (raw.startsWith("基准")) return "随便挑一天买（对照组）";
  if (raw.includes("零轴上方 + 放量")) return "金叉 + 在零轴上方 + 当天放量";
  if (raw.includes("零轴上方")) return "金叉 + 在零轴上方";
  if (raw.includes("量比")) return "金叉 + 当天放量";
  if (raw.includes("60 日线")) return "金叉 + 站上 60 日线";
  if (raw.includes("MA20 上行")) return "金叉 + 20 日线向上";
  if (raw.includes("全部")) return "只要金叉就买";
  return raw;
};

const plainGroups = computed(() => {
  const s = snap.value;
  const b = base.value;
  if (!s) return [];
  return s.groups.map((g) => {
    const isBase = g.name.startsWith("基准");
    const diff = b ? g.win10 - b.win10 : 0;
    let tag = "没差别";
    let tone = "same";
    if (isBase) {
      tag = "对照";
      tone = "base";
    } else if (diff >= 1.5) {
      tag = `好 ${diff.toFixed(1)} 个点`;
      tone = "better";
    } else if (diff <= -1.5) {
      tag = `差 ${Math.abs(diff).toFixed(1)} 个点`;
      tone = "worse";
    }
    return { name: g.name, label: prettyLabel(g.name), n: g.n, win10: g.win10, isBase, tag, tone };
  });
});

function drawChart(): void {
  if (!snap.value || !chartRef.value) return;
  if (!chart) chart = echarts.init(chartRef.value);
  const ys = snap.value.yearly;
  chart.setOption({
    grid: { left: 40, right: 12, top: 40, bottom: 28 },
    legend: { data: ["金叉后买", "随便买"], top: 6, textStyle: { fontSize: 12 } },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: ys.map((y) => y.year), axisLabel: { fontSize: 11 } },
    yAxis: { type: "value", min: 30, max: 70, axisLabel: { formatter: "{value}%" } },
    series: [
      {
        name: "金叉后买",
        type: "bar",
        data: ys.map((y) => y.cross_win),
        itemStyle: { color: "#3B7BFF", borderRadius: [4, 4, 0, 0] },
        barMaxWidth: 16,
      },
      {
        name: "随便买",
        type: "bar",
        data: ys.map((y) => y.base_win),
        itemStyle: { color: "#C3CEDD", borderRadius: [4, 4, 0, 0] },
        barMaxWidth: 16,
      },
    ],
  });
  chart.resize();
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

async function runCustom(): Promise<void> {
  const input = customInput.value.trim();
  if (!input) {
    error.value = "先输入代码或名称，如 600519.SH、贵州茅台";
    return;
  }
  running.value = true;
  error.value = "";
  customNote.value = "";
  try {
    const resp = await fetch("/api/backtest/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symbols: input }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data?.detail || `回测失败（${resp.status}）`);
    snap.value = data.snapshot as Snap;
    name.value = data.name;
    customName.value = data.name;
    customLabel.value = `自定义：${data.resolved.join("、")}`;
    customNote.value = data.unmatched?.length ? `没找到：${data.unmatched.join("、")}` : "";
    await nextTick();
    drawChart();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "回测失败";
  } finally {
    running.value = false;
  }
}

onMounted(load);
</script>

<style scoped>
.bt { display: flex; flex-direction: column; gap: 16px; }
.bt-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.bt-tools { display: flex; flex-direction: column; align-items: flex-end; gap: 8px; }
.bt-custom { display: flex; gap: 8px; }
.bt-input { width: 240px; height: 34px; border: 1px solid #e4e9ef; border-radius: 8px; padding: 0 10px; font-size: 13px; }
.bt-custom button { height: 34px; border: none; border-radius: 8px; padding: 0 14px; background: #3b7bff; color: #fff; font-size: 13px; font-weight: 600; cursor: pointer; }
.bt-custom button:disabled { opacity: 0.6; cursor: default; }
.bt-head h1 { font-size: 21px; margin: 0 0 6px; }
.bt-rule { margin: 0; color: #475467; font-size: 13px; }
.bt-meta { margin: 4px 0 0; color: #98a2b3; font-size: 12px; }
.bt-select { height: 34px; border: 1px solid #e4e9ef; border-radius: 8px; padding: 0 8px; background: #fff; }

.bt-verdict { border-radius: 16px; padding: 18px 20px; border: 1px solid #e4e9ef; background: #f8fafc; }
.bt-verdict.neutral { background: #f6f8fb; }
.bt-verdict.good { background: #fff5f5; border-color: #ffd9d9; }
.bt-verdict.bad { background: #f2fbf5; border-color: #cdebd8; }
.bt-verdict-tag { display: inline-block; font-size: 12px; font-weight: 700; color: #667085; background: #fff; border: 1px solid #e4e9ef; border-radius: 999px; padding: 2px 10px; }
.bt-verdict h2 { margin: 10px 0 6px; font-size: 22px; line-height: 1.35; }
.bt-verdict p { margin: 0; color: #475467; font-size: 14px; line-height: 1.6; }

.bt-prior { display: flex; flex-direction: column; gap: 6px; margin: 10px 0 12px; }
.bt-prior-row { display: flex; justify-content: space-between; gap: 12px; font-size: 13px; color: #475467; }
.bt-prior-row span:first-child { color: #98a2b3; }

.bt-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
.bt-card { background: #fff; border: 1px solid #e4e9ef; border-radius: 14px; padding: 14px 16px; display: flex; flex-direction: column; gap: 6px; }
.bt-card-label { color: #667085; font-size: 12.5px; }
.bt-card-value { font-size: 27px; font-weight: 800; color: #1f2937; }
.bt-card-value.up { color: #e0403f; }
.bt-card-value.down { color: #0f9960; }
.bt-card-sub { color: #98a2b3; font-size: 12px; }

.bt-panel { background: #fff; border: 1px solid #e4e9ef; border-radius: 14px; padding: 16px; }
.bt-panel h2 { font-size: 16px; margin: 0 0 10px; }
.bt-hint { margin: 0 0 12px; color: #667085; font-size: 13px; }
.bt-rows { display: flex; flex-direction: column; gap: 10px; }
.bt-row { display: grid; grid-template-columns: 230px 78px 1fr 62px 92px; align-items: center; gap: 10px; font-size: 13.5px; }
.bt-row-name { color: #344054; }
.bt-row-n { color: #98a2b3; text-align: right; }
.bt-row-win { font-weight: 800; text-align: right; font-size: 15px; }
.bt-bar { position: relative; height: 14px; background: #eef2f6; border-radius: 7px; }
.bt-bar i { display: block; height: 100%; background: #3b7bff; border-radius: 7px; }
.bt-bar i.base { background: #c3cedd; }
.bt-bar-mark { position: absolute; top: -3px; width: 2px; height: 20px; background: #98a2b3; }
.bt-row-tag { text-align: right; font-size: 12.5px; font-weight: 700; }
.bt-row-tag.same { color: #98a2b3; }
.bt-row-tag.base { color: #98a2b3; }
.bt-row-tag.better { color: #e0403f; }
.bt-row-tag.worse { color: #0f9960; }
.bt-note { margin: 12px 0 0; color: #98a2b3; font-size: 12.5px; line-height: 1.6; }
.bt-chart { width: 100%; height: 250px; }

.bt-table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
.bt-table th { text-align: right; color: #667085; font-weight: 600; padding: 6px 8px; border-bottom: 1px solid #eef2f6; }
.bt-table th:first-child, .bt-table td:first-child { text-align: left; }
.bt-table td { text-align: right; padding: 8px; border-bottom: 1px solid #f4f6f9; font-variant-numeric: tabular-nums; }
.bt-table td.up { color: #e0403f; }
.bt-table td.down { color: #0f9960; }

.bt-faq { border-top: 1px solid #f1f4f8; padding: 8px 0; font-size: 13.5px; }
.bt-faq summary { cursor: pointer; font-weight: 700; color: #344054; }
.bt-faq p { margin: 8px 0 2px; color: #475467; line-height: 1.65; }
.bt-notes { margin: 6px 0 0; color: #b0b8c4; font-size: 11.5px; }
.bt-error { color: #d92d20; }

@media (max-width: 760px) {
  .bt-row { grid-template-columns: 1fr 84px; row-gap: 6px; }
  .bt-row > span:nth-child(3),
  .bt-row > span:nth-child(4) { grid-column: 1 / 2; }
  .bt-row > span:nth-child(5) { grid-column: 2 / 3; text-align: right; }
  .bt-bar { grid-column: 1 / -1; }
}
</style>
