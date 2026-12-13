<template>
  <div class="text-video-page">
    <div class="canvas-wrap">
      <canvas ref="canvasEl" width="1080" height="1920"></canvas>
    </div>
    <p class="hint" v-if="!renderMode">
      手抄报风格的心法视频（1080×1920）。左边写内容，画面会逐字浮现，最后盖一枚印章。
    </p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";

type Page = { lines: string[]; chars: number; startChar: number };

const canvasEl = ref<HTMLCanvasElement | null>(null);
const renderMode = ref(false);

const THEMES: Record<string, { paper: string; ink: string; accent: string; border: string; seal: string }> = {
  paper: { paper: "#f7f0e1", ink: "#3b2f24", accent: "#8b5e3c", border: "#c9b79a", seal: "#b4463c" },
  ink: { paper: "#1b1b1f", ink: "#f2efe6", accent: "#c9a86a", border: "#3a3a42", seal: "#c05046" },
  mint: { paper: "#eef5f0", ink: "#24382f", accent: "#3f7d63", border: "#b7cfc2", seal: "#b4463c" },
};

let title = "";
let signature = "";
let body = "";
let seconds = 20;
let themeKey = "paper";
let pages: Page[] = [];
let totalChars = 0;

function parseQuery(): void {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  title = params.get("title") || "";
  body = params.get("text") || "";
  signature = params.get("signature") || "";
  themeKey = params.get("theme") || "paper";
  seconds = Math.max(6, Math.min(90, Number(params.get("video_seconds") || 20)));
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

/** 按可用宽度折行，返回每行文字（保留原有换行） */
function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const lines: string[] = [];
  text.split(/\r?\n/).forEach((paragraph) => {
    const chunk = paragraph.trim();
    if (!chunk) {
      lines.push("");
      return;
    }
    let current = "";
    for (const char of chunk) {
      const next = current + char;
      if (ctx.measureText(next).width > maxWidth && current) {
        lines.push(current);
        current = char;
      } else {
        current = next;
      }
    }
    if (current) lines.push(current);
  });
  return lines;
}

/** 排一次版：字号自适应，超出可用高度时分页 */
function layout(ctx: CanvasRenderingContext2D): void {
  const maxWidth = 760;
  const availableHeight = 1180;
  let fontSize = 46;
  let lineHeight = 74;
  let lines: string[] = [];

  for (let attempt = 0; attempt < 8; attempt += 1) {
    ctx.font = `500 ${fontSize}px KaiTi, "STKaiti", "Microsoft YaHei", serif`;
    lines = wrapText(ctx, body, maxWidth);
    lineHeight = Math.round(fontSize * 1.62);
    if (lines.length * lineHeight <= availableHeight) break;
    fontSize -= 3;
    if (fontSize <= 24) {
      fontSize = 24;
      lineHeight = Math.round(fontSize * 1.62);
      break;
    }
  }

  const maxLines = Math.max(1, Math.floor(availableHeight / lineHeight));
  pages = [];
  let startChar = 0;
  for (let index = 0; index < lines.length; index += maxLines) {
    const slice = lines.slice(index, index + maxLines);
    const chars = slice.reduce((sum, line) => sum + line.length, 0);
    pages.push({ lines: slice, chars, startChar });
    startChar += chars;
  }
  if (pages.length === 0) pages = [{ lines: [""], chars: 0, startChar: 0 }];
  totalChars = Math.max(1, pages.reduce((sum, page) => sum + page.chars, 0));
}

function drawFrame(progress: number): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;
  const theme = THEMES[themeKey] ?? THEMES.paper;

  // 纸张底色 + 轻微纹理
  ctx.fillStyle = theme.paper;
  ctx.fillRect(0, 0, 1080, 1920);
  ctx.globalAlpha = 0.05;
  ctx.fillStyle = theme.ink;
  for (let i = 0; i < 260; i += 1) {
    const x = (i * 137.5) % 1080;
    const y = (i * 313.7) % 1920;
    ctx.fillRect(x, y, 2, 2);
  }
  ctx.globalAlpha = 1;

  // 外框 + 内框
  ctx.strokeStyle = theme.border;
  ctx.lineWidth = 3;
  roundRect(ctx, 46, 46, 988, 1828, 26);
  ctx.stroke();
  ctx.lineWidth = 1.2;
  roundRect(ctx, 62, 62, 956, 1796, 20);
  ctx.stroke();

  // 角饰
  ctx.fillStyle = theme.accent;
  const corners = [
    [74, 74],
    [1006, 74],
    [74, 1846],
    [1006, 1846],
  ];
  corners.forEach(([x, y]) => {
    ctx.beginPath();
    ctx.arc(x, y, 5, 0, Math.PI * 2);
    ctx.fill();
  });

  // 标题
  let cursorY = 190;
  if (title) {
    ctx.fillStyle = theme.ink;
    ctx.font = '800 60px KaiTi, "STKaiti", "Microsoft YaHei", serif';
    ctx.textAlign = "center";
    ctx.fillText(title, 540, cursorY);
    ctx.textAlign = "left";

    ctx.strokeStyle = theme.accent;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(380, cursorY + 26);
    ctx.lineTo(700, cursorY + 26);
    ctx.stroke();
    cursorY += 100;
  }

  // 正文：逐字浮现
  const reveal = Math.min(1, Math.max(0, progress / 0.78));
  const revealedChars = Math.floor(reveal * totalChars);
  let remaining = revealedChars;
  let currentPageIndex = 0;
  for (let index = 0; index < pages.length; index += 1) {
    if (remaining > pages[index].chars) {
      remaining -= pages[index].chars;
      currentPageIndex = index + 1;
    } else {
      currentPageIndex = index;
      break;
    }
  }
  currentPageIndex = Math.min(currentPageIndex, pages.length - 1);
  const page = pages[currentPageIndex];
  let budget = remaining;

  ctx.font = `500 ${Math.max(24, Math.min(46, Math.round(1180 / Math.max(1, page.lines.length) / 1.62)))}px KaiTi, "STKaiti", "Microsoft YaHei", serif`;
  const bodySize = Math.max(24, Math.min(46, Math.round(1180 / Math.max(1, page.lines.length) / 1.62)));
  const lineHeight = Math.round(bodySize * 1.62);
  const blockHeight = page.lines.length * lineHeight;
  // 文字少的时候竖直居中，别都堆在顶部
  const centeredTop = cursorY + 60 + Math.max(0, (1180 - blockHeight) / 2);
  const textTop = Math.min(centeredTop, cursorY + 60 + 1180 - blockHeight);

  page.lines.forEach((line, lineIndex) => {
    if (budget <= 0) return;
    const shown = line.slice(0, Math.max(0, budget));
    budget -= line.length;
    ctx.fillStyle = theme.ink;
    ctx.font = `500 ${bodySize}px KaiTi, "STKaiti", "Microsoft YaHei", serif`;
    ctx.fillText(shown, 160, textTop + lineIndex * lineHeight);
  });

  // 页码
  if (pages.length > 1) {
    ctx.fillStyle = theme.accent;
    ctx.font = '500 26px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "center";
    ctx.fillText(`${currentPageIndex + 1} / ${pages.length}`, 540, 1720);
    ctx.textAlign = "left";
  }

  // 落款 + 印章
  if (progress > 0.8) {
    const alpha = Math.min(1, (progress - 0.8) / 0.06);
    ctx.globalAlpha = alpha;
    if (signature) {
      ctx.fillStyle = theme.ink;
      ctx.font = '500 34px KaiTi, "STKaiti", "Microsoft YaHei", serif';
      ctx.textAlign = "right";
      ctx.fillText(`—— ${signature}`, 900, 1700);
      ctx.textAlign = "left";
    }
    // 印章
    const sealScale = Math.min(1, (progress - 0.86) / 0.05);
    if (sealScale > 0) {
      ctx.save();
      ctx.translate(880, 1750);
      ctx.scale(sealScale, sealScale);
      ctx.rotate(-0.06);
      ctx.fillStyle = theme.seal;
      ctx.globalAlpha = alpha * 0.92;
      roundRect(ctx, -46, -46, 92, 92, 10);
      ctx.fill();
      ctx.globalAlpha = alpha;
      ctx.fillStyle = "#fff7f2";
      ctx.font = '800 30px KaiTi, "STKaiti", "Microsoft YaHei", serif';
      ctx.textAlign = "center";
      ctx.fillText("悟", 0, -6);
      ctx.fillText("道", 0, 30);
      ctx.textAlign = "left";
      ctx.restore();
    }
    ctx.globalAlpha = alpha;
    ctx.fillStyle = theme.accent;
    ctx.font = '500 24px "Microsoft YaHei", Arial, sans-serif';
    ctx.textAlign = "center";
    ctx.fillText("历史数据不构成投资建议", 540, 1800);
    ctx.textAlign = "left";
    ctx.globalAlpha = 1;
  }
}

function setupRenderer(): void {
  const canvas = canvasEl.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx) return;
  layout(ctx);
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

onMounted(() => {
  parseQuery();
  if (!body) {
    body = "买入靠耐心，持有靠信心，卖出靠决心。";
    title = title || "炒股心法";
  }
  setupRenderer();
  if (renderMode.value) document.body.style.margin = "0";
  void seconds;
});
</script>

<style scoped>
.text-video-page {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 16px;
}

.canvas-wrap {
  width: min(340px, 88vw);
}

canvas {
  width: 100%;
  height: auto;
  border-radius: 14px;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.22);
}

.hint {
  color: #64748b;
  font-size: 13px;
  text-align: center;
  max-width: 420px;
}
</style>
