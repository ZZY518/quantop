<template>
  <div class="lesson-page">
    <canvas ref="canvasEl" width="1080" height="1920"></canvas>
    <p class="hint" v-if="!renderMode">教学视频渲染页（1080×1920）。</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";

type Scene = {
  title: string;
  text: string;
  chart: string;
  points?: string;
  tone?: string;
  mark?: string;
  indicator?: string;
  image?: string;
  imageEffect?: string;
};

const imageCache = new Map<string, HTMLImageElement>();

async function preloadImages(list: Scene[]): Promise<void> {
  const urls = list.map((scene) => scene.image).filter((url): url is string => Boolean(url));
  await Promise.all(
    urls.map(
      (url) =>
        new Promise<void>((resolve) => {
          if (imageCache.has(url)) return resolve();
          const img = new Image();
          img.crossOrigin = "anonymous";
          img.onload = () => {
            imageCache.set(url, img);
            resolve();
          };
          img.onerror = () => resolve();
          img.src = url;
        }),
    ),
  );
}

const canvasEl = ref<HTMLCanvasElement | null>(null);
const renderMode = ref(false);

const C = {
  bgTop: "#0c1826",
  bgMid: "#081120",
  bgBottom: "#04070d",
  ink: "#f5f8fd",
  sub: "#8fa2bb",
  faint: "#5d6f88",
  gold: "#e8c37a",
  up: "#ff6b5e",
  down: "#3ddc97",
  line: "rgba(140, 170, 210, 0.16)",
  panel: "rgba(17, 29, 45, 0.92)",
};

let title = "指标教学";
let subtitle = "";
let scenes: Scene[] = [];
let seconds = 60;
let loadError = "";
let drawPhase = 0;
let currentScene = 0;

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

function easeOut(t: number): number {
  return 1 - Math.pow(1 - Math.min(1, Math.max(0, t)), 3);
}

function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const out: string[] = [];
  text.split(/\r?\n/).forEach((line) => {
    const trimmed = line.trim();
    if (!trimmed) {
      out.push("");
      return;
    }
    let current = "";
    for (const char of trimmed) {
      const next = current + char;
      if (ctx.measureText(next).width > maxWidth && current) {
        out.push(current);
        current = char;
      } else {
        current = next;
      }
    }
    if (current) out.push(current);
  });
  return out;
}

function drawBackground(ctx: CanvasRenderingContext2D): void {
  const bg = ctx.createLinearGradient(0, 0, 0, 1920);
  bg.addColorStop(0, C.bgTop);
  bg.addColorStop(0.55, C.bgMid);
  bg.addColorStop(1, C.bgBottom);
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 1080, 1920);

  const driftX = 540 + Math.sin(drawPhase * Math.PI * 2) * 120;
  const driftY = 210 + Math.cos(drawPhase * Math.PI * 2) * 60;
  const glow = ctx.createRadialGradient(driftX, driftY, 40, driftX, driftY, 760);
  glow.addColorStop(0, "rgba(232, 195, 122, 0.13)");
  glow.addColorStop(1, "rgba(232, 195, 122, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 1080, 1100);

  // 细网格，增加质感
  ctx.strokeStyle = "rgba(140, 175, 220, 0.045)";
  ctx.lineWidth = 1;
  for (let x = 60; x < 1080; x += 60) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, 1920);
    ctx.stroke();
  }

  // 暗角
  const vignette = ctx.createRadialGradient(540, 960, 520, 540, 960, 1180);
  vignette.addColorStop(0, "rgba(0,0,0,0)");
  vignette.addColorStop(1, "rgba(0,0,0,0.55)");
  ctx.fillStyle = vignette;
  ctx.fillRect(0, 0, 1080, 1920);
}

function drawMacd(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, progress: number): void {
  ctx.fillStyle = C.panel;
  roundRect(ctx, x, y, w, h, 22);
  ctx.fill();
  ctx.strokeStyle = C.line;
  ctx.lineWidth = 1.5;
  ctx.stroke();

  const innerX = x + 40;
  const innerY = y + 36;
  const innerW = w - 80;
  const innerH = h - 104;
  const zeroY = innerY + innerH * 0.55;

  const n = 120;
  const price: number[] = [];
  for (let i = 0; i < n; i += 1) {
    price.push(100 + 9 * Math.sin(i / 11) + 5 * Math.sin(i / 4.5) + 3 * Math.sin(i / 23) + i * 0.12);
  }
  const ema = (period: number): number[] => {
    const k = 2 / (period + 1);
    const out: number[] = [];
    price.forEach((value, index) => {
      out.push(index === 0 ? value : value * k + out[index - 1] * (1 - k));
    });
    return out;
  };
  const ema12 = ema(12);
  const ema26 = ema(26);
  const dif = price.map((_, i) => ema12[i] - ema26[i]);
  const dea: number[] = [];
  const k9 = 2 / 10;
  dif.forEach((value, index) => {
    dea.push(index === 0 ? value : value * k9 + dea[index - 1] * (1 - k9));
  });
  const hist = dif.map((value, i) => (value - dea[i]) * 2);
  const maxAbs = Math.max(...hist.map((v) => Math.abs(v)), 0.6);

  const stepX = innerW / (n - 1);
  const shown = Math.max(2, Math.floor(n * Math.min(1, progress)));
  const histH = innerH * 0.42;

  for (let i = 0; i < shown; i += 1) {
    const barH = (hist[i] / maxAbs) * histH;
    ctx.fillStyle = hist[i] >= 0 ? "rgba(255, 107, 94, 0.78)" : "rgba(61, 220, 151, 0.78)";
    ctx.fillRect(innerX + i * stepX, zeroY - Math.max(0, barH), Math.max(2, stepX - 1.5), Math.abs(barH));
  }

  ctx.strokeStyle = C.line;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(innerX, zeroY);
  ctx.lineTo(innerX + innerW, zeroY);
  ctx.stroke();

  const scale = (innerH * 0.36) / Math.max(...dif.map((v) => Math.abs(v)), 0.8);
  const drawLine = (data: number[], color: string) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.beginPath();
    for (let i = 0; i < shown; i += 1) {
      const px = innerX + i * stepX;
      const py = zeroY - data[i] * scale;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();
  };
  drawLine(dif, "#dbe6f5");
  drawLine(dea, C.gold);

  for (let i = 1; i < shown; i += 1) {
    const cross = (dif[i - 1] - dea[i - 1]) * (dif[i] - dea[i]) < 0;
    if (!cross) continue;
    ctx.fillStyle = dif[i] > dea[i] ? C.up : C.down;
    ctx.beginPath();
    ctx.arc(innerX + i * stepX, zeroY - dif[i] * scale, 6, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.font = '500 22px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillStyle = "#dbe6f5";
  ctx.fillText("DIF", innerX, y + h - 38);
  ctx.fillStyle = C.gold;
  ctx.fillText("DEA", innerX + 70, y + h - 38);
  ctx.fillStyle = C.up;
  ctx.fillText("红柱=多头", innerX + 170, y + h - 38);
  ctx.fillStyle = C.down;
  ctx.fillText("绿柱=空头", innerX + 320, y + h - 38);
  ctx.fillStyle = C.sub;
  ctx.textAlign = "right";
  ctx.fillText("示意图", innerX + innerW, y + h - 38);
  ctx.textAlign = "left";
}

/** 固定种子的随机数，保证每一帧画出来的是同一段行情 */
function seeded(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let x = state;
    x = Math.imul(x ^ (x >>> 15), x | 1);
    x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
}

/** 合成一段更像真实行情的 K 线：趋势分段、跳空、影线、量能 */
function makeSeries(n = 110) {
  const rand = seeded(20261213);
  const bars: { open: number; high: number; low: number; close: number; volume: number }[] = [];
  let price = 100;
  let regime = 1;
  let vol = 0.9;
  for (let i = 0; i < n; i += 1) {
    if (i % 20 === 0) {
      regime = (i / 20) % 2 === 0 ? 1 : -1;
      vol = 0.55 + rand() * 0.9;
    }
    const gap = (rand() - 0.5) * vol * 0.7;
    const open = price + gap;
    const drift = regime * (0.16 + rand() * 0.22);
    const noise = (rand() - 0.5) * vol * 1.6;
    const close = open + drift + noise;
    const high = Math.max(open, close) + rand() * vol * 0.9;
    const low = Math.min(open, close) - rand() * vol * 0.9;
    const body = Math.abs(close - open);
    bars.push({ open, high, low, close, volume: 0.4 + body * 2 + rand() * 0.6 });
    price = close;
  }
  return bars;
}

function drawKlinePanel(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  progress: number,
  mark = "",
  indicator = "macd",
): void {
  ctx.fillStyle = C.panel;
  roundRect(ctx, x, y, w, h, 22);
  ctx.fill();
  ctx.strokeStyle = C.line;
  ctx.lineWidth = 1.5;
  ctx.stroke();

  const bars = makeSeries(90);
  const padX = 38;
  const innerX = x + padX;
  const innerW = w - padX * 2;
  const priceTop = y + 30;
  const priceH = h * 0.58;
  const subTop = priceTop + priceH + 26;
  const subH = h - (priceH + 60) - 44;

  const highs = bars.map((b) => b.high);
  const lows = bars.map((b) => b.low);
  const maxP = Math.max(...highs);
  const minP = Math.min(...lows);
  const scaleY = (value: number) => priceTop + priceH - ((value - minP) / (maxP - minP)) * priceH;

  const step = innerW / bars.length;
  const shown = Math.max(2, Math.floor(bars.length * Math.min(1, progress)));
  const closes = bars.map((b) => b.close);

  ctx.strokeStyle = "rgba(140,170,210,0.10)";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 3; i += 1) {
    const gy = priceTop + (priceH / 3) * i;
    ctx.beginPath();
    ctx.moveTo(innerX, gy);
    ctx.lineTo(innerX + innerW, gy);
    ctx.stroke();
  }

  // K 线
  bars.slice(0, shown).forEach((bar, index) => {
    const cx = innerX + index * step + step / 2;
    const up = bar.close >= bar.open;
    ctx.strokeStyle = up ? "rgba(255,107,94,0.9)" : "rgba(61,220,151,0.9)";
    ctx.fillStyle = up ? "rgba(255,107,94,0.9)" : "rgba(61,220,151,0.9)";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(cx, scaleY(bar.high));
    ctx.lineTo(cx, scaleY(bar.low));
    ctx.stroke();
    const bodyTop = scaleY(Math.max(bar.open, bar.close));
    const bodyH = Math.max(1.5, Math.abs(scaleY(bar.open) - scaleY(bar.close)));
    ctx.fillRect(cx - Math.max(2, step * 0.32), bodyTop, Math.max(3, step * 0.64), bodyH);
  });

  // 均线
  const ma = (period: number) =>
    bars.map((_, index) => {
      const startIdx = Math.max(0, index - period + 1);
      const slice = bars.slice(startIdx, index + 1);
      return slice.reduce((sum, bar) => sum + bar.close, 0) / slice.length;
    });
  const drawMa = (data: number[], color: string, width: number) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    for (let i = 0; i < shown; i += 1) {
      const px = innerX + i * step + step / 2;
      const py = scaleY(data[i]);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();
  };
  drawMa(ma(5), "rgba(219,230,245,0.75)", 2);
  drawMa(ma(20), "rgba(232,195,122,0.85)", 2);

  // 副图数据：支持 MACD / KDJ / RSI / 成交量
  const ema = (period: number, src: number[]) => {
    const k = 2 / (period + 1);
    const out: number[] = [];
    src.forEach((value, index) => out.push(index === 0 ? value : value * k + out[index - 1] * (1 - k)));
    return out;
  };

  let fast: number[] = [];
  let slow: number[] = [];
  let hist: number[] = [];
  let histMax = 1;
  let guides: number[] = [];
  let range: [number, number] = [-1, 1];

  if (indicator === "kdj") {
    let prevK = 50;
    let prevD = 50;
    fast = [];
    slow = [];
    bars.forEach((_, index) => {
      const startIdx = Math.max(0, index - 8);
      const window = bars.slice(startIdx, index + 1);
      const hh = Math.max(...window.map((b) => b.high));
      const ll = Math.min(...window.map((b) => b.low));
      const rsv = hh === ll ? 50 : ((bars[index].close - ll) / (hh - ll)) * 100;
      const k = (2 / 3) * prevK + (1 / 3) * rsv;
      const d = (2 / 3) * prevD + (1 / 3) * k;
      fast.push(k);
      slow.push(d);
      prevK = k;
      prevD = d;
    });
    guides = [20, 80];
    range = [0, 100];
  } else if (indicator === "rsi") {
    const period = 14;
    let gain = 0;
    let loss = 0;
    fast = [];
    bars.forEach((bar, index) => {
      if (index === 0) {
        fast.push(50);
        return;
      }
      const diff = bar.close - bars[index - 1].close;
      const up = Math.max(0, diff);
      const down = Math.max(0, -diff);
      gain = (gain * (period - 1) + up) / period;
      loss = (loss * (period - 1) + down) / period;
      const rs = loss === 0 ? 100 : gain / loss;
      fast.push(100 - 100 / (1 + rs));
    });
    slow = [];
    guides = [30, 70];
    range = [0, 100];
  } else if (indicator === "vol") {
    hist = bars.map((b) => b.volume);
    histMax = Math.max(...hist, 0.1);
    range = [0, histMax];
  } else {
    const ema12 = ema(12, closes);
    const ema26 = ema(26, closes);
    fast = closes.map((_, i) => ema12[i] - ema26[i]);
    slow = ema(9, fast);
    hist = fast.map((value, i) => (value - slow[i]) * 2);
    histMax = Math.max(...hist.map((v) => Math.abs(v)), 0.05);
    range = [-histMax, histMax];
  }

  const span = range[1] - range[0] || 1;
  const subY = (value: number) => subTop + subH - ((value - range[0]) / span) * subH;

  // 副图参考线
  ctx.strokeStyle = "rgba(140,170,210,0.16)";
  ctx.lineWidth = 1;
  if (guides.length) {
    guides.forEach((value) => {
      ctx.beginPath();
      ctx.moveTo(innerX, subY(value));
      ctx.lineTo(innerX + innerW, subY(value));
      ctx.stroke();
    });
  } else if (indicator === "macd") {
    ctx.beginPath();
    ctx.moveTo(innerX, subY(0));
    ctx.lineTo(innerX + innerW, subY(0));
    ctx.stroke();
  }

  // 副图柱状（MACD 柱 / 成交量）
  if (hist.length) {
    for (let i = 0; i < shown; i += 1) {
      const zero = indicator === "vol" ? range[0] : 0;
      const top = hist[i] >= 0 ? subY(hist[i]) : subY(zero);
      const height = Math.abs(subY(hist[i]) - subY(zero));
      const up = indicator === "vol" ? bars[i].close >= bars[i].open : hist[i] >= 0;
      ctx.fillStyle = up ? "rgba(255,107,94,0.7)" : "rgba(61,220,151,0.7)";
      ctx.fillRect(innerX + i * step, top, Math.max(2, step - 1.5), Math.max(1.5, height));
    }
  }

  const drawSubLine = (data: number[], color: string, width = 2) => {
    if (!data.length) return;
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    for (let i = 0; i < shown; i += 1) {
      const px = innerX + i * step + step / 2;
      const py = subY(data[i]);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();
  };
  drawSubLine(fast, "#dbe6f5");
  drawSubLine(slow, C.gold);

  // 交叉点
  const hasTwoLines = fast.length > 1 && slow.length > 1;
  if (hasTwoLines) {
    for (let i = 1; i < shown; i += 1) {
      const crossed = (fast[i - 1] - slow[i - 1]) * (fast[i] - slow[i]) < 0;
      if (!crossed) continue;
      ctx.fillStyle = fast[i] > slow[i] ? C.up : C.down;
      ctx.beginPath();
      ctx.arc(innerX + i * step + step / 2, subY(fast[i]), 5, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // 标注
  const markIndex = (() => {
    if ((mark === "golden" || mark === "death") && hasTwoLines) {
      for (let i = 8; i < shown; i += 1) {
        const crossed = (fast[i - 1] - slow[i - 1]) * (fast[i] - slow[i]) < 0;
        if (!crossed) continue;
        const golden = fast[i] > slow[i];
        if ((mark === "golden" && golden) || (mark === "death" && !golden)) return i;
      }
      return -1;
    }
    if (mark === "divergence") {
      const peaks: number[] = [];
      for (let i = 6; i < shown - 3; i += 1) {
        if (bars[i].close > bars[i - 3].close && bars[i].close > bars[i + 2].close) peaks.push(i);
      }
      return peaks.length >= 2 ? peaks[peaks.length - 2] : -1;
    }
    return -1;
  })();

  if (markIndex >= 0) {
    const cx = innerX + markIndex * step + step / 2;
    const cy = scaleY(bars[markIndex].close);
    const label = mark === "golden" ? "金叉" : mark === "death" ? "死叉" : "顶背离";
    const color = mark === "golden" ? C.up : mark === "death" ? C.down : C.gold;

    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(cx, cy, 13, 0, Math.PI * 2);
    ctx.stroke();

    const labelBelow = mark === "golden";
    const tailY = labelBelow ? cy + 52 : cy - 52;
    const headY = labelBelow ? cy + 17 : cy - 17;
    ctx.beginPath();
    ctx.moveTo(cx, tailY);
    ctx.lineTo(cx, headY);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(cx - 7, headY + (labelBelow ? 10 : -10));
    ctx.lineTo(cx + 7, headY + (labelBelow ? 10 : -10));
    ctx.lineTo(cx, headY);
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();

    ctx.font = '800 26px "Microsoft YaHei", Arial, sans-serif';
    const labelWidth = ctx.measureText(label).width + 26;
    const labelX = Math.min(innerX + innerW - labelWidth, Math.max(innerX, cx - labelWidth / 2));
    const labelY = labelBelow ? tailY + 6 : tailY - 44;
    ctx.fillStyle = "rgba(10, 18, 28, 0.9)";
    roundRect(ctx, labelX, labelY, labelWidth, 38, 19);
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.fillStyle = color;
    ctx.fillText(label, labelX + 13, labelY + 27);

    if (mark === "divergence") {
      const peaks: number[] = [];
      for (let i = 6; i < shown - 3; i += 1) {
        if (bars[i].close > bars[i - 3].close && bars[i].close > bars[i + 2].close) peaks.push(i);
      }
      const prev = peaks.length >= 2 ? peaks[peaks.length - 1] : -1;
      if (prev >= 0) {
        const px = innerX + prev * step + step / 2;
        const py = scaleY(bars[prev].close);
        ctx.setLineDash([6, 6]);
        ctx.strokeStyle = "rgba(232,195,122,0.65)";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(px, py);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(px, py, 6, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    }
  }

  // 刻度与图例
  ctx.font = '500 18px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillStyle = "rgba(143,162,187,0.75)";
  ctx.textAlign = "right";
  ctx.fillText(maxP.toFixed(1), x + w - 12, priceTop + 8);
  ctx.fillText(minP.toFixed(1), x + w - 12, priceTop + priceH + 4);
  ctx.textAlign = "left";

  const legend: Record<string, string> = {
    macd: "MACD 副图：白线 DIF / 金线 DEA / 柱子",
    kdj: "KDJ 副图：白线 K / 金线 D / 20-80 区间",
    rsi: "RSI 副图：70 以上超买，30 以下超卖",
    vol: "成交量副图：柱子越高，当天越活跃",
  };
  ctx.font = '500 20px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillStyle = "rgba(219,230,245,0.8)";
  ctx.fillText("MA5", innerX, y + h - 22);
  ctx.fillStyle = C.gold;
  ctx.fillText("MA20", innerX + 62, y + h - 22);
  ctx.fillStyle = C.sub;
  ctx.fillText(legend[indicator] || "", innerX + 150, y + h - 22);
  ctx.textAlign = "right";
  ctx.fillText("示意", innerX + innerW, y + h - 22);
  ctx.textAlign = "left";
}

function header(ctx: CanvasRenderingContext2D, pageLabel: string, progressRatio: number): void {
  ctx.fillStyle = C.faint;
  ctx.font = '600 25px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(title, 76, 112);
  ctx.textAlign = "right";
  ctx.fillText(pageLabel, 1004, 112);
  ctx.textAlign = "left";

  ctx.fillStyle = "rgba(255,255,255,0.07)";
  roundRect(ctx, 76, 134, 928, 4, 2);
  ctx.fill();
  ctx.fillStyle = C.gold;
  roundRect(ctx, 76, 134, 928 * Math.min(1, Math.max(0, progressRatio)), 4, 2);
  ctx.fill();
}

function footer(ctx: CanvasRenderingContext2D): void {
  if (subtitle) {
    ctx.fillStyle = C.faint;
    ctx.font = '500 23px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(subtitle, 76, 1802);
  }
  ctx.fillStyle = C.faint;
  ctx.font = '500 21px "Microsoft YaHei", Arial, sans-serif';
  ctx.textAlign = "right";
  ctx.fillText("教学演示 · 不构成投资建议", 1004, 1802);
  ctx.textAlign = "left";
}

function drawCover(ctx: CanvasRenderingContext2D, local: number): void {
  const appear = easeOut(local / 0.25);
  ctx.globalAlpha = appear;

  // 背景：一条淡淡的 K 线带，别抢标题
  const bars = makeSeries(60);
  const highs = bars.map((b) => b.high);
  const lows = bars.map((b) => b.low);
  const maxP = Math.max(...highs);
  const minP = Math.min(...lows);
  const areaX = 60;
  const areaW = 960;
  const areaTop = 1120;
  const areaH = 420;
  const step = areaW / bars.length;
  const scaleY = (value: number) => areaTop + areaH - ((value - minP) / (maxP - minP)) * areaH;
  ctx.globalAlpha = appear * 0.3;
  bars.forEach((bar, index) => {
    const cx = areaX + index * step + step / 2;
    const up = bar.close >= bar.open;
    ctx.strokeStyle = up ? "rgba(255,107,94,0.6)" : "rgba(61,220,151,0.6)";
    ctx.fillStyle = up ? "rgba(255,107,94,0.5)" : "rgba(61,220,151,0.5)";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(cx, scaleY(bar.high));
    ctx.lineTo(cx, scaleY(bar.low));
    ctx.stroke();
    ctx.fillRect(cx - 2.5, scaleY(Math.max(bar.open, bar.close)), 5, Math.max(1.5, Math.abs(scaleY(bar.open) - scaleY(bar.close))));
  });
  ctx.globalAlpha = appear;

  // 标题区：字号自适应，最多两行
  let titleSize = 92;
  let titleLines: string[] = [];
  // 优先排成一行，实在放不下才允许两行
  while (titleSize >= 60) {
    ctx.font = `800 ${titleSize}px "Microsoft YaHei", Arial, sans-serif`;
    titleLines = wrapText(ctx, title, 900);
    if (titleLines.length === 1) break;
    titleSize -= 4;
  }

  const blockTop = 520;
  ctx.fillStyle = C.gold;
  ctx.font = '700 27px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("Q U A N T O P   ·   教 学", 78, blockTop - 96);

  ctx.fillStyle = C.ink;
  ctx.font = `800 ${titleSize}px "Microsoft YaHei", Arial, sans-serif`;
  titleLines.slice(0, 2).forEach((line, index) => {
    ctx.fillText(line, 76, blockTop + index * (titleSize + 16));
  });

  const ruleY = blockTop + titleLines.slice(0, 2).length * (titleSize + 16) - 20;
  ctx.fillStyle = C.gold;
  ctx.fillRect(78, ruleY, 120, 5);

  if (subtitle) {
    ctx.fillStyle = C.sub;
    ctx.font = '500 34px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(subtitle, 78, ruleY + 76);
  }

  // 底部信息
  ctx.fillStyle = C.faint;
  ctx.font = '500 26px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`共 ${scenes.length} 段 · 约 ${Math.round(seconds)} 秒`, 78, 1740);

  const chips = ["概念", "用法", "优缺点", "误区"];
  let chipX = 78;
  chips.forEach((chip) => {
    ctx.font = '600 24px "Microsoft YaHei", Arial, sans-serif';
    const chipW = ctx.measureText(chip).width + 34;
    ctx.fillStyle = "rgba(232, 195, 122, 0.12)";
    roundRect(ctx, chipX, 1640, chipW, 46, 23);
    ctx.fill();
    ctx.strokeStyle = "rgba(232, 195, 122, 0.3)";
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.fillStyle = C.gold;
    ctx.fillText(chip, chipX + 17, 1671);
    chipX += chipW + 12;
  });
  ctx.globalAlpha = 1;
}

function drawToc(ctx: CanvasRenderingContext2D, local: number): void {
  ctx.fillStyle = C.ink;
  ctx.font = '800 62px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("本期内容", 76, 330);
  ctx.fillStyle = C.gold;
  ctx.fillRect(78, 356, 96, 5);

  const startY = 460;
  const perRow = Math.min(96, 1080 / Math.max(1, scenes.length));
  scenes.slice(0, 8).forEach((scene, index) => {
    const appear = easeOut((local - 0.1 - index * 0.06) / 0.12);
    if (appear <= 0.01) return;
    const rowY = startY + index * perRow;
    ctx.globalAlpha = appear;
    ctx.fillStyle = C.gold;
    ctx.font = '800 30px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(String(index + 1).padStart(2, "0"), 80, rowY);
    ctx.fillStyle = C.ink;
    ctx.font = '600 40px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(scene.title || "（未命名）", 156, rowY);
    ctx.strokeStyle = "rgba(140,170,210,0.12)";
    ctx.beginPath();
    ctx.moveTo(80, rowY + 30);
    ctx.lineTo(1000, rowY + 30);
    ctx.stroke();
    ctx.globalAlpha = 1;
  });
}

function drawScenePage(ctx: CanvasRenderingContext2D, scene: Scene, index: number, local: number): void {
  const alphaIn = easeOut(local / 0.14);
  const alphaOut = 1 - easeOut((local - 0.9) / 0.1);
  const alpha = Math.max(0, Math.min(alphaIn, alphaOut));
  ctx.globalAlpha = alpha;

  // 章节标签
  ctx.fillStyle = C.gold;
  ctx.font = '700 26px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`第 ${String(index + 1).padStart(2, "0")} 讲`, 78, 236);

  ctx.font = '800 64px "Microsoft YaHei", Arial, sans-serif';
  const titleLines = wrapText(ctx, scene.title || "", 900);
  titleLines.slice(0, 2).forEach((line, lineIndex) => {
    ctx.fillText(line, 76, 330 + lineIndex * 78);
  });
  const titleBottom = 330 + Math.max(1, titleLines.slice(0, 2).length) * 78;
  ctx.fillStyle = C.gold;
  ctx.fillRect(78, titleBottom - 34, 96, 5);

  // 正文
  const hasChart = scene.chart === "macd" || scene.chart === "kline";
  const maxTextHeight = hasChart ? 430 : 900;
  let fontSize = 40;
  let lineHeight = hasChart ? 70 : 92;
  // 先设好字号再折行，否则会沿用标题字体导致断行位置错乱
  ctx.font = `500 ${fontSize}px "Microsoft YaHei", Arial, sans-serif`;
  let lines = wrapText(ctx, scene.text, 840);
  // 纯文字页行数少，行距放大一点，别让下半屏空着
  const spacingFor = (count: number) =>
    hasChart ? 70 : count <= 4 ? 96 : count <= 6 ? 84 : 70;
  lineHeight = spacingFor(lines.length);
  while (lines.length * lineHeight > maxTextHeight && fontSize > 26) {
    fontSize -= 2;
    lineHeight = spacingFor(lines.length);
    ctx.font = `500 ${fontSize}px "Microsoft YaHei", Arial, sans-serif`;
    lines = wrapText(ctx, scene.text, 840);
  }
  const textTop = titleBottom + (hasChart ? 82 : 104);

  let cursor = textTop;
  lines.slice(0, 14).forEach((line, lineIndex) => {
    const appear = easeOut((local - 0.08 - lineIndex * 0.055) / 0.08);
    if (appear <= 0.01) return;
    ctx.globalAlpha = alpha * appear;
    if (line.trim()) {
      if (scene.tone === "pros" || scene.tone === "cons") {
        const good = scene.tone === "pros";
        ctx.fillStyle = good ? "rgba(61, 220, 151, 0.9)" : "rgba(255, 107, 94, 0.9)";
        ctx.font = '800 30px "Microsoft YaHei", Arial, sans-serif';
        ctx.fillText(good ? "✓" : "✕", 84, cursor);
        ctx.font = `500 ${fontSize}px "Microsoft YaHei", Arial, sans-serif`;
      } else {
        ctx.fillStyle = "rgba(232, 195, 122, 0.9)";
        ctx.beginPath();
        ctx.arc(88, cursor - 12, 4.5, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.fillStyle = C.ink;
      ctx.fillText(line, 122, cursor);
    }
    ctx.globalAlpha = alpha;
    cursor += lineHeight;
  });

  // 要点条
  if (scene.points) {
    const pointsAppear = easeOut((local - 0.45) / 0.12);
    if (pointsAppear > 0.01) {
      ctx.globalAlpha = alpha * pointsAppear;
      const boxY = Math.min(1180, cursor + 20);
      ctx.fillStyle = "rgba(232, 195, 122, 0.1)";
      roundRect(ctx, 76, boxY, 928, 92, 18);
      ctx.fill();
      ctx.strokeStyle = "rgba(232, 195, 122, 0.35)";
      ctx.lineWidth = 1.5;
      ctx.stroke();
      ctx.fillStyle = C.gold;
      ctx.font = '700 24px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText("要点", 104, boxY + 38);
      ctx.fillStyle = C.ink;
      ctx.font = '600 32px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(scene.points.slice(0, 26), 176, boxY + 38);
      ctx.fillStyle = C.sub;
      ctx.font = '500 22px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(scene.points.slice(26, 56), 104, boxY + 72);
      ctx.globalAlpha = alpha;
      cursor = boxY + 92;
    }
  }

  // 上传的示意图（AI 生成图）：放大 / 推移 / 淡入
  if (scene.image) {
    const img = imageCache.get(scene.image);
    const appear = easeOut((local - 0.05) / 0.22);
    if (img && appear > 0.01) {
      const boxX = 76;
      const boxW = 928;
      const boxH = 620;
      const boxY = Math.min(1120, Math.max(cursor + 40, 700));
      const effect = scene.imageEffect || "zoom";
      const scale = effect === "zoom" ? 1 + 0.14 * local : 1;
      const ratio = Math.min(boxW / img.width, boxH / img.height) * scale;
      const drawW = img.width * ratio;
      const drawH = img.height * ratio;
      const offsetX =
        effect === "pan" ? (boxW - drawW) * (0.5 - 0.35 * Math.min(1, local * 1.4)) : (boxW - drawW) / 2;
      const drawY = (boxH - drawH) / 2;

      ctx.save();
      ctx.globalAlpha = alpha * appear;
      ctx.beginPath();
      roundRect(ctx, boxX, boxY, boxW, boxH, 22);
      ctx.clip();
      ctx.fillStyle = "rgba(10, 16, 26, 0.9)";
      ctx.fillRect(boxX, boxY, boxW, boxH);
      ctx.drawImage(img, boxX + offsetX, boxY + drawY, drawW, drawH);
      ctx.restore();

      ctx.save();
      ctx.globalAlpha = alpha * appear;
      ctx.strokeStyle = C.line;
      ctx.lineWidth = 1.5;
      roundRect(ctx, boxX, boxY, boxW, boxH, 22);
      ctx.stroke();
      ctx.restore();
    }
  }

  // 示意图
  if (hasChart && !scene.image) {
    const chartProgress = Math.min(1, Math.max(0, (local - 0.14) / 0.4));
    if (chartProgress > 0) {
      // 给上方的要点条留出空间，标注箭头才不会压到它
      const chartY = Math.min(1120, Math.max(cursor + 50, 720));
      ctx.globalAlpha = alpha * easeOut(chartProgress * 3);
      if (scene.chart === "kline")
        drawKlinePanel(
          ctx,
          76,
          chartY,
          928,
          640,
          chartProgress,
          scene.mark || "",
          scene.indicator || "macd",
        );
      else drawMacd(ctx, 76, chartY, 928, 470, chartProgress);
      ctx.globalAlpha = alpha;
    }
  }

  ctx.globalAlpha = 1;
}

function drawOutro(ctx: CanvasRenderingContext2D, local: number): void {
  const appear = easeOut(local / 0.25);
  ctx.globalAlpha = appear;
  ctx.fillStyle = C.ink;
  ctx.font = '800 62px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("记住这三句话", 76, 520);
  ctx.fillStyle = C.gold;
  ctx.fillRect(78, 546, 96, 5);

  const takeaways = scenes
    .map((scene) => scene.points)
    .filter((value): value is string => Boolean(value))
    .slice(0, 3);
  const list = takeaways.length ? takeaways : scenes.slice(0, 3).map((scene) => scene.title);

  list.forEach((item, index) => {
    const lineAppear = easeOut((local - 0.2 - index * 0.1) / 0.15);
    ctx.globalAlpha = appear * Math.max(0, lineAppear);
    const y = 680 + index * 150;
    ctx.fillStyle = C.gold;
    ctx.font = '800 42px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(String(index + 1), 80, y);
    ctx.fillStyle = C.ink;
    ctx.font = '600 40px "Microsoft YaHei", Arial, sans-serif';
    const wrapped = wrapText(ctx, item, 820).slice(0, 2);
    wrapped.forEach((line, lineIndex) => {
      ctx.fillText(line, 150, y + lineIndex * 52);
    });
  });

  ctx.globalAlpha = appear;
  ctx.fillStyle = C.faint;
  ctx.font = '500 26px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("下期见 · 记得收藏", 78, 1740);
  ctx.globalAlpha = 1;
}

type Page = { kind: "cover" | "toc" | "scene" | "outro"; scene?: number };

function buildTimeline(): { start: number; end: number; page: Page }[] {
  // 权重按「秒」给：封面 2.5s、目录 3s、每段 11s、总结 3.5s
  const weights: { weight: number; page: Page }[] = [
    { weight: 2.5, page: { kind: "cover" } },
    { weight: 3, page: { kind: "toc" } },
    ...scenes.map((_, index) => ({ weight: 11, page: { kind: "scene" as const, scene: index } })),
    { weight: 3.5, page: { kind: "outro" } },
  ];
  const total = weights.reduce((sum, item) => sum + item.weight, 0);
  let cursor = 0;
  return weights.map((item) => {
    const start = cursor;
    cursor += item.weight / total;
    return { start, end: cursor, page: item.page };
  });
}


/* ---------------- 浅色画报风 ---------------- */
const L = {
  bg: "#eaf2fb",
  bgSoft: "#dfeafa",
  card: "#ffffff",
  ink: "#14243a",
  sub: "#5b7188",
  accent: "#2f6fb3",
  gold: "#e0a63c",
  up: "#e2574c",
  down: "#3f9e7c",
  chip: "#dbe9f8",
};

let lightStyle = false;

function lightBackground(ctx: CanvasRenderingContext2D): void {
  ctx.fillStyle = L.bg;
  ctx.fillRect(0, 0, 1080, 1920);
  const blob = (cx: number, cy: number, r: number, color: string) => {
    const g = ctx.createRadialGradient(cx, cy, 10, cx, cy, r);
    g.addColorStop(0, color);
    g.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = g;
    ctx.fillRect(cx - r, cy - r, r * 2, r * 2);
  };
  blob(120, 160, 420, "rgba(190, 214, 240, 0.75)");
  blob(980, 1720, 460, "rgba(206, 226, 245, 0.8)");
}

function lightPill(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  size: number,
  bg: string,
  color: string,
): number {
  ctx.font = `700 ${size}px "Microsoft YaHei", Arial, sans-serif`;
  const width = ctx.measureText(text).width + size * 1.1;
  ctx.fillStyle = bg;
  roundRect(ctx, x, y - size * 1.1, width, size * 1.7, size * 0.85);
  ctx.fill();
  ctx.fillStyle = color;
  ctx.fillText(text, x + size * 0.55, y);
  return width;
}

function lightCover(ctx: CanvasRenderingContext2D, local: number): void {
  const appear = easeOut(local / 0.22);
  ctx.globalAlpha = appear;
  ctx.fillStyle = L.accent;
  ctx.font = '700 26px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("Q U A N T O P  ·  教 学", 76, 520);

  let size = 104;
  let lines: string[] = [];
  while (size >= 64) {
    ctx.font = `800 ${size}px "Microsoft YaHei", Arial, sans-serif`;
    lines = wrapText(ctx, title, 900);
    if (lines.length <= 2) break;
    size -= 6;
  }
  ctx.fillStyle = L.ink;
  lines.slice(0, 2).forEach((line, index) => ctx.fillText(line, 76, 640 + index * (size + 12)));

  if (subtitle) {
    lightPill(ctx, subtitle, 78, 640 + lines.slice(0, 2).length * (size + 12) + 40, 34, L.chip, L.accent);
  }

  // 卡片里画一段淡化的 K 线
  const cardY = 1020;
  ctx.fillStyle = L.card;
  roundRect(ctx, 60, cardY, 960, 520, 36);
  ctx.fill();
  const bars = makeSeries(70);
  const highs = bars.map((b) => b.high);
  const lows = bars.map((b) => b.low);
  const maxP = Math.max(...highs);
  const minP = Math.min(...lows);
  const innerX = 110;
  const innerW = 860;
  const top = cardY + 60;
  const height = 400;
  const step = innerW / bars.length;
  const palette = ["#7fb3e0", "#f2a488", "#9ad0b6", "#f4c86a"];
  bars.forEach((bar, index) => {
    const cx = innerX + index * step + step / 2;
    const scaleY = (v: number) => top + height - ((v - minP) / (maxP - minP)) * height;
    const up = bar.close >= bar.open;
    ctx.strokeStyle = up ? "#e2574c" : "#3f9e7c";
    ctx.fillStyle = palette[index % palette.length];
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(cx, scaleY(bar.high));
    ctx.lineTo(cx, scaleY(bar.low));
    ctx.stroke();
    const bodyTop = scaleY(Math.max(bar.open, bar.close));
    ctx.fillRect(cx - 3, bodyTop, 6, Math.max(2, Math.abs(scaleY(bar.open) - scaleY(bar.close))));
  });

  ctx.fillStyle = L.sub;
  ctx.font = '500 26px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`共 ${scenes.length} 段 · 约 ${Math.round(seconds)} 秒`, 76, 1740);
  ctx.globalAlpha = 1;
}

function lightKline(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  progress: number,
  mark: string,
  indicator: string,
): void {
  ctx.fillStyle = L.card;
  roundRect(ctx, x, y, w, h, 30);
  ctx.fill();

  const bars = makeSeries(70);
  const padX = 46;
  const innerX = x + padX;
  const innerW = w - padX * 2;
  const priceTop = y + 60;
  const priceH = h * 0.5;
  const subTop = priceTop + priceH + 60;
  const subH = h - priceH - 190;

  const maxP = Math.max(...bars.map((b) => b.high));
  const minP = Math.min(...bars.map((b) => b.low));
  const scaleY = (v: number) => priceTop + priceH - ((v - minP) / (maxP - minP)) * priceH;
  const step = innerW / bars.length;
  const shown = Math.max(2, Math.floor(bars.length * Math.min(1, progress)));
  const closes = bars.map((b) => b.close);
  const palette = ["#8fbbe4", "#f0a58c", "#9ccfb7", "#f3c96d", "#b9a7e0"];

  // 网格
  ctx.strokeStyle = "rgba(47,111,179,0.10)";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 3; i += 1) {
    const gy = priceTop + (priceH / 3) * i;
    ctx.beginPath();
    ctx.moveTo(innerX, gy);
    ctx.lineTo(innerX + innerW, gy);
    ctx.stroke();
  }

  bars.slice(0, shown).forEach((bar, index) => {
    const cx = innerX + index * step + step / 2;
    const up = bar.close >= bar.open;
    ctx.strokeStyle = up ? "rgba(226,87,76,0.85)" : "rgba(63,158,124,0.85)";
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(cx, scaleY(bar.high));
    ctx.lineTo(cx, scaleY(bar.low));
    ctx.stroke();
    ctx.fillStyle = palette[index % palette.length];
    const bodyTop = scaleY(Math.max(bar.open, bar.close));
    ctx.fillRect(cx - 4, bodyTop, 8, Math.max(2, Math.abs(scaleY(bar.open) - scaleY(bar.close))));
  });

  // 均线
  const ma = (period: number) =>
    bars.map((_, index) => {
      const startIdx = Math.max(0, index - period + 1);
      const slice = bars.slice(startIdx, index + 1);
      return slice.reduce((sum, b) => sum + b.close, 0) / slice.length;
    });
  const drawMa = (data: number[], color: string) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.beginPath();
    for (let i = 0; i < shown; i += 1) {
      const px = innerX + i * step + step / 2;
      const py = scaleY(data[i]);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();
  };
  drawMa(ma(5), "rgba(120,140,165,0.7)");
  drawMa(ma(20), "rgba(120,160,120,0.75)");

  // 副图
  const ema = (period: number, src: number[]) => {
    const k = 2 / (period + 1);
    const out: number[] = [];
    src.forEach((v, i) => out.push(i === 0 ? v : v * k + out[i - 1] * (1 - k)));
    return out;
  };
  const ema12 = ema(12, closes);
  const ema26 = ema(26, closes);
  const dif = closes.map((_, i) => ema12[i] - ema26[i]);
  const dea = ema(9, dif);
  const maxAbs = Math.max(...dif.map((v) => Math.abs(v)), 0.05);
  const zeroY = subTop + subH * 0.5;

  ctx.strokeStyle = "rgba(47,111,179,0.16)";
  ctx.beginPath();
  ctx.moveTo(innerX, zeroY);
  ctx.lineTo(innerX + innerW, zeroY);
  ctx.stroke();

  for (let i = 0; i < shown; i += 1) {
    const value = (dif[i] - dea[i]) * 2;
    const barH = (Math.abs(value) / (maxAbs * 2)) * (subH * 0.42);
    ctx.fillStyle = value >= 0 ? "rgba(240,150,120,0.75)" : "rgba(120,196,170,0.75)";
    ctx.fillRect(innerX + i * step, value >= 0 ? zeroY - barH : zeroY, Math.max(2, step - 2), Math.max(1.5, barH));
  }

  const dScale = (subH * 0.4) / maxAbs;
  const drawLine = (data: number[], color: string) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.beginPath();
    for (let i = 0; i < shown; i += 1) {
      const px = innerX + i * step + step / 2;
      const py = zeroY - data[i] * dScale;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();
  };
  drawLine(dif, "#2f6fb3");
  drawLine(dea, "#e0a63c");

  // 标注
  if (mark === "golden" || mark === "death") {
    for (let i = 8; i < shown; i += 1) {
      const crossed = (dif[i - 1] - dea[i - 1]) * (dif[i] - dea[i]) < 0;
      if (!crossed) continue;
      const golden = dif[i] > dea[i];
      if ((mark === "golden" && !golden) || (mark === "death" && golden)) continue;
      const cx = innerX + i * step + step / 2;
      const cy = scaleY(bars[i].close);
      ctx.strokeStyle = L.gold;
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.arc(cx, cy, 20, 0, Math.PI * 2);
      ctx.stroke();
      ctx.fillStyle = L.card;
      const label = golden ? "金叉" : "死叉";
      ctx.font = '800 24px "Microsoft YaHei", Arial, sans-serif';
      const lw = ctx.measureText(label).width + 26;
      roundRect(ctx, cx - lw / 2, cy - 62, lw, 38, 19);
      ctx.fill();
      ctx.strokeStyle = L.gold;
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.fillStyle = L.gold;
      ctx.fillText(label, cx - lw / 2 + 13, cy - 36);
      break;
    }
  }

  ctx.fillStyle = L.sub;
  ctx.font = '500 20px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(indicator === "kdj" ? "K / D" : "DIF / DEA", innerX, y + h - 24);
}

function lightScene(ctx: CanvasRenderingContext2D, scene: Scene, index: number, local: number): void {
  const alpha = Math.min(easeOut(local / 0.12), 1 - easeOut((local - 0.9) / 0.1));
  ctx.globalAlpha = Math.max(0, alpha);

  // 标题
  ctx.fillStyle = L.accent;
  ctx.font = '700 26px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`第 ${String(index + 1).padStart(2, "0")} 讲`, 76, 150);

  let size = 68;
  let lines: string[] = [];
  while (size >= 46) {
    ctx.font = `800 ${size}px "Microsoft YaHei", Arial, sans-serif`;
    lines = wrapText(ctx, scene.title, 900);
    if (lines.length <= 2) break;
    size -= 4;
  }
  ctx.fillStyle = L.ink;
  lines.slice(0, 2).forEach((line, i) => ctx.fillText(line, 76, 240 + i * (size + 10)));
  const titleBottom = 240 + lines.slice(0, 2).length * (size + 10);

  if (scene.points) {
    lightPill(ctx, scene.points, 78, titleBottom + 20, 30, "#ffffff", L.accent);
  }

  // 正文
  ctx.font = '500 38px "Microsoft YaHei", Arial, sans-serif';
  let bodySize = 38;
  let lineHeight = 62;
  let bodyLines = wrapText(ctx, scene.text, 900);
  const budget = scene.chart || scene.image ? 330 : 700;
  while (bodyLines.length * lineHeight > budget && bodySize > 24) {
    bodySize -= 2;
    lineHeight = Math.round(bodySize * 1.62);
    ctx.font = `500 ${bodySize}px "Microsoft YaHei", Arial, sans-serif`;
    bodyLines = wrapText(ctx, scene.text, 900);
  }
  const textTop = titleBottom + (scene.points ? 110 : 80);
  bodyLines.slice(0, 12).forEach((line, i) => {
    if (!line.trim()) return;
    ctx.fillStyle = L.accent;
    ctx.beginPath();
    ctx.arc(84, textTop + i * lineHeight - 12, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = L.ink;
    ctx.font = `500 ${bodySize}px "Microsoft YaHei", Arial, sans-serif`;
    ctx.fillText(line, 112, textTop + i * lineHeight);
  });

  const cursor = textTop + bodyLines.slice(0, 12).length * lineHeight;

  if (scene.image) {
    const img = imageCache.get(scene.image);
    const appear = easeOut((local - 0.05) / 0.22);
    if (img && appear > 0.01) {
      const boxX = 60;
      const boxY = Math.min(1180, Math.max(cursor + 30, 760));
      const boxW = 960;
      const boxH = 560;
      const effect = scene.imageEffect || "zoom";
      const scale = effect === "zoom" ? 1 + 0.14 * local : 1;
      const ratio = Math.min(boxW / img.width, boxH / img.height) * scale;
      const drawW = img.width * ratio;
      const drawH = img.height * ratio;
      ctx.globalAlpha = Math.max(0, alpha * appear);
      ctx.save();
      ctx.beginPath();
      roundRect(ctx, boxX, boxY, boxW, boxH, 30);
      ctx.clip();
      ctx.fillStyle = L.card;
      ctx.fillRect(boxX, boxY, boxW, boxH);
      ctx.drawImage(img, boxX + (boxW - drawW) / 2, boxY + (boxH - drawH) / 2, drawW, drawH);
      ctx.restore();
    }
  } else if (scene.chart === "kline") {
    const chartProgress = Math.min(1, Math.max(0, (local - 0.04) / 0.26));
    if (chartProgress > 0) {
      const boxY = Math.min(1120, Math.max(cursor + 30, 720));
      ctx.globalAlpha = Math.max(0, alpha * easeOut(chartProgress * 3));
      lightKline(ctx, 60, boxY, 960, 660, chartProgress, scene.mark || "", scene.indicator || "macd");
    }
  }

  ctx.globalAlpha = 1;
}

function lightOutro(ctx: CanvasRenderingContext2D, local: number): void {
  const appear = easeOut(local / 0.2);
  ctx.globalAlpha = appear;
  ctx.fillStyle = L.ink;
  ctx.font = '800 64px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("记住这三句话", 76, 520);

  const takeaways = scenes
    .map((scene) => scene.points)
    .filter((v): v is string => Boolean(v))
    .slice(0, 3);
  takeaways.forEach((item, index) => {
    const a = easeOut((local - 0.15 - index * 0.1) / 0.15);
    ctx.globalAlpha = appear * Math.max(0, a);
    const y = 700 + index * 190;
    ctx.fillStyle = L.card;
    roundRect(ctx, 60, y - 62, 960, 150, 28);
    ctx.fill();
    ctx.fillStyle = L.accent;
    ctx.beginPath();
    ctx.arc(120, y + 12, 34, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.font = '800 32px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(String(index + 1), 108, y + 24);
    ctx.fillStyle = L.ink;
    ctx.font = '600 38px "Microsoft YaHei", Arial, sans-serif';
    wrapText(ctx, item, 720).slice(0, 2).forEach((line, i) => ctx.fillText(line, 180, y + 4 + i * 50));
  });
  ctx.globalAlpha = appear;
  ctx.fillStyle = L.sub;
  ctx.font = '500 26px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("下期见 · 记得收藏", 78, 1740);
  ctx.globalAlpha = 1;
}

function drawLightFrame(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;

  lightBackground(ctx);
  if (loadError || scenes.length === 0) {
    ctx.fillStyle = L.ink;
    ctx.font = '600 34px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(loadError || "讲稿为空", 80, 200);
    return;
  }

  const timeline = buildTimeline();
  const segment = timeline.find((item) => progress < item.end) ?? timeline[timeline.length - 1];
  const local = Math.min(1, Math.max(0, (progress - segment.start) / (segment.end - segment.start)));

  if (segment.page.kind === "cover") {
    lightCover(ctx, local);
    return;
  }
  if (segment.page.kind === "toc") {
    ctx.fillStyle = L.ink;
    ctx.font = '800 60px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText("本期内容", 76, 300);
    scenes.slice(0, 8).forEach((scene, index) => {
      const a = easeOut((local - 0.1 - index * 0.06) / 0.12);
      if (a <= 0.01) return;
      ctx.globalAlpha = a;
      const y = 430 + index * 92;
      ctx.fillStyle = L.accent;
      ctx.font = '800 28px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(String(index + 1).padStart(2, "0"), 80, y);
      ctx.fillStyle = L.ink;
      ctx.font = '600 38px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(scene.title || "", 150, y);
      ctx.globalAlpha = 1;
    });
    return;
  }
  if (segment.page.kind === "outro") {
    lightOutro(ctx, local);
    return;
  }
  lightScene(ctx, scenes[segment.page.scene ?? 0], segment.page.scene ?? 0, local);
}

function drawFrame(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;

  drawPhase = progress;

  if (lightStyle) {
    drawLightFrame(progress);
    return;
  }

  drawBackground(ctx);
  if (loadError || scenes.length === 0) {
    ctx.fillStyle = "#fff";
    ctx.font = '600 34px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(loadError || "讲稿为空", 80, 200);
    return;
  }

  const timeline = buildTimeline();
  const segment = timeline.find((item) => progress < item.end) ?? timeline[timeline.length - 1];
  const local = Math.min(1, Math.max(0, (progress - segment.start) / (segment.end - segment.start)));

  if (segment.page.kind === "cover") {
    drawCover(ctx, local);
    return;
  }

  header(
    ctx,
    segment.page.kind === "toc"
      ? "目录"
      : segment.page.kind === "outro"
        ? "总结"
        : `${String((segment.page.scene ?? 0) + 1).padStart(2, "0")} / ${String(scenes.length).padStart(2, "0")}`,
    progress,
  );

  currentScene = segment.page.scene ?? -1;
  if (segment.page.kind === "toc") drawToc(ctx, local);
  else if (segment.page.kind === "outro") drawOutro(ctx, local);
  else drawScenePage(ctx, scenes[segment.page.scene ?? 0], segment.page.scene ?? 0, local);

  footer(ctx);

  // 段落之间轻微压暗，避免硬切
  const dip = Math.max(0, 1 - local / 0.045, (local - 0.955) / 0.045);
  if (dip > 0.01) {
    ctx.fillStyle = `rgba(2, 5, 10, ${Math.min(0.75, dip * 0.75)})`;
    ctx.fillRect(0, 0, 1080, 1920);
  }
}

async function loadScript(jobId: string): Promise<void> {
  try {
    const response = await fetch(`/api/video/lesson-script/${jobId}`);
    if (!response.ok) throw new Error(`讲稿加载失败（${response.status}）`);
    const data = await response.json();
    title = data.title || "指标教学";
    subtitle = data.subtitle || "";
    scenes = Array.isArray(data.scenes) ? data.scenes : [];
    seconds = Number(data.video_seconds) || 60;
    lightStyle = String(data.style || "") === "light";
    await preloadImages(scenes);
    if (scenes.length === 0) loadError = "讲稿没有内容";
  } catch (err) {
    loadError = err instanceof Error ? err.message : "加载失败";
  }
}

onMounted(async () => {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  if (renderMode.value) document.body.style.margin = "0";
  await loadScript(params.get("job") || "");
  if (loadError || scenes.length === 0) {
    // Do not advertise a renderer for an error placeholder.
    window.__videoRendererReady = false;
    return;
  }

  const canvas = canvasEl.value;
  if (!canvas) return;
  drawFrame(0);
  window.__renderVideoFrame = (frameIndex: number, totalFrames: number) => {
    const total = Math.max(1, totalFrames);
    drawFrame(Math.min(1, Math.max(0, frameIndex / (total - 1))));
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
.lesson-page {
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
