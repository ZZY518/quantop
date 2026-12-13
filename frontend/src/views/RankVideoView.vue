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
let revealMode: "countdown" | "normal" = "countdown";
let styleMode: "classic" | "paper" = "classic";

const MEDALS = [C.gold, C.silver, C.bronze];

function parseQuery(): void {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  title = params.get("title") || "创月新高";
  asOf = params.get("as_of") || "";
  seconds = Math.max(5, Math.min(90, Number(params.get("video_seconds") || 20)));
  revealMode = params.get("reveal") === "normal" ? "normal" : "countdown";
  styleMode = params.get("style") === "paper" ? "paper" : "classic";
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

function drawBackground(ctx: CanvasRenderingContext2D, progress: number): void {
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

  // 缓慢漂移的色块，让静态画面有一点呼吸
  const drift = (progress: number) => progress * Math.PI * 2;
  const blobs = [
    { x: 260 + Math.sin(drift(progress)) * 90, y: 520 + Math.cos(drift(progress)) * 60, r: 420, color: "rgba(56, 122, 210, 0.10)" },
    { x: 860 + Math.cos(drift(progress) * 0.8) * 70, y: 1280 + Math.sin(drift(progress) * 0.8) * 80, r: 380, color: "rgba(247, 201, 72, 0.07)" },
  ];
  blobs.forEach((blob) => {
    const spot = ctx.createRadialGradient(blob.x, blob.y, 10, blob.x, blob.y, blob.r);
    spot.addColorStop(0, blob.color);
    spot.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = spot;
    ctx.fillRect(blob.x - blob.r, blob.y - blob.r, blob.r * 2, blob.r * 2);
  });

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

function drawRevealProgress(ctx: CanvasRenderingContext2D, progress: number): void {
  // 倒序揭晓时上半屏是空的，这里放一条进度提示，既补空又给观众预期
  const revealStart = 0.1;
  const revealWindow = 0.74;
  const ratio = Math.min(1, Math.max(0, (progress - revealStart) / revealWindow));
  const shown = revealCount(progress, items.length);
  if (progress < revealStart || progress > revealStart + revealWindow + 0.12) return;

  // 空白区域放一个巨大的半透明名次数字，揭晓到第几名就显示几
  if (revealMode === "countdown" && shown > 0) {
    const currentRank = items.length - shown + 1;
    ctx.save();
    ctx.globalAlpha = 0.08;
    ctx.fillStyle = C.gold;
    ctx.font = '800 460px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "center";
    ctx.fillText(String(currentRank), 540, 900);
    ctx.restore();
  }

  ctx.globalAlpha = Math.min(1, (progress - revealStart) / 0.05);
  ctx.fillStyle = C.muted;
  ctx.font = '600 26px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`揭晓中 ${shown} / ${items.length}`, 80, 352);

  const barX = 260;
  const barWidth = 740;
  ctx.fillStyle = "rgba(255,255,255,0.08)";
  roundRect(ctx, barX, 338, barWidth, 8, 4);
  ctx.fill();
  const filled = barWidth * ratio;
  if (filled > 2) {
    const grad = ctx.createLinearGradient(barX, 0, barX + filled, 0);
    grad.addColorStop(0, "rgba(247, 201, 72, 0.35)");
    grad.addColorStop(1, C.gold);
    ctx.fillStyle = grad;
    roundRect(ctx, barX, 338, filled, 8, 4);
    ctx.fill();
  }
  ctx.globalAlpha = 1;
}

function drawRows(ctx: CanvasRenderingContext2D, progress: number): void {
  const listTop = 400;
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
    // 倒序揭晓：第 10 名先出现，第 1 名压轴
    const order = revealMode === "countdown" ? rows - 1 - index : index;
    const threshold = revealStart + (order / rows) * revealWindow;
    const raw = (progress - threshold) / 0.07;
    const appear = easeOut(raw);
    if (appear <= 0) return;
    // 刚出现的那一下给个高亮闪光
    const age = Math.max(0, progress - threshold);
    const flash = Math.max(0, 1 - age / 0.05);

    const rowTop = listTop + index * (rowHeight + gap);
    const centerY = rowTop + rowHeight / 2;
    const slide = (1 - appear) * 60;
    const isTop3 = index < 3;
    const accent = item.pct >= 0 ? C.up : C.down;

    const isChampion = index === 0 && revealMode === "countdown";
    const championPop = isChampion ? 1 + 0.02 * Math.max(0, 1 - age / 0.08) : 1;

    ctx.save();
    ctx.globalAlpha = appear;
    ctx.translate(slide, centerY);
    ctx.scale(championPop, championPop);
    ctx.translate(0, -centerY);

    // 卡片
    ctx.fillStyle = C.card;
    roundRect(ctx, cardX, rowTop, cardWidth, rowHeight, 26);
    ctx.fill();
    const edgeColor = flash > 0 ? `rgba(255,255,255,${0.18 * flash})` : isTop3 ? `${MEDALS[index]}55` : C.cardEdge;
    ctx.strokeStyle = edgeColor;
    ctx.lineWidth = isTop3 ? 2.5 : 1.6;
    ctx.stroke();
    if (flash > 0) {
      ctx.save();
      ctx.globalAlpha = flash * 0.5;
      ctx.strokeStyle = isTop3 ? MEDALS[index] : "#7fb3ff";
      ctx.lineWidth = 2.5;
      roundRect(ctx, cardX - 3, rowTop - 3, cardWidth + 6, rowHeight + 6, 28);
      ctx.stroke();
      ctx.restore();
      ctx.globalAlpha = appear;
    }

    // 左侧强调条
    ctx.fillStyle = isTop3 ? MEDALS[index] : accent;
    ctx.globalAlpha = appear * 0.9;
    roundRect(ctx, cardX + 2, rowTop + 14, 6, rowHeight - 28, 3);
    ctx.fill();
    ctx.globalAlpha = appear;

    // 名次
    const badgeX = cardX + 54;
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

const PAPER = {
  bg: "#fbf9f4",
  ink: "#1c1a17",
  sub: "#6b6459",
  line: "#ddd5c7",
  up: "#c8352b",
  down: "#1c7a56",
  gold: "#b8860b",
};

function drawPaperFrame(ctx: CanvasRenderingContext2D, progress: number): void {
  // 背景 + 纸纹
  ctx.fillStyle = PAPER.bg;
  ctx.fillRect(0, 0, 1080, 1920);
  ctx.globalAlpha = 0.05;
  ctx.fillStyle = PAPER.ink;
  for (let i = 0; i < 320; i += 1) {
    ctx.fillRect((i * 197.3) % 1080, (i * 421.7) % 1920, 2, 2);
  }
  ctx.globalAlpha = 1;

  const headAlpha = easeOut(progress / 0.08);
  ctx.globalAlpha = headAlpha;

  // 刊头
  ctx.fillStyle = PAPER.sub;
  ctx.font = '700 24px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("Q U A N T O P   新 高 榜", 80, 120);
  ctx.textAlign = "right";
  ctx.fillText(asOf, 1000, 120);
  ctx.textAlign = "left";

  // 标题
  ctx.fillStyle = PAPER.ink;
  ctx.font = '800 88px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText(`今日${title}`, 78, 250);

  // 标题下的粗线 + 细线
  ctx.fillStyle = PAPER.ink;
  ctx.fillRect(80, 282, 920, 5);
  ctx.fillStyle = PAPER.line;
  ctx.fillRect(80, 292, 920, 2);

  ctx.globalAlpha = 1;

  // 倒序揭晓时中间会空着，用超大浅色名次 + 进度行补上
  if (revealMode === "countdown") {
    const restCount = Math.max(1, items.length - 1);
    const shown = revealCount(progress, restCount);
    const ratio = Math.min(1, Math.max(0, (progress - 0.1) / revealWindowConst));
    if (shown > 0 && progress < 0.95) {
      const currentRank = Math.max(2, items.length - shown + 1);
      ctx.save();
      ctx.globalAlpha = 0.35;
      ctx.fillStyle = "#e2d9c8";
      ctx.font = '800 420px "Microsoft YaHei", Arial, sans-serif';
      ctx.textAlign = "center";
      ctx.fillText(String(currentRank), 540, 900);
      ctx.restore();

      ctx.fillStyle = PAPER.sub;
      ctx.font = '600 26px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(`揭晓中 ${shown} / ${items.length}`, 80, 350);
      ctx.fillStyle = PAPER.line;
      ctx.fillRect(300, 340, 700, 4);
      ctx.fillStyle = PAPER.ink;
      ctx.fillRect(300, 340, 700 * ratio, 4);
    }
  }

  const champion = items[0];
  const rest = items.slice(1);
  const rows = Math.max(1, rest.length);

  // 冠军区
  const champTop = 330;
  const champHeight = rest.length > 0 ? 300 : 460;
  const champThreshold = revealMode === "countdown" ? 0.1 + (revealWindowConst * (items.length - 1)) / Math.max(1, items.length) : 0.1;
  const champAppear = easeOut((progress - champThreshold) / 0.09);

  if (champion && champAppear > 0) {
    ctx.globalAlpha = champAppear;
    const accent = champion.pct >= 0 ? PAPER.up : PAPER.down;

    ctx.fillStyle = PAPER.sub;
    ctx.font = '700 26px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText("N O . 1", 80, champTop + 30);

    ctx.fillStyle = PAPER.ink;
    ctx.font = '800 74px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(champion.name, 80, champTop + 118);

    ctx.fillStyle = accent;
    ctx.font = '800 108px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(`${champion.pct >= 0 ? "+" : ""}${champion.pct.toFixed(2)}%`, 80, champTop + 232);

    ctx.fillStyle = PAPER.sub;
    ctx.font = '500 26px "Microsoft YaHei", Arial, sans-serif';
    const sub = champion.breakPct != null
      ? `${champion.symbol} · 突破 ${champion.breakPct.toFixed(1)}%`
      : champion.symbol;
    ctx.fillText(sub, 80, champTop + 282);

    // 印章
    ctx.strokeStyle = PAPER.up;
    ctx.lineWidth = 4;
    ctx.strokeRect(860, champTop + 150, 124, 124);
    ctx.fillStyle = PAPER.up;
    ctx.font = '800 52px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "center";
    ctx.fillText("新", 922, champTop + 214);
    ctx.fillText("高", 922, champTop + 266);
    ctx.textAlign = "left";
    ctx.globalAlpha = 1;
  }

  // 2 名以后：简洁列表
  const listTop = champTop + champHeight + 30;
  const listHeight = 1660 - listTop;
  const rowHeight = Math.min(112, listHeight / Math.max(1, rows));
  const maxPct = Math.max(1, ...items.map((item) => Math.abs(item.pct)));

  rest.forEach((item, index) => {
    const order = revealMode === "countdown" ? rows - 1 - index : index;
    const threshold = 0.1 + (order / Math.max(1, rest.length)) * revealWindowConst;
    const appear = easeOut((progress - threshold) / 0.07);
    if (appear <= 0) return;

    const rowTop = listTop + index * rowHeight;
    ctx.globalAlpha = appear;
    ctx.fillStyle = PAPER.line;
    ctx.fillRect(80, rowTop, 920, 1.5);

    ctx.fillStyle = PAPER.sub;
    ctx.font = '700 32px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(String(index + 2).padStart(2, "0"), 80, rowTop + rowHeight * 0.62);

    ctx.fillStyle = PAPER.ink;
    ctx.font = '700 42px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(item.name, 160, rowTop + rowHeight * 0.6);

    ctx.fillStyle = PAPER.sub;
    ctx.font = '500 22px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(item.breakPct != null ? `突破 ${item.breakPct.toFixed(1)}%` : item.symbol, 160, rowTop + rowHeight * 0.85);

    // 迷你条形
    const barX = 560;
    const barW = 180;
    const barPct = Math.min(1, Math.abs(item.pct) / maxPct);
    ctx.fillStyle = "rgba(28,26,23,0.08)";
    ctx.fillRect(barX, rowTop + rowHeight * 0.55, barW, 8);
    ctx.fillStyle = item.pct >= 0 ? PAPER.up : PAPER.down;
    ctx.fillRect(barX, rowTop + rowHeight * 0.55, barW * barPct, 8);

    ctx.fillStyle = item.pct >= 0 ? PAPER.up : PAPER.down;
    ctx.font = '800 44px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "right";
    ctx.fillText(`${item.pct >= 0 ? "+" : ""}${item.pct.toFixed(2)}%`, 1000, rowTop + rowHeight * 0.62);
    ctx.textAlign = "left";
    ctx.globalAlpha = 1;
  });

  // 页脚
  ctx.fillStyle = PAPER.line;
  ctx.fillRect(80, 1742, 920, 1.5);
  ctx.fillStyle = PAPER.sub;
  ctx.font = '500 24px "Microsoft YaHei", Arial, sans-serif';
  ctx.fillText("历史数据不构成投资建议", 80, 1790);
  ctx.textAlign = "right";
  ctx.fillText(`共 ${items.length} 只`, 1000, 1790);
  ctx.textAlign = "left";
}

const revealWindowConst = 0.74;

function revealCount(progress: number, count: number): number {
  const ratio = (progress - 0.1) / revealWindowConst;
  if (ratio <= 0) return 0;
  return Math.min(count, Math.floor(ratio * count) + 1);
}

function drawFrame(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;
  ctx.clearRect(0, 0, 1080, 1920);
  if (styleMode === "paper") {
    drawPaperFrame(ctx, progress);
    return;
  }
  drawBackground(ctx, progress);
  drawHeader(ctx, progress);
  drawRevealProgress(ctx, progress);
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
