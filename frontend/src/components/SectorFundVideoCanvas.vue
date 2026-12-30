<template>
  <div class="sf-video-canvas">
    <canvas ref="canvasEl" width="1080" height="1920"></canvas>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import {
  configureSectorFund,
  drawVideoFrame,
  lastValidPointIndex,
  progressForVisibleIndex,
  type RawVideoData,
} from "@/lib/sectorFundVideo";

const props = defineProps<{
  data: RawVideoData | null;
  /** 已显示的分钟点数（1..slots.length），由回放滑块控制 */
  visible: number;
  top?: number;
  theme?: "light" | "dark";
  seconds?: number;
}>();

const canvasEl = ref<HTMLCanvasElement | null>(null);

function render(): void {
  const ctx = canvasEl.value?.getContext("2d");
  if (!ctx) return;
  const data = props.data;
  const session = data?.session === "am" ? "am" : "pm";
  configureSectorFund({
    themeKey: props.theme ?? "light",
    seconds: props.seconds ?? (session === "am" ? 10 : 20),
    top: props.top ?? 10,
    session,
    tradeDate: data?.trade_date ?? "",
    boardType: data?.board_type ?? "",
    slots: data?.slots ?? [],
    animateFrom: data?.animate_from || (session === "am" ? "09:30" : "11:30"),
    inflow: data?.inflow ?? [],
    outflow: data?.outflow ?? [],
    ready: Boolean(data && (data.slots?.length ?? 0) > 0),
  });
  const total = data?.slots?.length ?? 0;
  const visibleIndex = Math.max(0, Math.min(total - 1, (props.visible ?? total) - 1));
  drawVideoFrame(ctx, progressForVisibleIndex(visibleIndex, lastValidPointIndex(data)));
}

onMounted(render);
watch(() => [props.data, props.visible, props.top, props.theme, props.seconds], render, { deep: true });
</script>

<style scoped>
.sf-video-canvas {
  display: flex;
  justify-content: center;
}

.sf-video-canvas canvas {
  width: 100%;
  max-width: 430px;
  height: auto;
  border-radius: 14px;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.18);
}
</style>
