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

type RankItem = { symbol: string; name: string; pct: number; breakPct: number | null };

const canvasEl = ref<HTMLCanvasElement | null>(null);
const submitting = ref(false);
const message = ref("");
const renderMode = ref(false);

const C = {
  bgTop: "#0c1a2e",
  bgMid: "#0a111f",
  bgBottom: "#060b14",
  card: "rgba(23, 37, 58, 0.82)",
  cardEdge: "rgba(120, 160, 210, 0.20)",
  text: "#f3f7fd",
  muted: "#8b9ab3",
  up: "#ff4d4f",
  down: "#1fc98a",
  gold: "#f7c948",
  silver: "#cdd6e4",
  bronze: "#d98c5f",
  accent: "#f7c948",
};

let items: RankItem[] = [];
let title = "创月新高";
let asOf = "";
let seconds = 20;

const MEDALS = [C.gold, C.silver, C.bronze];

function parseQuery(): void {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  title = params.get("title") || "创月新高";
  asOf = params.get("as_of") || "";
  seconds = Math.max(5, Math.min(90, Number(params.get("video_seconds") || 20)));
  const raw = params.get("items") || "";
  items = raw
    .split(";")
    .map((chunk) => chunk.split("|"))
    .filter((parts) => parts.length >= 3)
    .map((parts) => ({
      symbol: parts[0],
      name: decodeURIComponent(parts[1]),
      pct: Number(parts[2]) || 0,
      breakPct: parts[3] ? Number(parts[3]) : null,
    }))
    .sort((a, b) => b.pct - a.pct);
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

function easeOut(t: number): number {
  return 1 - Math.pow(1 - Math.min(1, Math.max(0, t)), 3);
}

function drawBackground(ctx: CanvasRenderingContext2D): void {
  const gradient = ctx.createLinearGradient(0, 0, 0, 1920);
  gradient.addColorStop(0, C.bgTop);
  gradient.addColorStop(0.5, C.bgMid);
  gradient.addColorStop(1, C.bgBottom);
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 1080, 1920);

  // 顶部暖光
  const glow = ctx.createRadialGradient(540, 90, 30, 540, 90, 620);
  glow.addColorStop(0, "rgba(247, 201, 72, 0.20)");
  glow.addColorStop(0.5, "rgba(247, 201, 72, 0.06)");
  glow.addColorStop(1, "rgba(247, 201, 72, 0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 1080, 820);

  // 细网格
  ctx.strokeStyle = "rgba(140, 175, 220, 0.055)";
  ctx.lineWidth = 1;
  for (let x = 60; x < 1080; x += 60) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, 1920);
    ctx.stroke();
  }
  for (let y = 60; y < 1920; y += 60) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(1080, y);
    ctx.stroke();
  }

  // 底部渐隐
  const bottom = ctx.createLinearGradient(0, 1500, 0, 1920);
  bottom.addColorStop(0, "rgba(6, 11, 20, 0)");
  bottom.addColorStop(1, "rgba(4, 8, 15, 0.92)");
  ctx.fillStyle = bottom;
  ctx.fillRect(0, 1500, 1080, 420);
}

function drawHeader(ctx: CanvasRenderingContext2D, progress: number): void {
  const appear = easeOut(progress / 0.1);

  // 顶部小标签
  ctx.globalAlpha = appear;
  const chipText = `TOP ${items.length}`;
  ctx.font = '800 24px "Microsoft YaHei", Arial, sans-serif';
  const chipWidth = ctx.measureText(chipText).width + 34;
  ctx.fillStyle = "rgba(247, 201, 72, 0.16)";
  roundRect(ctx, 80, 96, chipWidth, 44, 22);
  ctx.fill();
  ctx.fillStyle = C.gold;
  ctx.fillText(chipText, 80 + 17, 126);

  // 主标题
  ctx.fillStyle = C.text;
  ctx.font = '800 82px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`今日${title}`, 78, 236);

  // 副标题
  ctx.fillStyle = C.muted;
  ctx.font = '500 32px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`共 ${items.length} 只 · 按涨幅排序${asOf ? ` · ${asOf}` : ""}`, 80, 292);

  ctx.globalAlpha = 1;
}

function drawRows(ctx: CanvasRenderingContext2D, progress: number): void {
  const listTop = 380;
  const listHeight = 1230;
  const rows = Math.max(1, items.length);
  const gap = Math.min(18, (listHeight / rows) * 0.14);
  const maxRow = rows <= 4 ? 210 : rows <= 8 ? 152 : 136;
  const rowHeight = Math.max(80, Math.min(maxRow, (listHeight - gap * (rows - 1)) / rows));
  const cardX = 64;
  const cardWidth = 952;
  const maxPct = Math.max(1, ...items.map((item) => Math.abs(item.pct)));
  const revealStart = 0.1;
  const revealWindow = 0.74;

  items.forEach((item, index) => {
    const threshold = revealStart + (index / rows) * revealWindow;
    const raw = (progress - threshold) / 0.07;
    const appear = easeOut(raw);
    if (appear <= 0) return;

    const rowTop = listTop + index * (rowHeight + gap);
    const slide = (1 - appear) * 60;
    const isTop3 = index < 3;
    const accent = item.pct >= 0 ? C.up : C.down;

    ctx.save();
    ctx.globalAlpha = appear;
    ctx.translate(slide, 0);

    // 卡片
    ctx.fillStyle = C.card;
    roundRect(ctx, cardX, rowTop, cardWidth, rowHeight, 26);
    ctx.fill();
    ctx.strokeStyle = isTop3 ? `${MEDALS[index]}55` : C.cardEdge;
    ctx.lineWidth = isTop3 ? 2.5 : 1.6;
    ctx.stroke();

    // 左侧强调条
    ctx.fillStyle = isTop3 ? MEDALS[index] : accent;
    ctx.globalAlpha = appear * 0.9;
    roundRect(ctx, cardX + 2, rowTop + 14, 6, rowHeight - 28, 3);
    ctx.fill();
    ctx.globalAlpha = appear;

    // 名次
    const badgeX = cardX + 54;
    const centerY = rowTop + rowHeight / 2;
    ctx.fillStyle = isTop3 ? MEDALS[index] : "rgba(120, 150, 190, 0.35)";
    ctx.beginPath();
    ctx.arc(badgeX, centerY, 27, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = isTop3 ? "#101a29" : C.text;
    ctx.font = '800 30px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "center";
    ctx.fillText(String(index + 1), badgeX, centerY + 11);
    ctx.textAlign = "left";

    // 名称
    const nameX = cardX + 106;
    const nameSize = rowHeight > 120 ? 44 : rowHeight > 96 ? 38 : 32;
    ctx.fillStyle = C.text;
    ctx.font = `800 ${nameSize}px "Microsoft YaHei", Arial, sans-serif`;
    ctx.fillText(item.name, nameX, centerY + (rowHeight > 96 ? -8 : 2));

    // 代码 + 突破
    if (rowHeight > 96) {
      ctx.fillStyle = C.muted;
      ctx.font = '500 22px "Microsoft YaHei", Arial, sans-serif';
      const sub = item.breakPct != null ? `${item.symbol}  ·  突破 ${item.breakPct.toFixed(1)}%` : item.symbol;
      ctx.fillText(sub, nameX, centerY + 24);
    }

    // 涨幅
    ctx.fillStyle = accent;
    ctx.font = `800 ${rowHeight > 120 ? 54 : rowHeight > 96 ? 44 : 36}px "Microsoft YaHei", Arial, sans-serif`;
    ctx.textAlign = "right";
    ctx.fillText(
      `${item.pct >= 0 ? "+" : ""}${item.pct.toFixed(2)}%`,
      cardX + cardWidth - 40,
      centerY + (rowHeight > 96 ? -2 : 10),
    );
    ctx.textAlign = "left";

    // 进度条
    // 进度条放在涨幅下方，像一个小热度条，不压住副标题
    const barX = cardX + 600;
    const barWidth = cardWidth - 600 - 40;
    const barY = rowTop + rowHeight - 10;
    const barPct = Math.min(1, Math.abs(item.pct) / maxPct);
    ctx.fillStyle = "rgba(255,255,255,0.08)";
    roundRect(ctx, barX, barY, barWidth, 6, 3);
    ctx.fill();
    const filled = barWidth * barPct * appear;
    if (filled > 2) {
      const barGradient = ctx.createLinearGradient(barX, 0, barX + filled, 0);
      barGradient.addColorStop(0, `${accent}66`);
      barGradient.addColorStop(1, accent);
      ctx.fillStyle = barGradient;
      roundRect(ctx, barX, barY, filled, 6, 3);
      ctx.fill();
      ctx.fillStyle = accent;
      ctx.beginPath();
      ctx.arc(barX + filled, barY + 3, 4, 0, Math.PI * 2);
      ctx.fill();
    }

    ctx.restore();
  });
}

function drawOutro(ctx: CanvasRenderingContext2D, progress: number): void {
  if (progress < 0.88) return;
  const alpha = easeOut((progress - 0.88) / 0.08);
  ctx.globalAlpha = alpha;

  const best = items[0];
  const line = best ? `最强：${best.name} ${best.pct >= 0 ? "+" : ""}${best.pct.toFixed(2)}%` : "";
  if (line) {
    ctx.fillStyle = C.gold;
    ctx.font = '700 34px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "center";
    ctx.fillText(line, 540, 1720);
  }
  ctx.fillStyle = C.muted;
  ctx.font = '500 24px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("历史数据不构成投资建议", 540, 1786);
  ctx.textAlign = "left";
  ctx.globalAlpha = 1;
}

function drawFrame(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;
  ctx.clearRect(0, 0, 1080, 1920);
  drawBackground(ctx);
  drawHeader(ctx, progress);
  drawRows(ctx, progress);
  drawOutro(ctx, progress);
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
    message.value = "缺少榜单数据，请从「榜单视频」页生成。";
    return;
  }
  setupRenderer();
  if (renderMode.value) document.body.style.margin = "0";
  void seconds;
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
