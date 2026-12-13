<template>
  <div class="rank-page">
    <canvas ref="canvasEl" class="rank-canvas" width="1080" height="1920"></canvas>
    <p class="hint" v-if="!renderMode">
      榜单视频渲染页（1080×1920）。点下面的按钮可以生成一条，用于自媒体的「今日新高」榜单。
    </p>
    <div class="controls" v-if="!renderMode">
      <button @click="submit" :disabled="submitting">{{ submitting ? "提交中" : "生成榜单视频" }}</button>
      <span class="muted" v-if="message">{{ message }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { apiPost } from "@/lib/api";

type RankItem = { symbol: string; name: string; pct: number };

const canvasEl = ref<HTMLCanvasElement | null>(null);
const submitting = ref(false);
const message = ref("");
const renderMode = ref(false);
const submittingState = ref(false);

const THEME = {
  bg: "#0a1120",
  panel: "#121c30",
  panelBorder: "#22304a",
  text: "#f2f5fa",
  muted: "#8a97ab",
  up: "#ef4444",
  down: "#16a34a",
  accent: "#f59e0b",
};

let items: RankItem[] = [];
let title = "创月新高";
let asOf = "";
let seconds = 20;
let ready = false;

function parseQuery(): void {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  title = params.get("title") || "创月新高";
  asOf = params.get("as_of") || "";
  seconds = Math.max(5, Math.min(60, Number(params.get("video_seconds") || 20)));
  const raw = params.get("items") || "";
  items = raw
    .split(";")
    .map((chunk) => chunk.split("|"))
    .filter((parts) => parts.length >= 3)
    .map((parts) => ({
      symbol: parts[0],
      name: decodeURIComponent(parts[1]),
      pct: Number(parts[2]) || 0,
    }))
    .sort((a, b) => b.pct - a.pct);
}

function roundedRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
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

function drawFrame(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;

  // 背景
  const gradient = ctx.createLinearGradient(0, 0, 0, 1920);
  gradient.addColorStop(0, "#0d1729");
  gradient.addColorStop(0.55, THEME.bg);
  gradient.addColorStop(1, "#070d18");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 1080, 1920);

  // 顶部光晕
  const glow = ctx.createRadialGradient(540, 120, 40, 540, 120, 520);
  glow.addColorStop(0, "rgba(245, 158, 11, 0.22)");
  glow.addColorStop(1, "rgba(245, 158, 11, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 1080, 640);

  ctx.textBaseline = "alphabetic";

  // 标题
  ctx.fillStyle = THEME.text;
  ctx.font = '800 76px "Microsoft YaHei", Arial, sans-serif';
  const titleText = `今日${title}`;
  ctx.fillText(titleText, 80, 190);

  ctx.fillStyle = THEME.muted;
  ctx.font = '500 34px "Microsoft YaHei", Arial, sans-serif';
  const subtitle = `共 ${items.length} 只 · 按涨幅排序${asOf ? ` · ${asOf}` : ""}`;
  ctx.fillText(subtitle, 82, 250);

  // 列表
  const listTop = 330;
  const listHeight = 1330;
  const rows = items.length || 1;
  // 按可用高度均分，行数多时自动压缩，保证不溢出
  const gap = Math.min(16, (listHeight / rows) * 0.12);
  const maxRow = rows <= 4 ? 200 : rows <= 8 ? 158 : 148;
  const rowHeight = Math.max(70, Math.min(maxRow, (listHeight - gap * (rows - 1)) / rows));
  const barLeft = 80;
  const barWidth = 920;
  const maxPct = Math.max(1, ...items.map((item) => Math.abs(item.pct)));
  const revealWindow = 0.72;
  const revealStart = 0.1;

  items.forEach((item, index) => {
    const rowTop = listTop + index * (rowHeight + gap);
    const threshold = revealStart + (index / rows) * revealWindow;
    const appear = Math.max(0, Math.min(1, (progress - threshold) / 0.06));
    if (appear <= 0) return;

    ctx.globalAlpha = appear;

    // 行底板
    ctx.fillStyle = THEME.panel;
    roundedRect(ctx, barLeft, rowTop, barWidth, rowHeight, 24);
    ctx.fill();
    ctx.strokeStyle = THEME.panelBorder;
    ctx.lineWidth = 2;
    ctx.stroke();

    // 涨幅条
    const barPct = Math.min(1, Math.abs(item.pct) / maxPct);
    const color = item.pct >= 0 ? THEME.up : THEME.down;
    ctx.fillStyle = color;
    ctx.globalAlpha = appear * 0.18;
    roundedRect(ctx, barLeft, rowTop, Math.max(60, barWidth * barPct), rowHeight, 24);
    ctx.fill();
    ctx.globalAlpha = appear;

    // 名次
    const badgeX = barLeft + 34;
    const badgeY = rowTop + rowHeight / 2;
    ctx.fillStyle = index < 3 ? THEME.accent : "#334155";
    ctx.beginPath();
    ctx.arc(badgeX + 26, badgeY, 26, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = index < 3 ? "#1f2937" : THEME.text;
    ctx.font = '800 30px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "center";
    ctx.fillText(String(index + 1), badgeX + 26, badgeY + 11);
    ctx.textAlign = "left";

    // 名称 / 代码
    const nameSize = rowHeight > 110 ? 42 : rowHeight > 88 ? 36 : 30;
    ctx.fillStyle = THEME.text;
    ctx.font = `800 ${nameSize}px "Microsoft YaHei", Arial, sans-serif`;
    const nameX = badgeX + 78;
    ctx.fillText(item.name, nameX, badgeY + 6);

    ctx.fillStyle = THEME.muted;
    ctx.font = '500 24px "Microsoft YaHei", Arial, sans-serif';
    if (rowHeight > 88) ctx.fillText(item.symbol, nameX, badgeY + 40);

    // 涨幅
    const pctText = `${item.pct >= 0 ? "+" : ""}${item.pct.toFixed(2)}%`;
    ctx.fillStyle = color;
    ctx.font = `800 ${rowHeight > 88 ? 46 : 38}px "Microsoft YaHei", Arial, sans-serif`;
    ctx.textAlign = "right";
    ctx.fillText(pctText, barLeft + barWidth - 36, badgeY + 16);
    ctx.textAlign = "left";

    ctx.globalAlpha = 1;
  });

  // 结尾
  if (progress > 0.9) {
    ctx.globalAlpha = Math.min(1, (progress - 0.9) / 0.06);
    ctx.fillStyle = THEME.muted;
    ctx.font = '500 30px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "center";
    ctx.fillText("历史数据不构成投资建议", 540, 1800);
    ctx.textAlign = "left";
    ctx.globalAlpha = 1;
  }
}

function setupRenderer(): void {
  const canvas = canvasEl.value;
  if (!canvas) return;

  drawFrame(0);

  window.__renderVideoFrame = (frameIndex: number, totalFrames: number) => {
    const total = Math.max(1, totalFrames);
    drawFrame(Math.min(1, Math.max(0, frameIndex / (total - 1))));
    return canvas.toDataURL("image/png");
  };
  ready = true;
  window.__videoRendererReady = true;
}

async function submit(): Promise<void> {
  submitting.value = true;
  message.value = "";
  try {
    const result = await apiPost<{ job_id: number; count: number }>("/video/rank-job", {
      days: 20,
      basis: "close",
      sort: "pct",
      limit: 10,
      video_seconds: 20,
    });
    message.value = `已提交任务 #${result.job_id}（${result.count} 只），到视频页下载`;
  } catch (err) {
    message.value = err instanceof Error ? err.message : "提交失败";
  } finally {
    submitting.value = false;
  }
}

declare global {
  interface Window {
    __renderVideoFrame?: (frameIndex: number, totalFrames: number) => string;
    __videoRendererReady?: boolean;
  }
}

onMounted(() => {
  parseQuery();
  if (items.length === 0) {
    message.value = "缺少榜单数据，请从「新高选股」页生成。";
    return;
  }
  setupRenderer();
  if (renderMode.value) {
    document.body.style.margin = "0";
  }
  void ready;
  void submittingState;
});
</script>

<style scoped>
.rank-page {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  padding: 16px;
}

.rank-canvas {
  width: min(360px, 90vw);
  height: auto;
  border-radius: 16px;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.25);
}

.hint {
  color: #64748b;
  font-size: 13px;
  max-width: 420px;
  text-align: center;
}

.controls {
  display: flex;
  align-items: center;
  gap: 10px;
}

.muted {
  color: #64748b;
  font-size: 13px;
}
</style>
