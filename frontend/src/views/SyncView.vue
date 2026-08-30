<template>
  <div class="page">
    <section class="section">
      <h1>同步任务</h1>
      <div class="actions">
        <label class="field">
          <span>成交额榜前N</span>
          <input v-model.number="syncLimit" type="number" min="1" max="500" step="1" :disabled="isSyncBlocked" />
        </label>
        <button @click="runSync" :disabled="isSyncBlocked">
          {{ isSyncBlocked ? "同步中" : "同步数据" }}
        </button>
        <button class="secondary" @click="backfillListingHistory" :disabled="isSyncBlocked">
          回补上市以来
        </button>
        <button class="secondary" @click="rebuildFactors" :disabled="isSyncBlocked">
          重算因子评分
        </button>
        <button class="danger" v-if="isSyncBlocked" @click="stopSync" :disabled="stoppingSync">
          {{ stoppingSync ? "停止中" : "停止同步" }}
        </button>
        <button class="secondary" @click="loadLogs" :disabled="loadingLogs">
          {{ loadingLogs ? "刷新中" : "刷新日志" }}
        </button>
        <button class="secondary danger" @click="clearLogs" :disabled="clearingLogs || activeLogId !== null">
          {{ clearingLogs ? "清除中" : "清除日志" }}
        </button>
      </div>
      <p class="muted" v-if="message">{{ message }}</p>
      <p class="error" v-if="error">{{ error }}</p>
      <div class="sync-progress" v-if="activeLog">
        <div class="progress-meta">
          <span>{{ activeLog.progress_message || "同步任务运行中" }}</span>
          <strong>{{ progressPercent(activeLog) }}%</strong>
        </div>
        <div class="progress-bar" :class="{ indeterminate: activeLog.progress_total === 0 }">
          <div class="progress-fill" :style="{ width: `${progressPercent(activeLog)}%` }"></div>
        </div>
        <div class="progress-detail">
          {{ activeLog.progress_done }} / {{ activeLog.progress_total || "-" }}
        </div>
      </div>
      <div class="log-feed" ref="logFeedEl" v-if="logFeed.length > 0">
        <div v-for="(line, index) in logFeed" :key="index" class="log-line">
          <span class="log-time">{{ line.time }}</span>
          <span class="log-text">{{ line.text }}</span>
        </div>
      </div>
      <div class="log-feed log-feed-empty" v-else>
        <span class="log-text muted">暂无运行日志，执行同步任务后这里会实时滚动显示进度。</span>
      </div>
    </section>

    <section class="section">
      <h2>按代码同步</h2>
      <p class="muted">输入 A股代码（如 600000）或美股代码（如 AAPL），逐条拉取到本地。</p>
      <div class="actions">
        <label class="field">
          <span>A股代码</span>
          <input
            v-model.trim="cnSymbol"
            placeholder="如 600000 / 000001"
            :disabled="cnSyncing"
            @keyup.enter="syncCnStock"
          />
        </label>
        <button @click="syncCnStock" :disabled="cnSyncing || !cnSymbol.trim()">
          {{ cnSyncing ? "拉取中…" : "拉取A股" }}
        </button>
        <span class="divider" aria-hidden="true"></span>
        <label class="field">
          <span>美股代码</span>
          <input v-model.trim="usSymbol" placeholder="如 AAPL / TSLA" :disabled="usSyncing" @keyup.enter="syncUsStock" />
        </label>
        <label class="field">
          <span>历史</span>
          <select v-model.number="usYears" :disabled="usSyncing">
            <option :value="0">全部</option>
            <option :value="1">1年</option>
            <option :value="3">3年</option>
            <option :value="5">5年</option>
            <option :value="10">10年</option>
          </select>
        </label>
        <button @click="syncUsStock" :disabled="usSyncing || !usSymbol.trim()">
          {{ usSyncing ? "拉取中…" : "拉取美股" }}
        </button>
      </div>
      <p class="muted" v-if="cnMessage || usMessage">{{ cnMessage }}{{ cnMessage && usMessage ? " | " : "" }}{{ usMessage }}</p>
      <p class="error" v-if="cnError">{{ cnError }}</p>
      <p class="error" v-if="usError">{{ usError }}</p>
    </section>

    <section class="section">
      <h2>同步日志</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>任务</th>
              <th>来源</th>
              <th>状态</th>
              <th>业务日期</th>
              <th>总数</th>
              <th>成功</th>
              <th>失败</th>
              <th>进度</th>
              <th>开始时间</th>
              <th>错误</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="log in logs" :key="log.id">
              <td>{{ log.id }}</td>
              <td>{{ log.task_name }}</td>
              <td>{{ log.source }}</td>
              <td>
                <span :class="{ running: log.status === 'running' }">{{ log.status }}</span>
              </td>
              <td>{{ log.biz_date || "-" }}</td>
              <td>{{ log.total_count }}</td>
              <td>{{ log.success_count }}</td>
              <td>{{ log.fail_count }}</td>
              <td class="log-progress-cell">
                <div class="mini-progress">
                  <div class="mini-progress-fill" :style="{ width: `${progressPercent(log)}%` }"></div>
                </div>
                <span>{{ progressText(log) }}</span>
              </td>
              <td>{{ formatBeijingTime(log.start_time) }}</td>
              <td>{{ log.id === activeLogId && log.status === "running" ? "同步未完成，请等待" : log.error_message || "-" }}</td>
            </tr>
            <tr v-if="logs.length === 0">
              <td colspan="11" class="muted">暂无同步日志。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { apiDelete, apiGet, apiPost, type SyncLog } from "@/lib/api";

type LogFeedLine = { time: string; text: string };

const logs = ref<SyncLog[]>([]);
const logFeed = ref<LogFeedLine[]>([]);
const logFeedEl = ref<HTMLElement | null>(null);
const lastFeedMessage = ref("");
const message = ref("");
const error = ref("");
const running = ref(false);
const loadingLogs = ref(false);
const clearingLogs = ref(false);
const stoppingSync = ref(false);
const syncLimit = ref(10);
const activeLogId = ref<number | null>(null);
const usSymbol = ref("");
const usYears = ref(0);
const usSyncing = ref(false);
const usMessage = ref("");
const usError = ref("");
const cnSymbol = ref("");
const cnSyncing = ref(false);
const cnMessage = ref("");
const cnError = ref("");
let socket: WebSocket | null = null;
let reconnectTimer: number | undefined;

const isSyncBlocked = computed(() => running.value || activeLogId.value !== null);
const activeLog = computed(() => logs.value.find((log) => log.id === activeLogId.value) ?? null);

async function loadLogs() {
  loadingLogs.value = true;
  error.value = "";
  try {
    logs.value = await apiGet<SyncLog[]>("/sync/logs");
    updateActiveLog();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载同步日志失败";
  } finally {
    loadingLogs.value = false;
  }
}

async function runSync() {
  if (isSyncBlocked.value) return;
  const limit = normalizeLimit(syncLimit.value);
  syncLimit.value = limit;
  running.value = true;
  message.value = `执行中，本次同步 ${limit} 只股票`;
  error.value = "";
  try {
    const log = await apiPost<SyncLog>(`/sync/run?limit=${limit}`);
    activeLogId.value = log.status === "running" ? log.id : null;
    message.value = log.status === "running" ? `同步任务已启动，日志 ID ${log.id}` : `${log.task_name} ${log.status}，成功 ${log.success_count} 条`;
    await loadLogs();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "同步任务执行失败";
    message.value = "";
  } finally {
    running.value = false;
  }
}

async function backfillListingHistory() {
  if (isSyncBlocked.value) return;
  running.value = true;
  message.value = "正在启动上市以来历史回补";
  error.value = "";
  try {
    const log = await apiPost<SyncLog>("/sync/backfill-listing-history");
    activeLogId.value = log.status === "running" ? log.id : null;
    message.value = log.status === "running" ? `回补任务已启动，日志 ID ${log.id}` : `${log.task_name} ${log.status}`;
    await loadLogs();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "启动历史回补失败";
    message.value = "";
  } finally {
    running.value = false;
  }
}

async function rebuildFactors() {
  if (isSyncBlocked.value) return;
  running.value = true;
  message.value = "正在启动因子和横截面评分重算";
  error.value = "";
  try {
    const log = await apiPost<SyncLog>("/factors/rebuild-all");
    activeLogId.value = log.status === "running" ? log.id : null;
    message.value = log.status === "running" ? `重算任务已启动，日志 ID ${log.id}` : `${log.task_name} ${log.status}`;
    await loadLogs();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "启动因子评分重算失败";
    message.value = "";
  } finally {
    running.value = false;
  }
}

async function stopSync() {
  if (!isSyncBlocked.value || stoppingSync.value) return;
  stoppingSync.value = true;
  error.value = "";
  try {
    const result = await apiPost<{ ok: boolean; stopping: boolean; reason?: string }>("/sync/stop");
    message.value = result.stopping
      ? "正在停止同步，等待当前步骤完成…"
      : result.reason === "no running sync"
        ? "当前没有运行中的同步任务"
        : "停止请求已发出";
  } catch (err) {
    error.value = err instanceof Error ? err.message : "停止同步失败";
  } finally {
    stoppingSync.value = false;
  }
}

async function syncCnStock() {
  const symbol = cnSymbol.value.trim();
  if (!symbol || cnSyncing.value) return;
  cnSyncing.value = true;
  cnMessage.value = "";
  cnError.value = "";
  try {
    const result = await apiPost<{ symbol: string; rows: number }>(
      `/sync/cn-stock?symbol=${encodeURIComponent(symbol)}`,
    );
    cnMessage.value = `已拉取 ${result.symbol} ${result.rows} 条新增日线`;
  } catch (err) {
    cnError.value = err instanceof Error ? err.message : "拉取A股失败";
  } finally {
    cnSyncing.value = false;
  }
}

async function syncUsStock() {
  const symbol = usSymbol.value.trim().toUpperCase();
  if (!symbol || usSyncing.value) return;
  usSyncing.value = true;
  usMessage.value = "";
  usError.value = "";
  try {
    const result = await apiPost<{ symbol: string; rows: number; start_date: string | null; end_date: string | null }>(
      `/sync/us-stock?symbol=${encodeURIComponent(symbol)}&years=${usYears.value}`,
    );
    usMessage.value = `已拉取 ${result.symbol} ${result.rows} 条日线（${result.start_date || "-"} ~ ${result.end_date || "-"}）`;
  } catch (err) {
    usError.value = err instanceof Error ? err.message : "拉取美股失败";
  } finally {
    usSyncing.value = false;
  }
}

async function clearLogs() {
  if (activeLogId.value !== null) return;
  clearingLogs.value = true;
  error.value = "";
  try {
    const result = await apiDelete<{ deleted_count: number }>("/sync/logs");
    message.value = `已清除 ${result.deleted_count} 条同步日志`;
    await loadLogs();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "清除同步日志失败";
  } finally {
    clearingLogs.value = false;
  }
}

function updateActiveLog() {
  const runningLog = logs.value.find((log) => log.status === "running");
  const previousActiveId = activeLogId.value;
  activeLogId.value = runningLog?.id ?? null;
  if (activeLogId.value === null && previousActiveId !== null) {
    const finished = logs.value.find((log) => log.id === previousActiveId);
    const status = finished?.status ?? "";
    if (status === "cancelled" || status === "canceled") {
      message.value = "同步已停止";
    } else if (status === "failed") {
      message.value = "同步失败";
    } else if (running.value) {
      message.value = "同步已结束";
    }
  }
}

function upsertLog(log: SyncLog) {
  const index = logs.value.findIndex((item) => item.id === log.id);
  if (index === -1) {
    logs.value = [log, ...logs.value];
    if (log.status === "running") {
      logFeed.value = [];
      lastFeedMessage.value = "";
    }
  } else {
    logs.value = logs.value.map((item, i) => (i === index ? { ...item, ...log } : item));
  }
  updateActiveLog();
  appendToFeed(log);
}

function appendToFeed(log: SyncLog) {
  const text = log.progress_message?.trim();
  if (!text) return;
  if (text === lastFeedMessage.value) return;
  const prefix = log.status === "running" ? "" : `[${log.status}] `;
  logFeed.value.push({
    time: formatBeijingTime(log.status === "running" ? log.start_time : log.end_time || log.start_time),
    text: `${prefix}${text}`,
  });
  lastFeedMessage.value = text;
  if (logFeed.value.length > 200) {
    logFeed.value = logFeed.value.slice(-200);
  }
  scrollFeed();
}

function scrollFeed() {
  void nextTick(() => {
    const el = logFeedEl.value;
    if (el) el.scrollTop = el.scrollHeight;
  });
}

function connectSocket() {
  if (socket !== null && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) return;
  const apiBase = import.meta.env.VITE_API_BASE || "/api";
  let url: string;
  if (/^https?:\/\//.test(apiBase)) {
    url = `${apiBase.replace(/^http/, "ws")}/ws/sync-logs`;
  } else {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    url = `${protocol}//${window.location.host}${apiBase}/ws/sync-logs`;
  }
  socket = new WebSocket(url);
  socket.onmessage = (event) => {
    try {
      const message = JSON.parse(event.data);
      if (message.event === "sync_log" && message.payload) {
        upsertLog(message.payload);
      }
    } catch {
      // ignore malformed frames
    }
  };
  socket.onclose = () => {
    socket = null;
    scheduleReconnect();
  };
  socket.onerror = () => {
    socket?.close();
  };
}

function scheduleReconnect() {
  if (reconnectTimer !== undefined) return;
  reconnectTimer = window.setTimeout(() => {
    reconnectTimer = undefined;
    connectSocket();
  }, 3000);
}

function disconnectSocket() {
  if (reconnectTimer !== undefined) {
    window.clearTimeout(reconnectTimer);
    reconnectTimer = undefined;
  }
  if (socket !== null) {
    socket.onclose = null;
    socket.close();
    socket = null;
  }
}

function normalizeLimit(value: number) {
  if (!Number.isFinite(value)) return 10;
  return Math.min(500, Math.max(1, Math.floor(value)));
}

function progressPercent(log: SyncLog) {
  if (isFinished(log)) return 100;
  if (!log.progress_total) return log.status === "running" ? 8 : 0;
  return Math.min(100, Math.max(0, Math.round((log.progress_done / log.progress_total) * 100)));
}

function progressText(log: SyncLog) {
  if (isFinished(log)) return "100%";
  if (!log.progress_total) return log.status === "running" ? "准备中" : "-";
  return `${progressPercent(log)}%`;
}

function isFinished(log: SyncLog) {
  const status = log.status.trim().toLowerCase();
  return status === "success" || status === "partial_success";
}

function formatBeijingTime(value: string | null | undefined) {
  if (!value) return "-";
  const isoValue = value.includes("Z") || /[+-]\d{2}:\d{2}$/.test(value) ? value : `${value}Z`;
  const date = new Date(isoValue);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
}

onMounted(async () => {
  await loadLogs();
  connectSocket();
});

onBeforeUnmount(disconnectSocket);
</script>
