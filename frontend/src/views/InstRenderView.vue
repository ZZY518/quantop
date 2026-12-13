<template>
  <div class="inst-page">
    <canvas ref="canvasEl" width="1080" height="1920"></canvas>
    <p class="hint" v-if="!renderMode">机构动向视频（1080×1920），净买入 / 净卖出各 5 只。</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";

type Item = { symbol: string; name: string; net: number; pct: number };

const canvasEl = ref<HTMLCanvasElement | null>(null);
const renderMode = ref(false);

const C = {
  bgTop: "#f6f8fb",
  bgBottom: "#e9eef6",
  ink: "#101828",
  sub: "#667085",
  line: "#d5dce6",
  up: "#d92d20",
  down: "#067647",
  buy: "#b42318",
  sell: "#027a48",
};

let buyItems: Item[] = [];
let sellItems: Item[] = [];
let asOf = "";
let seconds = 20;

function parseQuery(): void {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  asOf = params.get("as_of") || "";
  seconds = Math.max(6, Math.min(90, Number(params.get("video_seconds") || 20)));

  const parse = (raw: string): Item[] =>
    raw
      .split(";")
      .map((chunk) => chunk.split("|"))
      .filter((parts) => parts.length >= 3)
      .map((parts) => ({
        symbol: parts[0],
        name: decodeURIComponent(parts[1]),
        net: Number(parts[2]) || 0,
        pct: Number(parts[3] ?? 0) || 0,
      }));

  buyItems = parse(params.get("buy") || "");
  sellItems = parse(params.get("sell") || "");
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

function draw() {
  return (progress: number): void => {
    const canvas = canvasEl.value;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    // 背景
    const bg = ctx.createLinearGradient(0, 0, 0, 1920);
    bg.addColorStop(0, C.bgTop);
    bg.addColorStop(1, C.bgBottom);
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, 1080, 1920);

    // 顶部色带
    const top = ctx.createLinearGradient(0, 0, 1080, 0);
    top.addColorStop(0, "rgba(180, 35, 24, 0.10)");
    top.addColorStop(1, "rgba(2, 122, 72, 0.10)");
    ctx.fillStyle = top;
    ctx.fillRect(0, 0, 1080, 320);

    // 标题区
    const headAlpha = easeOut(progress / 0.08);
    ctx.globalAlpha = headAlpha;
    ctx.fillStyle = C.ink;
    ctx.font = '800 84px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText("机构动向", 76, 200);
    ctx.fillStyle = C.sub;
    ctx.font = '500 32px "Microsoft YaHei", Arial, sans-serif';
    ctx.fillText(`龙虎榜机构专用席位${asOf ? ` · ${asOf}` : ""}`, 80, 258);
    ctx.globalAlpha = 1;

    const columnTop = 340;
    const colWidth = 460;
    const leftX = 60;
    const rightX = 560;
    const listTop = columnTop + 46;
    const listBottom = 1700;
    const available = listBottom - listTop;
    const maxRows = Math.max(1, Math.max(buyItems.length, sellItems.length));
    const rowHeight = Math.min(190, available / maxRows);

    const drawColumn = (items: Item[], x: number, title: string, accent: string, startAt: number) => {
      ctx.fillStyle = accent;
      ctx.font = '800 40px "Microsoft YaHei", Arial, sans-serif';
      ctx.fillText(`${title} TOP${items.length}`, x + 4, columnTop);

      ctx.fillStyle = C.line;
      ctx.fillRect(x + 4, columnTop + 18, colWidth - 8, 2);

      items.forEach((item, index) => {
        const threshold = startAt + index * 0.09;
        const appear = easeOut((progress - threshold) / 0.07);
        if (appear <= 0) return;

        const offset = Math.max(0, (available - items.length * rowHeight) / 2);
        const rowTop = listTop + offset + index * rowHeight;
        ctx.save();
        ctx.globalAlpha = appear;
        ctx.translate((1 - appear) * 40, 0);

        // 卡片
        ctx.fillStyle = "#ffffff";
        roundRect(ctx, x, rowTop, colWidth - 8, rowHeight - 16, 20);
        ctx.fill();
        ctx.strokeStyle = C.line;
        ctx.lineWidth = 1.5;
        ctx.stroke();

        // 左侧色条
        ctx.fillStyle = accent;
        roundRect(ctx, x, rowTop, 8, rowHeight - 16, 4);
        ctx.fill();

        // 序号
        ctx.fillStyle = accent;
        ctx.font = '800 34px "Microsoft YaHei", Arial, sans-serif';
        ctx.fillText(String(index + 1), x + 26, rowTop + 56);

        // 名称
        ctx.fillStyle = C.ink;
        ctx.font = '700 40px "Microsoft YaHei", Arial, sans-serif';
        ctx.fillText(item.name, x + 62, rowTop + 56);

        // 代码
        ctx.fillStyle = C.sub;
        ctx.font = '500 22px "Microsoft YaHei", Arial, sans-serif';
        ctx.fillText(item.symbol, x + 62, rowTop + 88);

        // 净额
        ctx.fillStyle = accent;
        ctx.font = '800 40px "Microsoft YaHei", Arial, sans-serif';
        ctx.textAlign = "right";
        const netText = `${item.net > 0 ? "+" : ""}${item.net.toFixed(2)}亿`;
        ctx.fillText(netText, x + colWidth - 34, rowTop + 56);

        // 涨幅
        ctx.fillStyle = item.pct >= 0 ? C.up : C.down;
        ctx.font = '700 26px "Microsoft YaHei", Arial, sans-serif';
        ctx.fillText(`${item.pct >= 0 ? "+" : ""}${item.pct.toFixed(2)}%`, x + colWidth - 34, rowTop + 90);

        ctx.textAlign = "left";
        ctx.restore();
      });
    };

    drawColumn(buyItems, leftX, "净买入", C.buy, 0.12);
    drawColumn(sellItems, rightX, "净卖出", C.sell, 0.12);

    // 页脚
    if (progress > 0.88) {
      ctx.globalAlpha = easeOut((progress - 0.88) / 0.08);
      ctx.fillStyle = C.sub;
      ctx.font = '500 26px "Microsoft YaHei", Arial, sans-serif';
      ctx.textAlign = "center";
      ctx.fillText("机构席位来自龙虎榜公开披露 · 历史数据不构成投资建议", 540, 1800);
      ctx.textAlign = "left";
      ctx.globalAlpha = 1;
    }
  };
}

function setupRenderer(): void {
  const canvas = canvasEl.value;
  if (!canvas) return;
  const paint = draw();
  paint(0);
  window.__renderVideoFrame = (frameIndex: number, totalFrames: number) => {
    const total = Math.max(1, totalFrames);
    paint(Math.min(1, Math.max(0, frameIndex / (total - 1))));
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
  setupRenderer();
  if (renderMode.value) document.body.style.margin = "0";
  void seconds;
});
</script>

<style scoped>
.inst-page {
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
