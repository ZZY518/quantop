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
import {
  clampNumber,
  configureSectorFund,
  drawVideoFrame,
  type RawVideoData,
} from "@/lib/sectorFundVideo";

const canvasEl = ref<HTMLCanvasElement | null>(null);
const renderMode = ref(false);
const hint = ref("板块资金流视频渲染页（1080×1920）。");

let config = { themeKey: "light" as "dark" | "light", seconds: 30, top: 10, session: "pm", tradeDate: "", boardType: "" };
let ready = false;

function parseQuery(): void {
  const params = new URLSearchParams(window.location.search);
  renderMode.value = params.get("render") === "1";
  config.themeKey = params.get("theme") === "dark" ? "dark" : "light";
  config.session = params.get("session") === "am" ? "am" : "pm";
  config.seconds = clampNumber(Number(params.get("video_seconds") || (config.session === "am" ? 10 : 20)), 8, 120);
  config.top = clampNumber(Number(params.get("top") || 10), 1, 15);
  config.tradeDate = params.get("trade_date") || "";
  const boardType = params.get("board_type") || "";
  config.boardType = ["industry", "concept", "area"].includes(boardType) ? boardType : "";
}

async function loadData(): Promise<void> {
  const query = new URLSearchParams({ session: config.session, top: String(config.top) });
  if (config.tradeDate) query.set("trade_date", config.tradeDate);
  if (config.boardType) query.set("board_type", config.boardType);
  const data = await apiGet<RawVideoData>(`/market/sector-funds/video-data?${query.toString()}`);
  const session = data.session === "am" ? "am" : "pm";
  configureSectorFund({
    themeKey: config.themeKey,
    seconds: config.seconds,
    top: config.top,
    session,
    tradeDate: data.trade_date || config.tradeDate,
    boardType: data.board_type ?? config.boardType,
    slots: data.slots || [],
    animateFrom: data.animate_from || (session === "am" ? "09:30" : "11:30"),
    inflow: data.inflow || [],
    outflow: data.outflow || [],
    ready: (data.slots || []).length > 0,
  });
  ready = (data.slots || []).length > 0;
}

function drawFrame(progress: number): void {
  const ctx = canvasEl.value?.getContext("2d");
  if (!ctx) return;
  drawVideoFrame(ctx, progress);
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
  if (!ready) {
    // The worker waits for __videoRendererReady; never expose a render callback
    // for an error placeholder, otherwise it becomes a "successful" broken video.
    window.__videoRendererReady = false;
    return;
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
