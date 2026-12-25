<template>
  <div class="sf-render-page">
    <div class="canvas-wrap">
      <canvas ref="canvasEl" width="1080" height="1920"></canvas>
    </div>
    <p v-if="!renderMode" class="hint">{{ hint }}</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { apiGet } from "@/lib/api";

type RawSeries = {
  board_code: string;
  board_name: string;
  board_type: string;
  pct_change?: number | null;
  main_net: number | null;
  hot?: boolean;
  watch?: boolean;
  points: (number | null)[];
};

type RawVideoData = {
  trade_date: string | null;
  session: string;
  minute: string | null;
  slots: string[];
  inflow: RawSeries[];
  outflow: RawSeries[];
};

type Series = {
  board_code: string;
  board_name: string;
  pct_change: number | null;
  hot: boolean;
  watch: boolean;
  points: (number | null)[]; // 单位：亿
};

const W = 1080;
const H = 1920;
const FONT = '"Microsoft YaHei", "PingFang SC", "Helvetica Neue", Arial, sans-serif';

const THEMES = {
  dark: {
    bgTop: "#0d1b31",
    bgMid: "#0a1220",
    bgBottom: "#060b14",
    panel: "rgba(23, 37, 58, 0.86)",
    panelEdge: "rgba(120, 160, 210, 0.22)",
    text: "#f3f7fd",
    muted: "#8b9ab3",
    grid: "rgba(120, 160, 210, 0.16)",
    axis: "rgba(120, 160, 210, 0.34)",
    inflow: ["#ff5a5f", "#ff8a3d", "#ffb02e", "#ff6b9d", "#ffd666", "#e8590c", "#ff7875", "#f7a072", "#e64980", "#d9480f"],
    outflow: ["#2ad3a0", "#3fd0d4", "#74d13c", "#4dabf7", "#38d9a9", "#a9e34b", "#63e6be", "#00b8d9", "#5c940d", "#12b886"],
  },
  light: {
    bgTop: "#ffffff",
    bgMid: "#f5f8fc",
    bgBottom: "#e9eff7",
    panel: "rgba(255, 255, 255, 0.94)",
    panelEdge: "rgba(15, 23, 42, 0.10)",
    text: "#14213d",
    muted: "#64748b",
    grid: "rgba(20, 33, 61, 0.10)",
    axis: "rgba(20, 33, 61, 0.24)",
    inflow: ["#d93025", "#e8590c", "#f08c00", "#c2255c", "#a61e4d", "#b45309", "#e64980", "#c92a2a", "#9c36b5", "#a14200"],
    outflow: ["#00875a", "#0b7285", "#2b8a3e", "#1864ab", "#099268", "#5c940d", "#1c7ed6", "#087f5b", "#0c8599", "#37b24d"],
  },
} as const;

const canvasEl = ref<HTMLCanvasElement | null>(null);
const renderMode = ref(false);
const hint = ref("板块资金流视频渲染页（1080×1920）。");

let themeKey: keyof typeof THEMES = "light";
let seconds = 30;
let top = 10;
let session = "pm";
let tradeDate = "";
let slots: string[] = [];
let animateFrom = "09:30";
let inflow: Series[] = [];
let outflow: Series[] = [];
let ready = false;

function clamp(value: number, low: number, high: number): number {
  return Math.min(high, Math.max(low, value));
}

function ease(value: number): number {
  // 起步就动（easeOut），不要先憋着
  return 1 - Math.pow(1 - value, 2);
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + w - radius, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
  ctx.lineTo(x + w, y + h - radius);
  ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
  ctx.lineTo(x + radius, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
}

function formatYi(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1) return `${value.toFixed(1)}亿`;
  return `${(value * 10000).toFixed(0)}万`;
}

/** 带符号净额（参考东财/雪球样式：流入 +23.21亿、流出 -51.40亿） */
function formatSignedYi(value: number): string {
  const abs = Math.abs(value);
  const sign = value >= 0 ? "+" : "-";
  if (abs >= 1) return `${sign}${abs.toFixed(2)}亿`;
  return `${sign}${(abs * 10000).toFixed(0)}万`;
}

function parseQuery(): void {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  themeKey = params.get("theme") === "dark" ? "dark" : "light";
  session = params.get("session") === "am" ? "am" : "pm";
  seconds = clamp(Number(params.get("video_seconds") || (session === "am" ? 10 : 20)), 8, 120);
  top = clamp(Number(params.get("top") || 10), 1, 15);
  tradeDate = params.get("trade_date") || "";
}

function normalize(list: RawSeries[]): Series[] {
  return list.slice(0, top + 5).map((item) => ({
    board_code: item.board_code,
    board_name: item.board_name,
    pct_change: item.pct_change ?? null,
    hot: Boolean(item.hot),
    watch: Boolean(item.watch),
    points: item.points.map((value) => (value == null || !Number.isFinite(value) ? null : value / 100000000)),
  }));
}

async function loadData(): Promise<void> {
  const query = new URLSearchParams({ session, top: String(top) });
  if (tradeDate) query.set("trade_date", tradeDate);
  const data = await apiGet<RawVideoData>(`/market/sector-funds/video-data?${query.toString()}`);
  slots = data.slots || [];
  inflow = normalize(data.inflow || []);
  outflow = normalize(data.outflow || []);
  session = data.session === "am" ? "am" : "pm";
  tradeDate = data.trade_date || tradeDate;
  animateFrom = (data as unknown as { animate_from?: string }).animate_from || (session === "am" ? "09:30" : "11:30");
  ready = slots.length > 0;
}

function drawBackground(ctx: CanvasRenderingContext2D, theme: (typeof THEMES)[keyof typeof THEMES]): void {
  const gradient = ctx.createLinearGradient(0, 0, 0, H);
  gradient.addColorStop(0, theme.bgTop);
  gradient.addColorStop(0.55, theme.bgMid);
  gradient.addColorStop(1, theme.bgBottom);
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, W, H);

  const glow = ctx.createRadialGradient(W * 0.5, -120, 60, W * 0.5, -120, 900);
  glow.addColorStop(0, themeKey === "dark" ? "rgba(64,140,255,0.22)" : "rgba(64,140,255,0.10)");
  glow.addColorStop(1, "rgba(64,140,255,0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, W, 700);

  // 细网格
  ctx.save();
  ctx.strokeStyle = themeKey === "dark" ? "rgba(120,160,210,0.05)" : "rgba(20,33,61,0.04)";
  ctx.lineWidth = 1;
  for (let x = 0; x <= W; x += 60) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, H);
    ctx.stroke();
  }
  for (let y = 0; y <= H; y += 60) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(W, y);
    ctx.stroke();
  }
  ctx.restore();

  // 四角暗角
  const vignette = ctx.createRadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, H * 0.78);
  vignette.addColorStop(0, "rgba(0,0,0,0)");
  vignette.addColorStop(1, themeKey === "dark" ? "rgba(0,0,0,0.45)" : "rgba(15,23,42,0.10)");
  ctx.fillStyle = vignette;
  ctx.fillRect(0, 0, W, H);
}

function drawHeader(
  ctx: CanvasRenderingContext2D,
  theme: (typeof THEMES)[keyof typeof THEMES],
  alpha: number,
): void {
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.textAlign = "center";
  ctx.fillStyle = theme.text;
  ctx.font = `700 64px ${FONT}`;
  ctx.fillText("板块资金流向", W / 2, 132);

  const sessionLabel = session === "am" ? "午盘 11:30" : "收盘 15:00";
  const suffix = `  ·  ${sessionLabel}`;
  // 日期单独放大加粗，跟盘别小字连在一起
  ctx.font = `800 48px ${FONT}`;
  const dateText = tradeDate || "";
  const dateWidth = ctx.measureText(dateText).width;
  ctx.font = `600 30px ${FONT}`;
  const suffixWidth = ctx.measureText(suffix).width;
  const startX = (W - (dateWidth + suffixWidth)) / 2;

  ctx.textAlign = "left";
  ctx.font = `800 48px ${FONT}`;
  ctx.fillStyle = theme.text;
  ctx.fillText(dateText, startX, 202);
  ctx.font = `600 30px ${FONT}`;
  ctx.fillStyle = theme.muted;
  ctx.fillText(suffix, startX + dateWidth, 200);

  ctx.textAlign = "center";
  ctx.fillStyle = theme.muted;
  ctx.font = `500 26px ${FONT}`;
  ctx.fillText("公开历史数据不构成投资建议", W / 2, 250);

  ctx.strokeStyle = theme.axis;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(120, 282);
  ctx.lineTo(W - 120, 282);
  ctx.stroke();
  ctx.restore();
}

type Panel = { x: number; y: number; w: number; h: number };

function drawPanel(
  ctx: CanvasRenderingContext2D,
  theme: (typeof THEMES)[keyof typeof THEMES],
  panel: Panel,
  title: string,
  sub: string,
  series: Series[],
  palette: readonly string[],
  kind: "inflow" | "outflow",
  progress: number,
  alpha: number,
): void {
  ctx.save();
  ctx.globalAlpha = alpha;

  ctx.save();
  ctx.shadowColor = themeKey === "dark" ? "rgba(0,0,0,0.55)" : "rgba(15,23,42,0.16)";
  ctx.shadowBlur = 34;
  ctx.shadowOffsetY = 14;
  roundRect(ctx, panel.x, panel.y, panel.w, panel.h, 30);
  ctx.fillStyle = theme.panel;
  ctx.fill();
  ctx.restore();

  const panelGradient = ctx.createLinearGradient(0, panel.y, 0, panel.y + panel.h);
  panelGradient.addColorStop(0, themeKey === "dark" ? "rgba(255,255,255,0.06)" : "rgba(255,255,255,0.75)");
  panelGradient.addColorStop(0.4, "rgba(255,255,255,0)");
  roundRect(ctx, panel.x, panel.y, panel.w, panel.h, 30);
  ctx.fillStyle = panelGradient;
  ctx.fill();

  roundRect(ctx, panel.x, panel.y, panel.w, panel.h, 30);
  ctx.strokeStyle = theme.panelEdge;
  ctx.lineWidth = 2;
  ctx.stroke();

  // 顶部细高光
  ctx.save();
  roundRect(ctx, panel.x, panel.y, panel.w, panel.h, 30);
  ctx.clip();
  const topLight = ctx.createLinearGradient(panel.x, panel.y, panel.x + panel.w, panel.y);
  topLight.addColorStop(0, "rgba(255,255,255,0)");
  topLight.addColorStop(0.5, themeKey === "dark" ? "rgba(140,190,255,0.55)" : "rgba(37,99,235,0.35)");
  topLight.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = topLight;
  ctx.fillRect(panel.x, panel.y, panel.w, 2);
  ctx.restore();

  ctx.textAlign = "left";
  ctx.fillStyle = theme.text;
  ctx.font = `700 38px ${FONT}`;
  ctx.fillText(title, panel.x + 40, panel.y + 56);
  ctx.textAlign = "right";
  ctx.fillStyle = theme.muted;
  ctx.font = `500 24px ${FONT}`;
  ctx.fillText(sub, panel.x + panel.w - 40, panel.y + 54);

  const plot = {
    left: panel.x + 104,
    right: panel.x + panel.w - 316,
    top: panel.y + 92,
    bottom: panel.y + panel.h - 44,
  };

  // 流出面板纵轴翻转：流出越多（净额越小）排越上，跟流入面板「越多越靠上」一致
  const flip = kind === "outflow";
  const toAxis = (value: number): number => (flip ? -value : value);
  const fromAxis = (value: number): number => (flip ? -value : value);

  const values: number[] = [];
  for (const item of series) {
    for (const value of item.points) {
      if (value != null && Number.isFinite(value)) values.push(toAxis(value));
    }
  }

  if (!series.length || !values.length || slots.length === 0) {
    ctx.textAlign = "center";
    ctx.fillStyle = theme.muted;
    ctx.font = `500 30px ${FONT}`;
    ctx.fillText("暂无数据", (plot.left + plot.right) / 2, (plot.top + plot.bottom) / 2);
    ctx.restore();
    return;
  }

  let minValue = Math.min(...values);
  let maxValue = Math.max(...values);
  if (maxValue === minValue) {
    maxValue += 1;
    minValue -= 1;
  }
  const pad = (maxValue - minValue) * 0.08;
  minValue -= pad;
  maxValue += pad;

  const yOf = (value: number): number =>
    plot.bottom - ((value - minValue) / (maxValue - minValue)) * (plot.bottom - plot.top);
  const lastIndex = Math.max(1, slots.length - 1);
  const xOf = (index: number): number =>
    plot.left + (index / lastIndex) * (plot.right - plot.left);

  // 横向网格 + Y 轴刻度
  const rows = 4;
  ctx.font = `500 22px ${FONT}`;
  ctx.textAlign = "right";
  for (let row = 0; row <= rows; row += 1) {
    const axisValue = maxValue - ((maxValue - minValue) * row) / rows;
    const value = fromAxis(axisValue);
    const y = yOf(axisValue);
    ctx.strokeStyle = theme.grid;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(plot.left, y);
    ctx.lineTo(plot.right, y);
    ctx.stroke();
    ctx.fillStyle = theme.muted;
    ctx.fillText(formatYi(value), plot.left - 14, y + 8);
  }

  // 零轴（进出分界）：加粗虚线 + 左侧 0 胶囊，方便看清由正转负的那一刻
  if (minValue < 0 && maxValue > 0) {
    const zeroY = yOf(0);
    ctx.save();
    ctx.fillStyle = themeKey === "dark" ? "rgba(150,205,255,0.07)" : "rgba(37,99,235,0.05)";
    ctx.fillRect(plot.left, zeroY - 2, plot.right - plot.left, 4);

    ctx.strokeStyle = themeKey === "dark" ? "rgba(150,205,255,0.9)" : "rgba(37,99,235,0.8)";
    ctx.lineWidth = 2.2;
    ctx.setLineDash([10, 7]);
    ctx.beginPath();
    ctx.moveTo(plot.left, zeroY);
    ctx.lineTo(plot.right, zeroY);
    ctx.stroke();
    ctx.setLineDash([]);

    // 左侧 0 胶囊
    const pillW = 44;
    const pillH = 28;
    const pillX = plot.left - pillW - 12;
    const pillY = zeroY - pillH / 2;
    roundRect(ctx, pillX, pillY, pillW, pillH, 9);
    ctx.fillStyle = themeKey === "dark" ? "rgba(150,205,255,0.92)" : "rgba(37,99,235,0.9)";
    ctx.fill();
    ctx.fillStyle = themeKey === "dark" ? "#0a1220" : "#ffffff";
    ctx.font = `700 20px ${FONT}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("0", pillX + pillW / 2, zeroY + 1);

    // 右侧小字提示
    ctx.textAlign = "right";
    ctx.fillStyle = themeKey === "dark" ? "rgba(150,205,255,0.85)" : "rgba(37,99,235,0.75)";
    ctx.font = `600 18px ${FONT}`;
    ctx.fillText("进出分界", plot.right - 6, zeroY - 12);
    ctx.restore();
  }

  // X 轴时间刻度
  ctx.textAlign = "center";
  ctx.fillStyle = theme.muted;
  ctx.font = `500 22px ${FONT}`;
  // 固定全天刻度：09:30 / 10:30 / 13:00 / 14:00 / 15:00（找不到就退回比例刻度）
  const wantedTicks = ["09:30", "10:30", "13:00", "14:00", "15:00"];
  let tickIndexes = wantedTicks
    .map((label) => slots.indexOf(label))
    .filter((index) => index >= 0);
  if (tickIndexes.length < 3) {
    tickIndexes = [0, 0.25, 0.5, 0.75, 1].map((fraction) => Math.round(fraction * lastIndex));
  }
  for (const index of tickIndexes) {
    const x = xOf(index);
    ctx.fillText(slots[Math.min(slots.length - 1, index)] || "", x, plot.bottom + 38);
  }

  // 动画区间：午盘 09:30→11:30，收盘 11:30→15:00（刻度始终是全天）
  let endIndex = 0;
  for (const item of series) {
    for (let i = item.points.length - 1; i >= 0; i -= 1) {
      const candidate = item.points[i];
      if (candidate != null && Number.isFinite(candidate)) {
        if (i > endIndex) endIndex = i;
        break;
      }
    }
  }
  const fromIndexRaw = slots.indexOf(animateFrom);
  const startIndex = Math.max(0, Math.min(endIndex, fromIndexRaw >= 0 ? fromIndexRaw : 0));

  // 曲线
  const head = startIndex + progress * (endIndex - startIndex);
  const headIndex = Math.floor(head);
  const tail = head - headIndex;
  const heads: ({ x: number; y: number } | null)[] = series.map(() => null);
  const curValues: (number | null)[] = series.map(() => null);

  series.forEach((item, seriesIndex) => {
    const color = palette[seriesIndex % palette.length];
    const limit = Math.max(startIndex, Math.min(endIndex, headIndex));
    ctx.strokeStyle = color;
    ctx.lineWidth = 3.2;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";

    let lastX = 0;
    let lastY = 0;
    let lastValue: number | null = null;
    const segments: { x: number; y: number }[][] = [];
    let current: { x: number; y: number }[] = [];
    for (let index = startIndex; index <= limit; index += 1) {
      const value = item.points[index];
      if (value == null || !Number.isFinite(value)) {
        if (current.length) {
          segments.push(current);
          current = [];
        }
        continue;
      }
      const x = xOf(index);
      const y = yOf(toAxis(value));
      current.push({ x, y });
      lastX = x;
      lastY = y;
      lastValue = value;
    }
    if (current.length) segments.push(current);

    if (progress < 1 && tail > 0 && lastValue != null && headIndex < endIndex && segments.length) {
      const next = item.points[Math.min(item.points.length - 1, headIndex + 1)];
      const base = item.points[headIndex] ?? lastValue;
      if (next != null && Number.isFinite(next)) {
        const value = base + (next - base) * tail;
        lastX = xOf(head);
        lastY = yOf(toAxis(value));
        segments[segments.length - 1].push({ x: lastX, y: lastY });
        lastValue = value;
      }
    }

    // 平滑折线 + 发光
    ctx.save();
    ctx.shadowColor = color;
    ctx.shadowBlur = 12;
    ctx.strokeStyle = color;
    ctx.lineWidth = 3.2;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.beginPath();
    for (const seg of segments) {
      if (seg.length === 0) continue;
      ctx.moveTo(seg[0].x, seg[0].y);
      if (seg.length === 1) {
        ctx.lineTo(seg[0].x + 0.01, seg[0].y);
        continue;
      }
      for (let i = 1; i < seg.length - 1; i += 1) {
        const midX = (seg[i].x + seg[i + 1].x) / 2;
        const midY = (seg[i].y + seg[i + 1].y) / 2;
        ctx.quadraticCurveTo(seg[i].x, seg[i].y, midX, midY);
      }
      ctx.lineTo(seg[seg.length - 1].x, seg[seg.length - 1].y);
    }
    ctx.stroke();
    ctx.restore();

    if (lastValue != null) {
      // 端点光点
      ctx.save();
      ctx.shadowColor = color;
      ctx.shadowBlur = 18;
      ctx.beginPath();
      ctx.arc(lastX, lastY, 5.5, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.restore();
      ctx.beginPath();
      ctx.arc(lastX, lastY, 2.2, 0, Math.PI * 2);
      ctx.fillStyle = themeKey === "dark" ? "rgba(255,255,255,0.92)" : "#ffffff";
      ctx.fill();
      heads[seriesIndex] = { x: lastX, y: lastY };
      curValues[seriesIndex] = lastValue;
    }
  });

  // 时间游标：发光柱 + 时间胶囊
  if (progress < 1) {
    const x = xOf(head);
    const cursorGradient = ctx.createLinearGradient(x - 14, 0, x + 14, 0);
    const accent = themeKey === "dark" ? "rgba(120,190,255,0.30)" : "rgba(37,99,235,0.16)";
    cursorGradient.addColorStop(0, "rgba(0,0,0,0)");
    cursorGradient.addColorStop(0.5, accent);
    cursorGradient.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = cursorGradient;
    ctx.fillRect(x - 14, plot.top, 28, plot.bottom - plot.top);

    ctx.strokeStyle = themeKey === "dark" ? "rgba(150,205,255,0.75)" : "rgba(37,99,235,0.55)";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(x, plot.top);
    ctx.lineTo(x, plot.bottom);
    ctx.stroke();

    const labelIndex = Math.min(slots.length - 1, Math.round(head));
    let timeText = slots[labelIndex] || "";
    // 午盘数据通常到 11:29（腾讯最后一分钟滞后），动画走完时按收盘口径显示 11:30
    if (session === "am" && Math.round(head) >= endIndex) timeText = "11:30";
    ctx.font = `700 22px ${FONT}`;
    const chipWidth = ctx.measureText(timeText).width + 26;
    const chipHeight = 34;
    const chipX = Math.min(plot.right - chipWidth, Math.max(plot.left, x - chipWidth / 2));
    const chipY = plot.top - chipHeight - 10;
    roundRect(ctx, chipX, chipY, chipWidth, chipHeight, 12);
    ctx.fillStyle = themeKey === "dark" ? "rgba(64,140,255,0.92)" : "rgba(37,99,235,0.92)";
    ctx.fill();
    ctx.fillStyle = "#ffffff";
    ctx.textAlign = "center";
    ctx.fillText(timeText, chipX + chipWidth / 2, chipY + 24);
    ctx.textAlign = "left";
  }

  // 末端小框 + 引导线（从动画第一帧就显示，引导线跟着曲线端点跑）
  const labelAlpha = 1;
  if (labelAlpha > 0) {
    const boxX = plot.right + 24;
    const boxW = panel.x + panel.w - 24 - boxX;
    // 槽位数量可能 >10（人气板块并进来），自适应压缩小框高度
    const slotCount = Math.max(1, series.length);
    const plotHeight = plot.bottom - plot.top;
    let boxH = 46;
    let extra = 8;
    while (slotCount > 1 && slotCount * boxH + (slotCount - 1) * extra > plotHeight && boxH > 26) {
      boxH -= 1;
      if (boxH <= 40) extra = 6;
      if (boxH <= 34) extra = 4;
    }
    const nameFontBase = Math.max(15, Math.min(27, Math.round(boxH * 0.58)));
    const valueFontBase = Math.max(14, Math.min(24, Math.round(boxH * 0.52)));

    const rowsOf = series
      .map((item, index) => {
        const value = curValues[index];
        if (value == null || !Number.isFinite(value)) return null;
        return {
          name: item.board_name,
          value,
          color: palette[index % palette.length],
          hot: item.hot,
          watch: item.watch,
          index,
          pointY: yOf(toAxis(value)),
          boxY: yOf(toAxis(value)),
          rank: 0,
        };
      })
      .filter(
        (
          row,
        ): row is {
          name: string;
          value: number;
          color: string;
          hot: boolean;
          watch: boolean;
          index: number;
          pointY: number;
          boxY: number;
          rank: number;
        } => row != null,
      )
      // 按当前净额从高到低排（跟曲线端点顺序一致，连线不会交叉）
      .sort((a, b) => (flip ? a.value - b.value : b.value - a.value));

    // 小框位置固定（等距槽位，不随数值移动），只改槽位里的板块名/数值
    const gap = boxH + extra;
    const slotsHeight = slotCount * gap - extra;
    const startY = plot.top + Math.max(0, (plot.bottom - plot.top - slotsHeight) / 2) + boxH / 2;
    rowsOf.forEach((row, position) => {
      row.boxY = startY + position * gap;
      row.rank = position + 1;
    });

    // 引导线：曲线端点 → 小框左边缘（直线，端点随动画推进）
    ctx.globalAlpha = alpha * labelAlpha * 0.85;
    for (const row of rowsOf) {
      const tip = heads[row.index];
      if (!tip) continue;
      ctx.strokeStyle = row.color;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(tip.x, tip.y);
      ctx.lineTo(boxX - 4, row.boxY);
      ctx.stroke();
    }

    // 小框
    ctx.globalAlpha = alpha * labelAlpha;
    ctx.textBaseline = "middle";
    const medal = (rank: number): string | null => {
      if (rank > 3) return null;
      if (themeKey === "dark") return ["#ffd166", "#d7e1ef", "#e0a06a"][rank - 1];
      return ["#c98a00", "#7d8ca3", "#b4671f"][rank - 1];
    };
    for (const row of rowsOf) {
      // 阴影底
      ctx.save();
      ctx.shadowColor = themeKey === "dark" ? "rgba(0,0,0,0.45)" : "rgba(15,23,42,0.18)";
      ctx.shadowBlur = 14;
      ctx.shadowOffsetY = 5;
      roundRect(ctx, boxX, row.boxY - boxH / 2, boxW, boxH, 12);
      ctx.fillStyle = themeKey === "dark" ? "rgba(12, 22, 38, 0.94)" : "rgba(255, 255, 255, 0.97)";
      ctx.fill();
      ctx.restore();

      // 左侧色条
      ctx.save();
      roundRect(ctx, boxX, row.boxY - boxH / 2, boxW, boxH, 12);
      ctx.clip();
      ctx.fillStyle = row.color;
      ctx.fillRect(boxX, row.boxY - boxH / 2, 7, boxH);
      ctx.restore();

      // 边框：前三名金银铜加粗
      const medalColor = medal(row.rank);
      ctx.strokeStyle = medalColor || row.color;
      ctx.lineWidth = medalColor ? 2.6 : 1.6;
      roundRect(ctx, boxX, row.boxY - boxH / 2, boxW, boxH, 12);
      ctx.stroke();

      const valueText = formatSignedYi(row.value as number);
      ctx.font = `700 ${valueFontBase}px ${FONT}`;
      const valueWidth = ctx.measureText(valueText).width;
      ctx.fillStyle = row.color;
      ctx.textAlign = "right";
      ctx.fillText(valueText, boxX + boxW - 12, row.boxY + 2);

      // 人气板块：金色 ★；常驻关注板块：蓝色 ◆
      let nameLeft = boxX + 16;
      ctx.font = `700 ${nameFontBase}px ${FONT}`;
      ctx.textAlign = "left";
      if (row.hot) {
        ctx.fillStyle = themeKey === "dark" ? "#ffd166" : "#d97706";
        ctx.fillText("★", nameLeft, row.boxY + 2);
        nameLeft += ctx.measureText("★").width + 3;
      }
      if (row.watch) {
        ctx.fillStyle = themeKey === "dark" ? "#6cb6ff" : "#1c7ed6";
        ctx.fillText("◆", nameLeft, row.boxY + 2);
        nameLeft += ctx.measureText("◆").width + 3;
      }
      if (row.hot || row.watch) nameLeft += 2;

      const nameMax = boxX + boxW - 12 - valueWidth - 10 - nameLeft;
      let nameFont = nameFontBase;
      ctx.font = `600 ${nameFont}px ${FONT}`;
      let name = row.name;
      // 太长先去掉「概念/板块/指数」后缀，再缩字号，实在不行才截断
      if (ctx.measureText(name).width > nameMax) {
        const trimmed = name.replace(/(概念|板块|指数|产业|主题)$/, "");
        if (trimmed.length >= 2) name = trimmed;
      }
      while (name.length > 1 && ctx.measureText(name).width > nameMax) {
        if (nameFont > Math.max(12, nameFontBase - 8)) {
          nameFont -= 1;
          ctx.font = `600 ${nameFont}px ${FONT}`;
        } else {
          name = name.slice(0, -1);
        }
      }
      ctx.textAlign = "left";
      ctx.fillStyle = row.color;
      ctx.textAlign = "left";
      ctx.fillText(name, nameLeft, row.boxY + 2);
    }
    ctx.textBaseline = "alphabetic";
  }

  ctx.restore();
}

function drawEmpty(ctx: CanvasRenderingContext2D, theme: (typeof THEMES)[keyof typeof THEMES]): void {
  ctx.textAlign = "center";
  ctx.fillStyle = theme.text;
  ctx.font = `700 52px ${FONT}`;
  ctx.fillText("板块资金流向", W / 2, H / 2 - 30);
  ctx.fillStyle = theme.muted;
  ctx.font = `500 32px ${FONT}`;
  ctx.fillText("暂无数据", W / 2, H / 2 + 46);
}

function drawFrame(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;
  const theme = THEMES[themeKey];

  ctx.clearRect(0, 0, W, H);
  drawBackground(ctx, theme);

  if (!ready) {
    drawEmpty(ctx, theme);
    return;
  }

  const introEnd = 0.05;
  const plotEnd = 0.96;
  const introAlpha = clamp(progress / (introEnd * 0.8), 0, 1);
  const rawPlot = clamp((progress - introEnd) / (plotEnd - introEnd), 0, 1);
  const plot = ease(rawPlot);

  drawHeader(ctx, theme, introAlpha);

  const panelA: Panel = { x: 44, y: 296, w: W - 88, h: 716 };
  const panelB: Panel = { x: 44, y: 1028, w: W - 88, h: 716 };
  const cutoffLabel = session === "am" ? "11:30" : "15:00";

  drawPanel(ctx, theme, panelA, "主力净流入 TOP" + top, `截止 ${cutoffLabel}`, inflow, theme.inflow, "inflow", plot, introAlpha);
  drawPanel(ctx, theme, panelB, "主力净流出 TOP" + top, `截止 ${cutoffLabel}`, outflow, theme.outflow, "outflow", plot, introAlpha);

  ctx.save();
  ctx.globalAlpha = introAlpha * 0.9;
  ctx.textAlign = "center";
  ctx.fillStyle = theme.muted;
  ctx.font = `500 24px ${FONT}`;
  ctx.fillText("数据来源：公开数据整理", W / 2, 1808);
  ctx.restore();
  void seconds;
}

function setupRenderer(): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;
  drawFrame(0);
  window.__renderVideoFrame = (frameIndex: number, totalFrames: number) => {
    const total = Math.max(1, totalFrames);
    drawFrame(Math.min(1, Math.max(0, frameIndex / (total - 1))));
    return canvas.toDataURL("image/png");
  };
  window.__videoRendererReady = true;
}

declare global {
  interface Window {
    __renderVideoFrame?: (frameIndex: number, totalFrames: number) => string;
    __videoRendererReady?: boolean;
  }
}

onMounted(async () => {
  parseQuery();
  if (renderMode.value) document.body.style.margin = "0";
  try {
    await loadData();
  } catch (exc) {
    ready = false;
    hint.value = `数据加载失败：${exc instanceof Error ? exc.message : String(exc)}`;
  }
  setupRenderer();
});
</script>

<style scoped>
.sf-render-page {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 16px;
}

.canvas-wrap {
  width: min(360px, 90vw);
}

canvas {
  width: 100%;
  height: auto;
  border-radius: 16px;
  box-shadow: 0 14px 34px rgba(15, 23, 42, 0.22);
}

.hint {
  color: #64748b;
  font-size: 13px;
  text-align: center;
  max-width: 420px;
}
</style>
