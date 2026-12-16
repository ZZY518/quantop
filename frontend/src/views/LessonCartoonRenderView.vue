<template>
  <div class="cartoon-page">
    <canvas ref="canvasEl" width="1080" height="1920"></canvas>
    <p class="hint" v-if="!renderMode">教学视频渲染页 · 浅蓝卡通（1080×1920）</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";

type Tone = "up" | "down" | "info";

type StatRow = { label: string; value: string; sub?: string; tone?: Tone };
type SceneTag = { text: string; tone?: Tone };

type SceneData = {
  // 通用
  bubble?: string;
  mood?: "smile" | "wow" | "think";
  pill?: string;
  sec?: number;
  // stat
  big?: string;
  label?: string;
  note?: string;
  rows?: StatRow[];
  // chart
  symbol?: string;
  start?: string;
  end?: string;
  mas?: number[];
  mark?: { date: string; label?: string; kind?: "circle" | "break" };
  hline?: { date: string; label?: string };
  tags?: SceneTag[];
  // recap
  items?: { title: string; sub?: string }[];
};

type Scene = {
  title: string;
  text: string;
  chart?: string;
  points?: string;
  tone?: string;
  mark?: string;
  indicator?: string;
  image?: string;
  imageEffect?: string;
  type?: string;
  data?: SceneData;
};

type Bar = {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  ma: Record<string, number | null>;
};

const W = 1080;
const H = 1920;
const FONT = '"Noto Sans CJK SC", "Noto Sans CJK JP", "Microsoft YaHei", sans-serif';
const INK = "#1F2A44";
const CREAM = "#F2F6FC";
const RED = "#FF5A5F";
const GREEN = "#23B26D";
const BLUE = "#3B7BFF";
const YELLOW = "#7CC4FF";
const PINK = "#FFB3C1";
const PURPLE = "#8B7CFF";
const ORANGE = "#FF9F1C";

const canvasEl = ref<HTMLCanvasElement | null>(null);
const renderMode = ref(false);

let seriesTitle = "K 线基础";
let mainTitle = "指标教学";
let subtitle = "";
let scenes: Scene[] = [];
let seconds = 40;
let totalDuration = 40;
let sceneStarts: number[] = [];
let sceneLens: number[] = [];
let loadError = "";
const barCache = new Map<string, Bar[]>();

const clamp = (v: number, a = 0, b = 1): number => Math.max(a, Math.min(b, v));
const fadeIn = (lsec: number, start: number, dur = 0.35): number => clamp((lsec - start) / dur);
const popIn = (lsec: number, start: number, dur = 0.45): number => {
  const p = clamp((lsec - start) / dur);
  if (p <= 0) return 0;
  if (p >= 1) return 1;
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(p - 1, 3) + c1 * Math.pow(p - 1, 2);
};

function rr(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
  const rad = Math.min(r, Math.abs(w) / 2, Math.abs(h) / 2);
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.arcTo(x + w, y, x + w, y + h, rad);
  ctx.arcTo(x + w, y + h, x, y + h, rad);
  ctx.arcTo(x, y + h, x, y, rad);
  ctx.arcTo(x, y, x + w, y, rad);
  ctx.closePath();
}

function bg(ctx: CanvasRenderingContext2D, t: number): void {
  ctx.fillStyle = CREAM;
  ctx.fillRect(0, 0, W, H);
  const blobs: [number, number, number, string][] = [
    [130, 240, 300, "rgba(124,196,255,0.22)"],
    [970, 560, 360, "rgba(139,124,255,0.14)"],
    [150, 1400, 420, "rgba(255,120,150,0.12)"],
    [950, 1720, 360, "rgba(59,123,255,0.12)"],
  ];
  for (const [cx, cy, r, color] of blobs) {
    ctx.fillStyle = color;
    const dx = Math.sin(t * 0.5 + cx) * 14;
    ctx.beginPath();
    ctx.arc(cx + dx, cy + Math.cos(t * 0.4 + cy) * 10, r, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = "rgba(31,42,68,0.08)";
  for (let y = 60; y < H; y += 68) {
    for (let x = 60 + ((y / 68) % 2) * 34; x < W; x += 68) {
      ctx.beginPath();
      ctx.arc(x, y, 4, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}

function card(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, fill = "#FFFFFF", r = 48, shadow = true): void {
  ctx.save();
  if (shadow) {
    ctx.fillStyle = "rgba(31,42,68,0.14)";
    rr(ctx, x + 12, y + 16, w, h, r);
    ctx.fill();
  }
  ctx.fillStyle = fill;
  rr(ctx, x, y, w, h, r);
  ctx.fill();
  ctx.lineWidth = 8;
  ctx.strokeStyle = INK;
  ctx.stroke();
  ctx.restore();
}

function inkText(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, size: number, fill = "#fff", lw = 10): void {
  ctx.save();
  ctx.font = `800 ${size}px ${FONT}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "alphabetic";
  if (lw > 0) {
    ctx.lineWidth = lw;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.strokeStyle = INK;
    ctx.strokeText(text, x, y);
  }
  ctx.fillStyle = fill;
  ctx.fillText(text, x, y);
  ctx.restore();
}

function tag(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  text: string,
  opts: { fill?: string; color?: string; size?: number; padX?: number; h?: number; alpha?: number; scale?: number; rot?: number } = {},
): void {
  const { fill = YELLOW, color = INK, size = 34, padX = 24, h = 76, alpha = 1, scale = 1, rot = 0 } = opts;
  if (alpha <= 0 || scale <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.translate(cx, cy);
  ctx.rotate(rot);
  ctx.scale(scale, scale);
  ctx.font = `800 ${size}px ${FONT}`;
  const w = ctx.measureText(text).width + padX * 2;
  ctx.fillStyle = "rgba(31,42,68,0.18)";
  rr(ctx, -w / 2 + 8, -h / 2 + 10, w, h, h / 2);
  ctx.fill();
  ctx.fillStyle = fill;
  rr(ctx, -w / 2, -h / 2, w, h, h / 2);
  ctx.fill();
  ctx.lineWidth = 6;
  ctx.strokeStyle = INK;
  ctx.stroke();
  ctx.fillStyle = color;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, 0, 4);
  ctx.restore();
}

function bubble(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, text: string, alpha: number): void {
  if (alpha <= 0) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.translate(0, (1 - alpha) * 24);
  ctx.fillStyle = "rgba(31,42,68,0.16)";
  rr(ctx, x + 10, y + 14, w, h, 44);
  ctx.fill();
  ctx.fillStyle = "#fff";
  ctx.lineWidth = 8;
  ctx.strokeStyle = INK;
  rr(ctx, x, y, w, h, 44);
  ctx.fill();
  ctx.stroke();
  const tailX = 210;
  ctx.beginPath();
  ctx.moveTo(tailX - 34, y + h - 4);
  ctx.lineTo(tailX + 6, y + h + 62);
  ctx.lineTo(tailX + 34, y + h - 4);
  ctx.closePath();
  ctx.fillStyle = "#fff";
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(tailX - 34, y + h - 2);
  ctx.lineTo(tailX + 6, y + h + 62);
  ctx.lineTo(tailX + 34, y + h - 2);
  ctx.stroke();
  const lines = text.split("\n");
  const lineH = 74;
  let ty = y + h / 2 - ((lines.length - 1) * lineH) / 2 + 18;
  for (const line of lines) {
    ctx.font = `800 50px ${FONT}`;
    ctx.textAlign = "center";
    ctx.fillStyle = INK;
    ctx.fillText(line, x + w / 2, ty);
    ty += lineH;
  }
  ctx.restore();
}

function mascot(ctx: CanvasRenderingContext2D, cx: number, cy: number, s: number, mood: string, t: number): void {
  const bob = Math.sin(t * 2.4) * 8;
  const tilt = Math.sin(t * 1.6) * 0.03;
  ctx.save();
  ctx.translate(cx, cy + bob);
  ctx.scale(s, s);
  ctx.rotate(tilt);

  ctx.save();
  ctx.translate(0, 132);
  ctx.scale(1, 0.3);
  ctx.fillStyle = "rgba(31,42,68,0.16)";
  ctx.beginPath();
  ctx.arc(0, 0, 96, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();

  ctx.lineWidth = 12;
  ctx.strokeStyle = INK;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(0, -92);
  ctx.lineTo(0, -124);
  ctx.stroke();
  const flame = 1 + Math.sin(t * 8) * 0.08;
  ctx.save();
  ctx.translate(0, -142);
  ctx.scale(flame, flame);
  ctx.beginPath();
  ctx.moveTo(0, -30);
  ctx.quadraticCurveTo(24, -6, 12, 12);
  ctx.quadraticCurveTo(0, 26, -12, 12);
  ctx.quadraticCurveTo(-24, -6, 0, -30);
  ctx.fillStyle = "#FF9F1C";
  ctx.fill();
  ctx.lineWidth = 7;
  ctx.strokeStyle = INK;
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(0, -8);
  ctx.quadraticCurveTo(10, 4, 0, 14);
  ctx.quadraticCurveTo(-10, 4, 0, -8);
  ctx.fillStyle = "#CFE6FF";
  ctx.fill();
  ctx.restore();

  ctx.fillStyle = "#CFE0FF";
  rr(ctx, -78, -96, 156, 214, 56);
  ctx.fill();
  ctx.lineWidth = 10;
  ctx.strokeStyle = INK;
  ctx.stroke();
  ctx.save();
  rr(ctx, -78, -96, 156, 214, 56);
  ctx.clip();
  ctx.fillStyle = "rgba(255,255,255,0.55)";
  rr(ctx, -58, -78, 34, 150, 18);
  ctx.fill();
  ctx.restore();

  ctx.fillStyle = "rgba(255,120,140,0.55)";
  ctx.beginPath();
  ctx.arc(-52, 26, 20, 0, Math.PI * 2);
  ctx.fill();
  ctx.beginPath();
  ctx.arc(52, 26, 20, 0, Math.PI * 2);
  ctx.fill();

  const blink = t % 3.2 < 0.14 ? 0.15 : 1;
  for (const sx of [-30, 30]) {
    ctx.fillStyle = "#fff";
    ctx.beginPath();
    ctx.ellipse(sx, -22, 22, 24 * blink, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.lineWidth = 7;
    ctx.strokeStyle = INK;
    ctx.stroke();
    if (blink > 0.5) {
      ctx.fillStyle = INK;
      ctx.beginPath();
      ctx.arc(sx + 4, -18, 10, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#fff";
      ctx.beginPath();
      ctx.arc(sx + 8, -24, 4, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  ctx.lineWidth = 8;
  ctx.strokeStyle = INK;
  if (mood === "wow") {
    ctx.fillStyle = "#FF8FA3";
    ctx.beginPath();
    ctx.ellipse(0, 34, 20, 26, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  } else if (mood === "think") {
    ctx.beginPath();
    ctx.moveTo(-18, 40);
    ctx.lineTo(14, 34);
    ctx.stroke();
  } else {
    ctx.beginPath();
    ctx.arc(0, 22, 26, 0.15 * Math.PI, 0.85 * Math.PI);
    ctx.stroke();
  }
  ctx.lineWidth = 10;
  ctx.beginPath();
  ctx.moveTo(-74, 30);
  ctx.quadraticCurveTo(-104, 50 + Math.sin(t * 3) * 8, -96, 76);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(74, 30);
  ctx.quadraticCurveTo(104, 50 - Math.sin(t * 3) * 8, 96, 76);
  ctx.stroke();
  ctx.restore();
}

function candle(
  ctx: CanvasRenderingContext2D,
  cx: number,
  open: number,
  high: number,
  low: number,
  close: number,
  yOf: (p: number) => number,
  cw: number,
): void {
  const up = close >= open;
  const color = up ? RED : GREEN;
  ctx.save();
  ctx.lineCap = "round";
  ctx.lineWidth = Math.max(5, cw * 0.18);
  ctx.strokeStyle = INK;
  ctx.beginPath();
  ctx.moveTo(cx, yOf(high));
  ctx.lineTo(cx, yOf(low));
  ctx.stroke();
  ctx.lineWidth = Math.max(3, cw * 0.09);
  ctx.strokeStyle = color;
  ctx.beginPath();
  ctx.moveTo(cx, yOf(high));
  ctx.lineTo(cx, yOf(low));
  ctx.stroke();
  const top = yOf(Math.max(open, close));
  const bottom = yOf(Math.min(open, close));
  const bh = Math.max(8, bottom - top);
  ctx.fillStyle = color;
  rr(ctx, cx - cw / 2, top, cw, bh, Math.min(12, cw / 4));
  ctx.fill();
  ctx.lineWidth = 5;
  ctx.strokeStyle = INK;
  ctx.stroke();
  ctx.restore();
}

type ChartBox = { x: number; y: number; w: number; h: number };
type ChartOpts = { maColors?: Record<string, string>; showVolume?: boolean; upTo?: number; focusDate?: string };

function chart(
  ctx: CanvasRenderingContext2D,
  bars: Bar[],
  box: ChartBox,
  opts: ChartOpts = {},
): { xOf: (i: number) => number; yOf: (p: number) => number; index: (date: string) => number } {
  const { x, y, w, h } = box;
  let lo = Math.min(...bars.map((b) => b.low));
  let hi = Math.max(...bars.map((b) => b.high));
  const span = hi - lo || 1;
  lo -= span * 0.14;
  hi += span * 0.18;
  const n = bars.length;
  const step = w / n;
  const cw = Math.min(step * 0.56, 72);
  const xOf = (i: number): number => x + step * (i + 0.5);
  const yOf = (p: number): number => y + h - ((p - lo) / (hi - lo)) * h;

  ctx.save();
  ctx.strokeStyle = "rgba(31,42,68,0.12)";
  ctx.lineWidth = 2;
  for (let g = 1; g < 4; g += 1) {
    ctx.beginPath();
    ctx.moveTo(x, y + (h * g) / 4);
    ctx.lineTo(x + w, y + (h * g) / 4);
    ctx.stroke();
  }
  ctx.restore();

  bars.forEach((b, i) => candle(ctx, xOf(i), b.open, b.high, b.low, b.close, yOf, cw));

  const c = xOf(Math.min(n - 1, Math.max(0, opts.focusDate ? bars.findIndex((b) => b.date === opts.focusDate) : -1)));
  void c;

  const keys = Object.keys(bars[0]?.ma ?? {});
  for (const key of keys) {
    const color = opts.maColors?.[key] ?? PURPLE;
    ctx.save();
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.lineWidth = 10;
    ctx.strokeStyle = INK;
    ctx.beginPath();
    let started = false;
    for (let i = 0; i < n; i += 1) {
      const v = bars[i].ma[key];
      if (v == null) continue;
      if (!started) {
        ctx.moveTo(xOf(i), yOf(v));
        started = true;
      } else {
        ctx.lineTo(xOf(i), yOf(v));
      }
    }
    ctx.stroke();
    ctx.lineWidth = 5.5;
    ctx.strokeStyle = color;
    ctx.stroke();
    ctx.restore();
  }

  return { xOf, yOf, index: (date: string) => bars.findIndex((b) => b.date === date) };
}

function chrome(ctx: CanvasRenderingContext2D, t: number): void {
  tag(ctx, 540, 118, seriesTitle, { fill: YELLOW, size: 38, padX: 32, h: 72, alpha: 1 });
  ctx.save();
  ctx.textAlign = "right";
  ctx.fillStyle = "rgba(31,42,68,0.45)";
  ctx.font = `700 26px ${FONT}`;
  ctx.fillText("示例数据（非推荐）", W - 56, 120);
  ctx.restore();
  ctx.save();
  ctx.textAlign = "center";
  ctx.fillStyle = "rgba(31,42,68,0.55)";
  ctx.font = `700 30px ${FONT}`;
  ctx.fillText("指标为概率工具，不构成投资建议", W / 2, 1842);
  ctx.restore();
  void t;
}

function drawStat(ctx: CanvasRenderingContext2D, scene: Scene, lsec: number, t: number): void {
  const d = scene.data ?? {};
  inkText(ctx, scene.title || mainTitle, 540, 252, 52);
  card(ctx, 90, 330, 900, 620);
  const big = d.big ?? "";
  const p0 = popIn(lsec, 0.25, 0.45);
  if (big) {
    ctx.save();
    ctx.globalAlpha = clamp(p0 + 0.15);
    ctx.textAlign = "center";
    ctx.fillStyle = INK;
    ctx.font = `900 230px ${FONT}`;
    ctx.fillText(big, 540, 640);
    ctx.restore();
  }
  if (d.label) {
    ctx.save();
    ctx.globalAlpha = fadeIn(lsec, 0.5, 0.4);
    ctx.textAlign = "center";
    ctx.fillStyle = "rgba(31,42,68,0.62)";
    ctx.font = `800 52px ${FONT}`;
    ctx.fillText(d.label, 540, 730);
    ctx.restore();
  }
  (d.rows ?? []).forEach((row, i) => {
    const a = fadeIn(lsec, 0.8 + i * 0.5, 0.4);
    if (a <= 0) return;
    const y = 790 + i * 84;
    ctx.save();
    ctx.globalAlpha = clamp(a);
    ctx.textBaseline = "middle";
    ctx.fillStyle = INK;
    ctx.textAlign = "left";
    ctx.font = `800 32px ${FONT}`;
    ctx.fillText(row.label, 150, y);
    ctx.textAlign = "right";
    ctx.fillStyle = row.tone === "down" ? GREEN : row.tone === "up" ? RED : INK;
    ctx.font = `900 36px ${FONT}`;
    ctx.fillText(row.value, 930, y);
    ctx.restore();
  });
  if (d.note) {
    ctx.save();
    ctx.globalAlpha = fadeIn(lsec, 1.4, 0.4);
    ctx.textAlign = "center";
    ctx.fillStyle = "rgba(31,42,68,0.7)";
    ctx.font = `700 30px ${FONT}`;
    ctx.fillText(d.note, 540, 900);
    ctx.restore();
  }
  const txt = d.bubble || scene.points || scene.text;
  bubble(ctx, 90, 1010, 900, 200, txt, fadeIn(lsec, 0.3, 0.4));
  mascot(ctx, 190, 1490, 1, d.mood ?? "smile", t);
}

function drawChart(ctx: CanvasRenderingContext2D, scene: Scene, lsec: number, t: number): void {
  const d = scene.data ?? {};
  const key = `${d.symbol}|${d.end}|${(d.mas ?? [5, 20]).join(",")}`;
  const bars = barCache.get(key) ?? [];
  inkText(ctx, scene.title || mainTitle, 540, 252, 52);
  card(ctx, 90, 330, 900, 640);
  if (bars.length === 0) {
    ctx.save();
    ctx.textAlign = "center";
    ctx.fillStyle = "rgba(31,42,68,0.6)";
    ctx.font = `700 34px ${FONT}`;
    ctx.fillText(loadError || "暂无行情数据", 540, 700);
    ctx.restore();
    return;
  }
  const g = chart(ctx, bars, { x: 120, y: 370, w: 840, h: 400 });
  const hl = d.hline;
  if (hl) {
    const idx = g.index(hl.date);
    if (idx >= 0) {
      const yLine = g.yOf(bars[idx].low);
      const a = fadeIn(lsec, 0.7, 0.4);
      ctx.save();
      ctx.globalAlpha = clamp(a);
      ctx.setLineDash([14, 10]);
      ctx.lineWidth = 7;
      ctx.strokeStyle = BLUE;
      ctx.beginPath();
      ctx.moveTo(g.xOf(idx) - 16, yLine);
      ctx.lineTo(g.xOf(bars.length - 1), yLine);
      ctx.stroke();
      ctx.restore();
    }
  }
  const mk = d.mark;
  if (mk) {
    const idx = g.index(mk.date);
    if (idx >= 0) {
      const a = fadeIn(lsec, 0.9, 0.4);
      if (a > 0) {
        const pulse = 1 + Math.sin(t * 6) * 0.07;
        ctx.save();
        ctx.globalAlpha = clamp(a);
        ctx.lineWidth = 8;
        ctx.strokeStyle = mk.kind === "break" ? GREEN : RED;
        ctx.beginPath();
        ctx.arc(g.xOf(idx), g.yOf(mk.kind === "break" ? bars[idx].low : bars[idx].close), 32 * pulse, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
        if (mk.label) {
          tag(ctx, 540, 900, mk.label, { fill: mk.kind === "break" ? GREEN : "#FFE3E8", color: mk.kind === "break" ? "#fff" : RED, size: 32, h: 78, padX: 24, alpha: clamp(fadeIn(lsec, 1.3, 0.4)), scale: popIn(lsec, 1.3, 0.4) });
        }
      }
    }
  }
  (d.tags ?? []).forEach((tg, i) => {
    const a = fadeIn(lsec, 0.9 + i * 0.6, 0.4);
    if (a <= 0) return;
    const cx = 330 + i * 380;
    const fill = tg.tone === "down" ? "#DFF3E6" : tg.tone === "up" ? "#FFE3E8" : "#DCE9FF";
    const color = tg.tone === "down" ? GREEN : tg.tone === "up" ? RED : INK;
    tag(ctx, cx, 810, tg.text, { fill, color, size: 30, h: 72, padX: 18, alpha: clamp(a), scale: popIn(lsec, 0.9 + i * 0.6, 0.4) });
  });
  const txt = d.bubble || scene.points || scene.text;
  bubble(ctx, 90, 1010, 900, 200, txt, fadeIn(lsec, 0.35, 0.4));
  mascot(ctx, 190, 1500, 1, d.mood ?? "smile", t);
}

function drawRecap(ctx: CanvasRenderingContext2D, scene: Scene, lsec: number, t: number): void {
  const d = scene.data ?? {};
  inkText(ctx, scene.title || "记住这几条", 540, 252, 50);
  const items = d.items ?? [];
  const fills = ["#E3F0FF", "#DCE9FF", "#FFE3E8"];
  items.forEach((it, i) => {
    const a = fadeIn(lsec, 0.35 + i * 1.2, 0.4);
    if (a <= 0) return;
    const y = 330 + i * 190;
    ctx.save();
    ctx.globalAlpha = clamp(a);
    ctx.translate(0, (1 - a) * 40);
    card(ctx, 90, y, 900, 166, fills[i % fills.length], 44);
    ctx.textAlign = "left";
    ctx.fillStyle = INK;
    ctx.font = `800 44px ${FONT}`;
    ctx.fillText(it.title, 140, y + 72);
    ctx.font = `700 28px ${FONT}`;
    ctx.fillStyle = "rgba(31,42,68,0.72)";
    ctx.fillText(it.sub || "", 140, y + 126);
    ctx.restore();
  });
  const a2 = fadeIn(lsec, 0.35 + items.length * 1.2 + 0.6, 0.45);
  if (a2 > 0) {
    const sc = popIn(lsec, 0.35 + items.length * 1.2 + 0.6, 0.5);
    ctx.save();
    ctx.globalAlpha = clamp(a2);
    ctx.translate(540, 1006);
    ctx.scale(sc, sc);
    ctx.translate(-540, -1006);
    ctx.fillStyle = "rgba(31,42,68,0.16)";
    rr(ctx, 160, 930, 780, 166, 44);
    ctx.fill();
    ctx.fillStyle = "#FDE8EE";
    rr(ctx, 150, 916, 780, 166, 44);
    ctx.fill();
    ctx.lineWidth = 8;
    ctx.strokeStyle = INK;
    ctx.stroke();
    ctx.textAlign = "center";
    ctx.fillStyle = INK;
    ctx.font = `800 44px ${FONT}`;
    ctx.fillText("本内容仅为指标科普", 540, 990);
    ctx.fillStyle = "rgba(31,42,68,0.82)";
    ctx.font = `700 34px ${FONT}`;
    ctx.fillText("不构成投资建议 · 股市有风险", 540, 1046);
    ctx.restore();
  }
  const txt = d.bubble || scene.points || scene.text;
  bubble(ctx, 90, 1110, 900, 190, txt, fadeIn(lsec, 0.3, 0.4));
  mascot(ctx, 190, 1500, 1, d.mood ?? "smile", t);
}

function drawAt(t: number): void {
  const canvas = canvasEl.value;
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.clearRect(0, 0, W, H);
  bg(ctx, t);
  chrome(ctx, t);

  if (loadError) {
    ctx.save();
    ctx.textAlign = "center";
    ctx.fillStyle = "rgba(31,42,68,0.7)";
    ctx.font = `700 40px ${FONT}`;
    ctx.fillText(loadError, 540, 800);
    ctx.restore();
    return;
  }

  let idx = 0;
  for (let i = 0; i < sceneStarts.length; i += 1) {
    if (t >= sceneStarts[i] && t < sceneStarts[i] + sceneLens[i]) {
      idx = i;
      break;
    }
    if (i === sceneStarts.length - 1) idx = i;
  }
  const scene = scenes[idx];
  if (!scene) return;
  const lsec = t - sceneStarts[idx];

  const type = scene.type || "stat";
  if (type === "chart") drawChart(ctx, scene, lsec, t);
  else if (type === "recap") drawRecap(ctx, scene, lsec, t);
  else drawStat(ctx, scene, lsec, t);
}

async function fetchBars(symbol: string, end: string | undefined, mas: number[]): Promise<Bar[]> {
  const params = new URLSearchParams({ limit: "260" });
  if (end) params.set("end_date", end);
  const resp = await fetch(`/api/stocks/${encodeURIComponent(symbol)}/daily?${params.toString()}`);
  if (!resp.ok) throw new Error(`行情接口 ${resp.status}`);
  const raw = (await resp.json()) as { trade_date: string; open: string | number; high: string | number; low: string | number; close: string | number; volume: string | number }[];
  const closes = raw.map((r) => Number(r.close));
  return raw.map((r, i) => {
    const ma: Record<string, number | null> = {};
    for (const m of mas) {
      if (i + 1 < m) ma[String(m)] = null;
      else {
        let s = 0;
        for (let k = i - m + 1; k <= i; k += 1) s += closes[k];
        ma[String(m)] = s / m;
      }
    }
    return {
      date: r.trade_date,
      open: Number(r.open),
      high: Number(r.high),
      low: Number(r.low),
      close: Number(r.close),
      volume: Number(r.volume),
      ma,
    };
  });
}

async function prepareBars(): Promise<void> {
  for (const scene of scenes) {
    if ((scene.type || "") !== "chart") continue;
    const d = scene.data ?? {};
    if (!d.symbol) continue;
    const mas = d.mas ?? [5, 20];
    const key = `${d.symbol}|${d.end}|${mas.join(",")}`;
    if (barCache.has(key)) continue;
    const all = await fetchBars(d.symbol, d.end, mas);
    const start = d.start || "";
    const sliced = start ? all.filter((b) => b.date >= start) : all.slice(-60);
    barCache.set(key, sliced.length > 4 ? sliced : all.slice(-60));
  }
}

function buildTimeline(): void {
  sceneStarts = [];
  sceneLens = [];
  const raw = scenes.map((s) => Number(s.data?.sec) || 7);
  const sum = raw.reduce((a, b) => a + b, 0) || 1;
  const scale = totalDuration / sum;
  let acc = 0;
  for (const r of raw) {
    const len = r * scale;
    sceneStarts.push(acc);
    sceneLens.push(len);
    acc += len;
  }
}

async function loadScript(jobId: string): Promise<void> {
  try {
    const response = await fetch(`/api/video/lesson-script/${jobId}`);
    if (!response.ok) throw new Error(`讲稿加载失败（${response.status}）`);
    const data = (await response.json()) as { title?: string; subtitle?: string; scenes?: Scene[]; video_seconds?: number };
    mainTitle = data.title || "指标教学";
    subtitle = data.subtitle || "";
    seriesTitle = subtitle || "K 线基础";
    scenes = Array.isArray(data.scenes) ? data.scenes : [];
    seconds = Number(data.video_seconds) || 40;
    totalDuration = seconds;
    buildTimeline();
    await prepareBars();
  } catch (err) {
    loadError = err instanceof Error ? err.message : "加载失败";
  }
}

onMounted(async () => {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  if (renderMode.value) document.body.style.margin = "0";
  await loadScript(params.get("job") || "");
  const canvas = canvasEl.value;
  if (!canvas) return;
  drawAt(0);
  window.__renderVideoFrame = (frameIndex: number, totalFrames: number): string => {
    const total = Math.max(1, totalFrames);
    drawAt(Math.min(totalDuration, Math.max(0, (frameIndex / (total - 1)) * totalDuration)));
    return canvas.toDataURL("image/png");
  };
  window.__videoRendererReady = true;
});

declare global {
  interface Window {
    __renderVideoFrame?: (frameIndex: number, totalFrames: number) => string;
    __videoRendererReady?: boolean;
  }
}
</script>

<style scoped>
.cartoon-page {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 16px;
}

canvas {
  width: min(360px, 90vw);
  height: auto;
  border-radius: 16px;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.2);
}

.hint {
  color: #64748b;
  font-size: 13px;
}
</style>
