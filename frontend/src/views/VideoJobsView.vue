<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>任务记录</h1>
          <p class="muted">所有视频渲染任务。渲染由后台 worker 完成，成功后可直接下载 mp4。</p>
        </div>
        <button class="secondary" @click="load" :disabled="loading">{{ loading ? "刷新中" : "刷新" }}</button>
      </div>

      <p class="error" v-if="error">{{ error }}</p>

      <div class="table-wrap">
        <table class="quote-table">
          <thead>
            <tr>
              <th>#</th>
              <th>类型</th>
              <th>内容</th>
              <th>状态</th>
              <th>进度</th>
              <th>更新时间</th>
              <th class="op-col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="job in jobs" :key="job.id">
              <td class="muted">{{ job.id }}</td>
              <td>
                <span class="kind-tag" :class="`kind-${kindOf(job)}`">{{ kindLabel(job) }}</span>
              </td>
              <td class="title-cell">{{ titleOf(job) }}</td>
              <td>
                <span class="status" :class="`status-${job.status}`">{{ statusLabel(job.status) }}</span>
              </td>
              <td class="muted">{{ progressOf(job) }}</td>
              <td class="muted">{{ formatTime(job.updated_at) }}</td>
              <td class="op-col">
                <a v-if="job.downloadable" class="link" :href="downloadUrl(job)" target="_blank" rel="noopener">
                  下载
                </a>
                <span v-else-if="job.status === 'failed'" class="muted" :title="job.error_message || ''">失败</span>
                <span v-else class="muted">—</span>
              </td>
            </tr>
            <tr v-if="!loading && jobs.length === 0">
              <td colspan="7" class="muted">还没有视频任务</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from "vue";
import { apiGet } from "@/lib/api";

type Job = {
  id: number;
  kind: string;
  summary: string;
  status: string;
  progress_done: number | null;
  progress_total: number | null;
  error_message: string | null;
  updated_at: string | null;
  downloadable: boolean;
};

const jobs = ref<Job[]>([]);
const loading = ref(true);
const error = ref("");
let timer: number | undefined;

async function load() {
  loading.value = true;
  error.value = "";
  try {
    jobs.value = await apiGet<Job[]>("/video/tasks?limit=60");
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载任务失败";
  } finally {
    loading.value = false;
  }
}

function kindOf(job: Job): string {
  if (job.kind === "ranking") return "rank";
  if (job.kind === "text") return "text";
  if (job.kind === "inst") return "inst";
  return "stock";
}

function kindLabel(job: Job): string {
  return { rank: "榜单", text: "心法", inst: "机构", stock: "个股" }[kindOf(job)] ?? "个股";
}

function titleOf(job: Job): string {
  return job.summary || "—";
}

function statusLabel(status: string): string {
  return { queued: "排队中", running: "渲染中", succeeded: "已完成", failed: "失败", canceled: "已取消", deleted: "已删除" }[status] ?? status;
}

function progressOf(job: Job): string {
  if (job.status === "running" && job.progress_total) {
    return `${job.progress_done ?? 0} / ${job.progress_total}`;
  }
  if (job.status === "succeeded") return "100%";
  return "—";
}

function formatTime(value: string | null): string {
  if (!value) return "-";
  const date = new Date(value.endsWith("Z") ? value : `${value}Z`);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN", { hour12: false });
}

function downloadUrl(job: Job): string {
  const base = import.meta.env.VITE_API_BASE || "/api";
  return `${base}/video/jobs/${job.id}/download`;
}

onMounted(() => {
  load();
  timer = window.setInterval(load, 15000);
});

onUnmounted(() => {
  if (timer) window.clearInterval(timer);
});
</script>

<style scoped>
.kind-tag {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
}

.kind-rank {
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

.status {
  font-size: 13px;
  font-weight: 600;
}

.status-succeeded {
  color: #027a48;
}

.status-running {
  color: #b54708;
}

.status-failed {
  color: #b42318;
}

.status-queued {
  color: #667085;
}

.title-cell {
  max-width: 320px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.op-col {
  width: 80px;
  text-align: right;
}

.link {
  color: #4338ca;
  font-weight: 600;
  text-decoration: none;
}
</style>
