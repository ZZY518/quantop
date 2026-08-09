<template>
  <div ref="chartRef" class="chart sector-fund-chart">
    <div v-if="data.series.length === 0" class="chart-empty">暂无日内资金快照</div>
  </div>
</template>

<script setup lang="ts">
import * as echarts from "echarts";
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import type { SectorFundIntraday } from "@/lib/api";

const props = defineProps<{ data: SectorFundIntraday }>();
const chartRef = ref<HTMLDivElement | null>(null);
let chart: echarts.ECharts | null = null;

const colors = ["#d93025", "#2563eb", "#d97706", "#7c3aed", "#008f5d"];

function render() {
  if (!chartRef.value) return;
  if (!chart) chart = echarts.init(chartRef.value);
  if (props.data.series.length === 0) { chart.clear(); return; }
  const n = props.data.slots.length;
  chart.setOption({
    animation: false,
    color: colors,
    tooltip: {
      trigger: "axis",
      valueFormatter: (value: unknown) => formatAmount(value),
    },
    legend: {
      top: 0,
      left: 0,
      itemWidth: 18,
      itemHeight: 8,
      textStyle: { color: "#475467", fontSize: 12 },
    },
    grid: { left: 72, right: 26, top: 48, bottom: 42 },
    xAxis: {
      type: "category",
      data: props.data.slots,
      boundaryGap: false,
      axisTick: { show: false },
      axisLine: { lineStyle: { color: "#dce1e7" } },
      axisLabel: {
        color: "#667085",
        interval: (index: number) => {
          if (n <= 0) return false;
          const key = [0];
          for (let i = 12; i < n; i += 12) key.push(i);
          if (key[key.length - 1] !== n - 1) key.push(n - 1);
          return key.includes(index);
        },
      },
    },
    yAxis: {
      type: "value",
      scale: true,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: "#667085", formatter: (value: number) => amountAxis(value) },
      splitLine: { lineStyle: { color: "#eef1f4" } },
    },
    series: props.data.series.map((series) => ({
      name: series.sector_name,
      type: "line",
      smooth: 0.2,
      symbol: "circle",
      symbolSize: 5,
      connectNulls: false,
      lineStyle: { width: 2.5 },
      data: series.points.map((point) => numeric(point.main_net_inflow)),
      markLine: {
        silent: true,
        symbol: "none",
        label: { show: false },
        lineStyle: { color: "#98a2b3", type: "dashed" },
        data: [{ yAxis: 0 }],
      },
    })),
  });
}

function numeric(value: unknown) {
  if (value == null) return null;
  const result = Number(value);
  return Number.isFinite(result) ? result : null;
}

function amountAxis(value: number) {
  if (Math.abs(value) >= 100000000) return `${(value / 100000000).toFixed(1)}亿`;
  if (Math.abs(value) >= 10000) return `${(value / 10000).toFixed(0)}万`;
  return `${value}`;
}

function formatAmount(value: unknown) {
  const result = numeric(value);
  if (result == null) return "-";
  if (Math.abs(result) >= 100000000) return `${(result / 100000000).toFixed(2)}亿`;
  if (Math.abs(result) >= 10000) return `${(result / 10000).toFixed(2)}万`;
  return result.toFixed(2);
}

function resize() {
  chart?.resize();
}

onMounted(() => {
  render();
  window.addEventListener("resize", resize);
  const el = chartRef.value;
  if (el) {
    const ro = new ResizeObserver(() => { chart?.resize(); render(); });
    ro.observe(el);
    (window as any).__sector_chart_ro = ro;
  }
});
watch(() => props.data, render, { deep: true, flush: "post" });
onBeforeUnmount(() => {
  window.removeEventListener("resize", resize);
  chart?.dispose();
});
</script>

