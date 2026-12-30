<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>已生成视频</h1>
          <p class="muted">
            按「标签 + 日期」命名，可单条下载、批量打包、批量删除。共 {{ items.length }} 条。
          </p>
        </div>
        <button class="secondary" @click="load" :disabled="loading">{{ loading ? "刷新中" : "刷新" }}</button>
      </div>

      <div class="toolbar">
        <div class="segmented">
          <button
            v-for="tab in tabs"
            :key="tab.value"
            :class="{ secondary: kind !== tab.value }"
            @click="kind = tab.value; load()"
          >
            {{ tab.label }}
          </button>
        </div>
        <div class="bulk">
          <label class="check-all">
            <input type="checkbox" :checked="allSelected" @change="toggleAll" />
            <span>全选</span>
          </label>
          <button class="secondary" :disabled="selected.length === 0" @click="downloadZip">打包下载（{{ selected.length }}）</button>
          <button class="danger" :disabled="selected.length === 0" @click="removeSelected">删除（{{ selected.length }}）</button>
        </div>
      </div>

      <p class="error" v-if="error">{{ error }}</p>
      <p class="muted" v-if="message">{{ message }}</p>

      <div class="table-wrap">
        <table class="quote-table">
          <thead>
            <tr>
              <th class="pick-col"></th>
              <th>文件名</th>
              <th>类型</th>
              <th>日期</th>
              <th>时长</th>
              <th>大小</th>
              <th>生成时间</th>
              <th class="op-col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in items" :key="item.id">
              <td class="pick-col">
                <input type="checkbox" :value="item.id" v-model="selected" />
              </td>
              <td class="file-cell">{{ item.filename }}</td>
              <td>
                <span class="kind-tag" :class="`kind-${item.kind}`">{{ item.kind_label }}</span>
              </td>
              <td class="muted">{{ item.date }}</td>
              <td class="muted">{{ item.duration ? `${item.duration}s` : "-" }}</td>
              <td class="muted">{{ formatSize(item.size) }}</td>
              <td class="muted">{{ formatTime(item.created_at) }}</td>
              <td class="op-col">
                <button type="button" class="link" :disabled="downloadingId === item.id" @click="downloadOne(item)">
                  {{ downloadingId === item.id ? "下载中…" : "下载" }}
                </button>
                <button class="link danger-text" @click="removeOne(item.id)">删除</button>
              </td>
            </tr>
            <tr v-if="!loading && items.length === 0">
              <td colspan="8" class="muted">还没有生成过视频</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { apiDelete, apiGet } from "@/lib/api";

type LibraryItem = {
  id: number;
  kind: string;
  kind_label: string;
  tag: string;
  date: string;
  filename: string;
  size: number;
  duration: number;
  created_at: string | null;
  downloadable: boolean;
};

const items = ref<LibraryItem[]>([]);
const selected = ref<number[]>([]);
const kind = ref("");
const loading = ref(true);
const error = ref("");
const message = ref("");
const downloadingId = ref<number | null>(null);

const tabs = [
  { value: "", label: "全部" },
  { value: "ranking", label: "榜单" },
  { value: "inst", label: "机构" },
  { value: "stock", label: "个股" },
  { value: "sectorfund", label: "板块资金" },
];

const allSelected = computed(
  () => items.value.length > 0 && selected.value.length === items.value.length,
);

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const query = kind.value ? `?kind=${kind.value}` : "";
    const result = await apiGet<{ total: number; items: LibraryItem[] }>(`/video/library${query}`);
    items.value = result.items ?? [];
    selected.value = selected.value.filter((id) => items.value.some((item) => item.id === id));
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载失败";
  } finally {
    loading.value = false;
  }
}

function toggleAll() {
  selected.value = allSelected.value ? [] : items.value.map((item) => item.id);
}

function downloadUrl(id: number) {
  const base = import.meta.env.VITE_API_BASE || "/api";
  return `${base}/video/library/${id}/download`;
}

async function downloadOne(item: LibraryItem) {
  if (downloadingId.value !== null) return;
  downloadingId.value = item.id;
  error.value = "";
  message.value = "正在准备下载…";
  try {
    const response = await fetch(downloadUrl(item.id));
    if (!response.ok) throw new Error(`下载失败（${response.status}）`);
    const blob = await response.blob();
    if (blob.size === 0) throw new Error("视频文件为空");
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = item.filename || `video_${item.id}.mp4`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
    message.value = `已开始下载：${item.filename}`;
  } catch (err) {
    message.value = "";
    error.value = err instanceof Error ? err.message : "下载失败";
  } finally {
    downloadingId.value = null;
  }
}

async function downloadZip() {
  if (selected.value.length === 0) return;
  const base = import.meta.env.VITE_API_BASE || "/api";
  const url = `${base}/video/library.zip?ids=${selected.value.join(",")}`;
  message.value = "正在打包，稍等…";
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`打包失败（${response.status}）`);
    const blob = await response.blob();
    const now = new Date();
    const stamp = [
      now.getFullYear(),
      String(now.getMonth() + 1).padStart(2, "0"),
      String(now.getDate()).padStart(2, "0"),
      "_",
      String(now.getHours()).padStart(2, "0"),
      String(now.getMinutes()).padStart(2, "0"),
    ].join("");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `videos_${stamp}.zip`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1500);
    message.value = `已打包 ${selected.value.length} 条视频`;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "打包失败";
    message.value = "";
  }
}

async function removeOne(id: number) {
  if (!window.confirm("删除这条视频？文件会一并删掉。")) return;
  try {
    await apiDelete(`/video/jobs/${id}`);
    items.value = items.value.filter((item) => item.id !== id);
    selected.value = selected.value.filter((value) => value !== id);
    message.value = "已删除";
  } catch (err) {
    error.value = err instanceof Error ? err.message : "删除失败";
  }
}

async function removeSelected() {
  if (selected.value.length === 0) return;
  if (!window.confirm(`删除选中的 ${selected.value.length} 条视频？`)) return;
  const ids = [...selected.value];
  for (const id of ids) {
    try {
      await apiDelete(`/video/jobs/${id}`);
    } catch {
      /* 单条失败不阻塞其它 */
    }
  }
  selected.value = [];
  await load();
  message.value = `已删除 ${ids.length} 条`;
}

function formatSize(bytes: number) {
  if (!bytes) return "-";
  if (bytes > 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.round(bytes / 1024)} KB`;
}

function formatTime(value: string | null) {
  if (!value) return "-";
  const date = new Date(value.endsWith("Z") ? value : `${value}Z`);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN", { hour12: false });
}

onMounted(load);
</script>

<style scoped>
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.bulk {
  display: flex;
  align-items: center;
  gap: 8px;
}

.check-all {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #667085;
  font-size: 13px;
}

.pick-col {
  width: 36px;
  text-align: center;
}

.file-cell {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 13px;
  max-width: 340px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kind-tag {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
}

.kind-ranking {
  background: #eef2ff;
  color: #4338ca;
}

.kind-text {
  background: #fef7e6;
  color: #b45309;
}

.kind-inst {
  background: #ecfdf3;
  color: #027a48;
}

.kind-stock {
  background: #f2f4f7;
  color: #475467;
}

.op-col {
  width: 130px;
  text-align: right;
  white-space: nowrap;
}

.link {
  color: #4338ca;
  font-weight: 600;
  text-decoration: none;
  margin-left: 10px;
  background: none;
  border: none;
  cursor: pointer;
  font-size: 13px;
  padding: 0;
}

.danger-text {
  color: #b42318;
}

button.danger {
  background: #b42318;
  color: #fff;
}

button.danger:disabled {
  opacity: 0.5;
}

@media (max-width: 720px) {
  .toolbar {
    flex-direction: column;
    align-items: stretch;
  }
  .bulk {
    justify-content: space-between;
  }
  .bulk button {
    width: auto !important;
  }
  .file-cell {
    max-width: 180px;
  }
}
</style>
