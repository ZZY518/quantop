<template>
  <div class="lesson-page">
    <canvas ref="canvasEl" width="1080" height="1920"></canvas>
    <p class="hint" v-if="!renderMode">教学视频渲染页（1080×1920）。</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";

type Scene = { title: string; text: string; chart: string };

const canvasEl = ref<HTMLCanvasElement | null>(null);
const renderMode = ref(false);

const C = {
  bgTop: "#0b1524",
  bgBottom: "#05080f",
  ink: "#f4f7fc",
  sub: "#8ea0b8",
  gold: "#e8c37a",
  up: "#ff6b5e",
  down: "#3ddc97",
  line: "rgba(140, 170, 210, 0.16)",
  panel: "rgba(18, 30, 46, 0.9)",
};

let title = "指标教学";
let subtitle = "";
let scenes: Scene[] = [];
let seconds = 60;
let loadError = "";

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

/** 画一条示意 MACD：柱状图 + DIF/DEA 双线，用来配合讲解 */
function drawMacd(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, progress: number): void {
  ctx.fillStyle = C.panel;
  roundRect(ctx, x, y, w, h, 22);
  ctx.fill();
  ctx.strokeStyle = C.line;
  ctx.lineWidth = 1.5;
  ctx.stroke();

  const innerX = x + 40;
  const innerY = y + 40;
  const innerW = w - 80;
  const innerH = h - 110;
  const zeroY = innerY + innerH * 0.55;

  const n = 120;
  const price: number[] = [];
  for (let i = 0; i < n; i += 1) {
    price.push(
      100 + 9 * Math.sin(i / 11) + 5 * Math.sin(i / 4.5) + 3 * Math.sin(i / 23) + i * 0.12,
    );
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

  // 柱状图
  for (let i = 0; i < shown; i += 1) {
    const barH = (hist[i] / maxAbs) * histH;
    ctx.fillStyle = hist[i] >= 0 ? "rgba(255, 107, 94, 0.75)" : "rgba(61, 220, 151, 0.75)";
    const barX = innerX + i * stepX;
    ctx.fillRect(barX, zeroY - Math.max(0, barH), Math.max(2, stepX - 1.5), Math.abs(barH));
  }

  // 零轴
  ctx.strokeStyle = C.line;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(innerX, zeroY);
  ctx.lineTo(innerX + innerW, zeroY);
  ctx.stroke();

  // DIF / DEA 线（画在零轴上方区域，按比例缩放到上半部分）
  const scale = innerH * 0.36 / Math.max(...dif.map((v) => Math.abs(v)), 0.8);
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

  // 金叉/死叉标记
  for (let i = 1; i < shown; i += 1) {
    const cross = (dif[i - 1] - dea[i - 1]) * (dif[i] - dea[i]) < 0;
    if (!cross) continue;
    const golden = dif[i] > dea[i];
    ctx.fillStyle = golden ? C.up : C.down;
    ctx.beginPath();
    ctx.arc(innerX + i * stepX, zeroY - dif[i] * scale, 6, 0, Math.PI * 2);
    ctx.fill();
  }

  // 图例
  ctx.font = '500 22px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillStyle = "#dbe6f5";
  ctx.fillText("DIF", innerX, y + h - 42);
  ctx.fillStyle = C.gold;
  ctx.fillText("DEA", innerX + 70, y + h - 42);
  ctx.fillStyle = C.up;
  ctx.fillText("红柱=多头", innerX + 170, y + h - 42);
  ctx.fillStyle = C.down;
  ctx.fillText("绿柱=空头", innerX + 320, y + h - 42);
  ctx.fillStyle = C.sub;
  ctx.textAlign = "right";
  ctx.fillText("示意图", innerX + innerW, y + h - 42);
  ctx.textAlign = "left";
}

function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const out: string[] = [];
  text.split(/\r?\n/).forEach((line) => {
    const trimmed = line.trim();
    if (!trimmed) return;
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

function drawScene(ctx: CanvasRenderingContext2D, scene: Scene, index: number, local: number): void {
  const alphaIn = easeOut(local / 0.12);
  const alphaOut = 1 - easeOut((local - 0.92) / 0.08);
  const alpha = Math.max(0, Math.min(alphaIn, alphaOut));
  ctx.globalAlpha = alpha;

  // 顶部：课程标题 + 段号
  ctx.fillStyle = C.sub;
  ctx.font = '600 26px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(title, 76, 120);
  ctx.textAlign = "right";
  ctx.fillText(`${String(index + 1).padStart(2, "0")} / ${String(scenes.length).padStart(2, "0")}`, 1004, 120);
  ctx.textAlign = "left";

  // 进度线
  const progressRatio = (index + local) / Math.max(1, scenes.length);
  ctx.fillStyle = "rgba(255,255,255,0.08)";
  roundRect(ctx, 76, 142, 928, 5, 3);
  ctx.fill();
  ctx.fillStyle = C.gold;
  roundRect(ctx, 76, 142, 928 * progressRatio, 5, 3);
  ctx.fill();

  // 场景标题
  const textLines = wrapText(ctx, scene.text, 880);
  const hasChart = scene.chart === "macd";

  // 内容整体垂直居中，别都挤在上半屏
  const lineHeightConst = 72;
  const visibleLines = Math.min(textLines.length, 8);
  const contentHeight = 110 + visibleLines * lineHeightConst + (hasChart ? 500 : 0);
  const titleY = Math.max(260, 240 + (1460 - contentHeight) / 2);

  ctx.fillStyle = C.gold;
  const titleSize = scene.title.length > 12 ? 54 : 66;
  ctx.font = `800 ${titleSize}px "Microsoft YaHei", Arial, sans-serif`;
  ctx.fillText(scene.title, 76, titleY);

  ctx.fillStyle = C.gold;
  ctx.fillRect(78, titleY + 26, 96, 4);

  // 正文：逐行出现
  ctx.font = '500 42px "Microsoft YaHei", Arial, sans-serif';
  const lineHeight = lineHeightConst;
  const startY = titleY + 120;
  textLines.slice(0, 8).forEach((line, lineIndex) => {
    const threshold = 0.08 + lineIndex * 0.07;
    const lineAlpha = easeOut((local - threshold) / 0.08);
    if (lineAlpha <= 0.01) return;
    ctx.globalAlpha = alpha * lineAlpha;
    ctx.fillStyle = C.ink;
    ctx.fillText(line, 80, startY + lineIndex * lineHeight);
    ctx.globalAlpha = alpha;
  });

  // 示意图
  if (hasChart) {
    const chartProgress = Math.min(1, Math.max(0, (local - 0.12) / 0.4));
    if (chartProgress > 0) {
      const textBottom = startY + Math.min(textLines.length, 8) * lineHeight;
      const chartY = Math.min(1240, textBottom + 40);
      ctx.globalAlpha = alpha * easeOut(chartProgress * 2.5);
      drawMacd(ctx, 76, chartY, 928, 460, chartProgress);
      ctx.globalAlpha = alpha;
    }
  }

  // 页脚
  if (subtitle) {
    ctx.fillStyle = C.sub;
    ctx.font = '500 24px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(subtitle, 76, 1790);
  }
  ctx.fillStyle = C.sub;
  ctx.font = '500 22px "Microsoft YaHei", Arial, sans-serif';
  ctx.textAlign = "right";
  ctx.fillText("教学演示 · 不构成投资建议", 1004, 1790);
  ctx.textAlign = "left";

  ctx.globalAlpha = 1;
}

function drawError(message: string): void {
  const ctx = canvasEl.value?.getContext("2d");
  if (!ctx) return;
  ctx.fillStyle = C.bgBottom;
  ctx.fillRect(0, 0, 1080, 1920);
  ctx.fillStyle = "#fff";
  ctx.font = '600 36px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(message, 80, 200);
}

function drawFrame(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;

  if (loadError || scenes.length === 0) {
    drawError(loadError || "讲稿为空");
    return;
  }

  const bg = ctx.createLinearGradient(0, 0, 0, 1920);
  bg.addColorStop(0, C.bgTop);
  bg.addColorStop(1, C.bgBottom);
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 1080, 1920);

  const glow = ctx.createRadialGradient(540, 260, 40, 540, 260, 700);
  glow.addColorStop(0, "rgba(232, 195, 122, 0.12)");
  glow.addColorStop(1, "rgba(232, 195, 122, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 1080, 1000);

  const per = 1 / scenes.length;
  const index = Math.min(scenes.length - 1, Math.floor(progress / per));
  const local = Math.min(1, Math.max(0, (progress - index * per) / per));
  drawScene(ctx, scenes[index], index, local);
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
    if (scenes.length === 0) loadError = "讲稿没有内容";
  } catch (err) {
    loadError = err instanceof Error ? err.message : "加载失败";
  }
}

onMounted(async () => {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  const jobId = params.get("job") || "";
  if (renderMode.value) document.body.style.margin = "0";
  await loadScript(jobId);

  const canvas = canvasEl.value;
  if (!canvas) return;
  drawFrame(0);
  window.__renderVideoFrame = (frameIndex: number, totalFrames: number) => {
    const total = Math.max(1, totalFrames);
    drawFrame(Math.min(1, Math.max(0, frameIndex / (total - 1))));
    return canvas.toDataURL("image/png");
  };
  window.__videoRendererReady = true;
  void seconds;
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
