<template>
  <div class="chart sector-fund-chart">
    <div ref="chartRef" class="sector-fund-chart-canvas"></div>
    <div v-if="!data.series.length" class="sector-fund-chart-empty">暂无日内资金数据</div>
  </div>
</template>

<script setup lang="ts">
import * as echarts from "echarts";
import { onBeforeUnmount, onMounted, ref, watch } from "vue";

export type SectorFundPoint = {
  main_net: number | null;
  super_net: number | null;
  big_net: number | null;
  price: number | null;
  pct_change: number | null;
};

export type SectorFundSeries = {
  board_code: string;
  board_name: string;
  board_type?: string;
  direction?: "inflow" | "outflow";
  points: (SectorFundPoint | null)[];
};

export type SectorFundChartData = {
  slots: string[];
  series: SectorFundSeries[];
};

const INFLOW_COLORS = ["#d93025", "#e8590c", "#f08c00", "#c2255c", "#a61e4d", "#e8590c", "#f76707", "#c92a2a", "#b45309", "#9c36b5"];
const OUTFLOW_COLORS = ["#00875a", "#0b7285", "#2b8a3e", "#1864ab", "#0c8599", "#37b24d", "#1c7ed6", "#099268", "#5c940d", "#087f5b"];

const props = defineProps<{ data: SectorFundChartData; visible?: number; inverse?: boolean }>();
const chartRef = ref<HTMLDivElement | null>(null);
let chart: echarts.ECharts | null = null;
let observer: ResizeObserver | null = null;

function numeric(value: unknown): number | null {
  if (value == null) return null;
  const result = Number(value);
  return Number.isFinite(result) ? result : null;
}

function amountAxis(value: number): string {
  if (Math.abs(value) >= 100000000) return `${(value / 100000000).toFixed(1)}亿`;
  if (Math.abs(value) >= 10000) return `${(value / 10000).toFixed(0)}万`;
  return `${value}`;
}

function formatAmount(value: unknown): string {
  const result = numeric(value);
  if (result == null) return "-";
  if (Math.abs(result) >= 100000000) return `${(result / 100000000).toFixed(2)}亿`;
  if (Math.abs(result) >= 10000) return `${(result / 10000).toFixed(2)}万`;
  return result.toFixed(2);
}

function pickColor(series: SectorFundSeries, index: number): string {
  const palette = series.direction === "outflow" ? OUTFLOW_COLORS : INFLOW_COLORS;
  return palette[index % palette.length];
}

function render(): void {
  const el = chartRef.value;
  if (!el) return;
  if (!chart) chart = echarts.init(el);
  if (!props.data.series.length) {
    chart.clear();
    return;
  }
  const slots = props.data.slots;
  const visible = Math.max(1, Math.min(slots.length, props.visible ?? slots.length));
  const counters = { inflow: 0, outflow: 0 };

  chart.setOption(
    {
      animation: false,
      tooltip: {
        trigger: "axis",
        valueFormatter: (value: unknown) => formatAmount(value),
      },
      legend: {
        top: 0,
        left: 0,
        type: "plain",
        itemWidth: 16,
        itemHeight: 8,
        itemGap: 10,
        textStyle: { color: "#475467", fontSize: 11 },
      },
      grid: { left: 74, right: 26, top: 76, bottom: 42 },
      xAxis: {
        type: "category",
        data: slots.slice(0, visible),
        boundaryGap: false,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: "#dce1e7" } },
        axisLabel: {
          color: "#667085",
          interval: (index: number) => {
            if (visible <= 0) return false;
            const step = Math.max(1, Math.round(visible / 6));
            return index % step === 0 || index === visible - 1;
          },
        },
      },
      yAxis: {
        type: "value",
        scale: true,
        inverse: Boolean(props.inverse),
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: "#667085", formatter: (value: number) => amountAxis(value) },
        splitLine: { lineStyle: { color: "#eef1f4" } },
      },
      series: props.data.series.map((series) => {
        const direction = series.direction === "outflow" ? "outflow" : "inflow";
        const colorIndex = counters[direction]++;
        return {
          name: series.board_name,
          type: "line",
          smooth: 0.2,
          symbol: "circle",
          symbolSize: 5,
          showSymbol: false,
          connectNulls: false,
          lineStyle: { width: 2.2, color: pickColor(series, colorIndex) },
          itemStyle: { color: pickColor(series, colorIndex) },
          data: series.points
            .slice(0, visible)
            .map((point) => (point ? numeric(point.main_net) : null)),
        };
      }),
    },
    { notMerge: true },
  );
}

function resize(): void {
  chart?.resize();
}

onMounted(() => {
  render();
  window.addEventListener("resize", resize);
  if (chartRef.value) {
    observer = new ResizeObserver(() => {
      chart?.resize();
      render();
    });
    observer.observe(chartRef.value);
  }
});

watch([() => props.data, () => props.visible], render, { deep: true, flush: "post" });

onBeforeUnmount(() => {
  window.removeEventListener("resize", resize);
  observer?.disconnect();
  chart?.dispose();
  chart = null;
});
</script>

<style scoped>
.sector-fund-chart {
  position: relative;
}

.sector-fund-chart-canvas {
  height: 100%;
  width: 100%;
}

.sector-fund-chart-empty {
  align-items: center;
  background: #ffffff;
  border: 1px dashed var(--line);
  border-radius: 8px;
  color: var(--muted);
  display: flex;
  inset: 0;
  justify-content: center;
  position: absolute;
}
</style>
