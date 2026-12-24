<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>资金成品</h1>
          <p class="muted">
            每天午盘 / 收盘各一套：成片、封面、文案。推送照旧自动发到微信，这里随时可以手动下载。
          </p>
        </div>
        <div class="actions">
          <select v-model="selectedDate" @change="load">
            <option v-for="item in dates" :key="item.trade_date" :value="item.trade_date">
              {{ item.trade_date }}
            </option>
          </select>
          <button class="secondary" :disabled="loading" @click="load">
            {{ loading ? "加载中" : "刷新" }}
          </button>
        </div>
      </div>
      <p class="error" v-if="error">{{ error }}</p>
      <p class="muted" v-if="!dates.length && !loading">还没有任何成品。</p>
    </section>

    <section class="section" v-for="panel in panels" :key="panel.session">
      <div class="section-head">
        <div>
          <h2>
            {{ panel.label }}
            <span class="muted">· {{ panel.minute }} 快照</span>
          </h2>
        </div>
        <div class="actions">
          <a v-if="panel.video" class="dl-btn" :href="panel.video.url">下载视频</a>
          <a v-if="panel.cover" class="dl-btn secondary" :href="panel.cover.url">下载封面</a>
          <a v-if="panel.txt" class="dl-btn secondary" :href="panel.txt.url">下载文案</a>
          <button class="secondary" :disabled="!panel.caption" @click="copy(panel)">
            {{ panel.copied ? "已复制" : "复制文案" }}
          </button>
        </div>
      </div>

      <div class="deliverable">
        <div class="player">
          <video v-if="panel.video" :src="panel.video.url" controls playsinline preload="metadata"></video>
          <p v-else class="muted">这一场还没有成片</p>
          <p class="muted meta" v-if="panel.video">
            job-{{ panel.video.job_id }} · {{ panel.video.duration || "-" }}s ·
            {{ formatSize(panel.video.size) }} · 生成于 {{ formatTime(panel.video.created_at) }}
          </p>
        </div>
        <div class="caption">
          <div class="caption-head muted">
            文案{{ panel.captionSource === "file" ? "（与推送一致）" : "（按当前数据实时生成）" }}
          </div>
          <pre>{{ panel.caption || "暂无文案" }}</pre>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { API_BASE, apiGet } from "@/lib/api";

type Asset = { filename: string; size: number; modified_at: string; url: string };

type VideoAsset = {
  job_id: number;
  filename: string;
  size: number;
  duration: number;
  created_at: string | null;
  url: string;
};

type Deliverable = {
  trade_date: string;
  session: "am" | "pm";
  label: string;
  minute: string;
  caption: string;
  caption_source: string;
  video: VideoAsset | null;
  cover: Asset | null;
  card: Asset | null;
  txt: Asset | null;
};

type Panel = Deliverable & { captionSource: string; copied: boolean };

type DateItem = { trade_date: string; sessions: string[] };

const dates = ref<DateItem[]>([]);
const selectedDate = ref("");
const panels = ref<Panel[]>([]);
const loading = ref(false);
const error = ref("");

function withBase(url: string) {
  return url.startsWith("/api") ? `${API_BASE}${url.slice(4)}` : url;
}

function shape(data: Deliverable): Panel {
  return {
    ...data,
    captionSource: data.caption_source,
    copied: false,
    video: data.video ? { ...data.video, url: withBase(data.video.url) } : null,
    cover: data.cover ? { ...data.cover, url: withBase(data.cover.url) } : null,
    card: data.card ? { ...data.card, url: withBase(data.card.url) } : null,
    txt: data.txt ? { ...data.txt, url: withBase(data.txt.url) } : null,
  };
}

async function loadDates() {
  const result = await apiGet<{ dates: DateItem[] }>("/market/sector-funds/deliverable-dates");
  dates.value = result.dates ?? [];
  if (!selectedDate.value || !dates.value.some((d) => d.trade_date === selectedDate.value)) {
    const today = new Date().toISOString().slice(0, 10);
    const match = dates.value.find((d) => d.trade_date === today);
    selectedDate.value = match ? match.trade_date : (dates.value[0]?.trade_date ?? "");
  }
}

async function load() {
  if (!selectedDate.value) {
    panels.value = [];
    return;
  }
  loading.value = true;
  error.value = "";
  try {
    const query = `trade_date=${selectedDate.value}`;
    const [am, pm] = await Promise.all([
      apiGet<Deliverable>(`/market/sector-funds/deliverables?${query}&session=am`),
      apiGet<Deliverable>(`/market/sector-funds/deliverables?${query}&session=pm`),
    ]);
    panels.value = [shape(am), shape(pm)];
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : "加载失败";
    panels.value = [];
  } finally {
    loading.value = false;
  }
}

async function copy(panel: Panel) {
  try {
    await navigator.clipboard.writeText(panel.caption);
  } catch {
    const area = document.createElement("textarea");
    area.value = panel.caption;
    document.body.appendChild(area);
    area.select();
    document.execCommand("copy");
    document.body.removeChild(area);
  }
  panel.copied = true;
  window.setTimeout(() => {
    panel.copied = false;
  }, 1600);
}

function formatSize(bytes: number) {
  if (!bytes) return "-";
  if (bytes > 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  if (bytes > 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${bytes} B`;
}

function formatTime(value: string | null) {
  if (!value) return "-";
  return value.replace("T", " ").slice(5, 16);
}

onMounted(async () => {
  loading.value = true;
  try {
    await loadDates();
    await load();
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : "加载失败";
    loading.value = false;
  }
});
</script>

<style scoped>
select {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 6px;
  color: var(--text);
  font-size: 14px;
  height: 36px;
  padding: 0 10px;
}

.deliverable {
  display: grid;
  gap: 16px;
  grid-template-columns: minmax(260px, 340px) 1fr;
}

.player video {
  background: #000;
  border: 1px solid var(--line);
  border-radius: 8px;
  max-height: 520px;
  width: 100%;
}

.player .meta {
  font-size: 12px;
  margin-top: 6px;
}

.caption pre {
  background: #f9fafb;
  border: 1px solid var(--line);
  border-radius: 8px;
  font-family: inherit;
  font-size: 14px;
  line-height: 1.7;
  margin: 6px 0 0;
  padding: 12px 14px;
  white-space: pre-wrap;
  word-break: break-word;
}

.caption-head {
  font-size: 12px;
}

.dl-btn {
  background: var(--accent);
  border-radius: 6px;
  color: #fff;
  display: inline-flex;
  font-size: 14px;
  height: 36px;
  align-items: center;
  padding: 0 14px;
  text-decoration: none;
}

.dl-btn.secondary {
  background: #475467;
}

@media (max-width: 760px) {
  .deliverable {
    grid-template-columns: 1fr;
  }

  .player video {
    max-height: 420px;
  }
}
</style>
