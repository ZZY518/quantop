<template>
  <div class="page">
    <section class="section">
      <h1>定时任务</h1>
      <p class="muted">配置后台自动运行的定时任务，保存后即时生效（无需重启服务）。</p>
      <div class="actions">
        <button @click="createBlank">新建任务</button>
        <button class="secondary" @click="loadConfigs" :disabled="loading">刷新</button>
      </div>
      <p class="muted" v-if="message">{{ message }}</p>
      <p class="error" v-if="error">{{ error }}</p>
    </section>

    <section class="section" v-if="editing">
      <h2>{{ editingId !== null ? `编辑任务 #${editingId}` : "新建任务" }}</h2>
      <div class="form-grid">
        <label class="field">
          <span>任务名称</span>
          <input v-model.trim="form.name" placeholder="例如：每日同步成交额榜" />
        </label>
        <label class="field">
          <span>任务类型</span>
          <select v-model="form.task_type" @change="applyTaskDefaults">
            <option v-for="t in taskTypes" :key="t" :value="t">{{ taskTypeLabel(t) }}</option>
          </select>
        </label>
        <label class="field">
          <span>Cron 表达式</span>
          <input v-model.trim="form.cron" placeholder="分 时 日 月 周，如 0 18 * * 1-5" />
        </label>
        <label class="field">
          <span>是否启用</span>
          <select v-model="form.enabled">
            <option :value="true as boolean">启用</option>
            <option :value="false as boolean">停用</option>
          </select>
        </label>
        <label class="field" v-if="form.task_type === 'sync'">
          <span>同步数量</span>
          <input v-model.number="form.payload_json.limit" type="number" min="1" max="500" step="1" />
        </label>
        <template v-if="form.task_type === 'inst_video'">
          <label class="field">
            <span>回溯天数</span>
            <select v-model.number="form.payload_json.days">
              <option :value="5">5 天</option>
              <option :value="10">10 天</option>
              <option :value="20">20 天</option>
            </select>
          </label>
          <label class="field">
            <span>每榜数量</span>
            <select v-model.number="form.payload_json.top">
              <option :value="5">5 只</option>
              <option :value="10">10 只</option>
            </select>
          </label>
          <label class="field">
            <span>视频时长(秒)</span>
            <input v-model.number="form.payload_json.video_seconds" type="number" min="5" max="120" step="1" />
          </label>
          <label class="field">
            <span>版式</span>
            <select v-model="form.payload_json.style">
              <option value="dark">深色高级</option>
              <option value="focus">抖音强化</option>
              <option value="light">浅色简洁</option>
            </select>
          </label>
        </template>

        <template v-if="form.task_type === 'new_high_video'">
          <label class="field">
            <span>新高天数</span>
            <select v-model.number="form.payload_json.days">
              <option :value="20">20 日</option>
              <option :value="60">60 日</option>
              <option :value="120">120 日</option>
            </select>
          </label>
          <label class="field">
            <span>每天出片数</span>
            <input v-model.number="form.payload_json.max_videos" type="number" min="1" max="20" />
          </label>
          <label class="field">
            <span>视频时长(秒)</span>
            <input v-model.number="form.payload_json.video_seconds" type="number" min="5" max="120" />
          </label>
          <label class="field">
            <span>回看交易日</span>
            <input v-model.number="form.payload_json.lookback_trading_days" type="number" min="5" max="250" />
          </label>
        </template>
        <label class="field field-wide">
          <span>说明</span>
          <input v-model.trim="form.description" placeholder="可选" />
        </label>
      </div>
      <div class="actions">
        <button @click="save" :disabled="saving">保存</button>
        <button class="secondary" @click="cancelEdit">取消</button>
      </div>
    </section>

    <section class="section">
      <h2>任务列表</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>名称</th>
              <th>类型</th>
              <th>Cron</th>
              <th>状态</th>
              <th>上次执行</th>
              <th>说明</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="config in configs" :key="config.id">
              <td>{{ config.id }}</td>
              <td>{{ config.name }}</td>
              <td>{{ taskTypeLabel(config.task_type) }}</td>
              <td><code>{{ config.cron }}</code></td>
              <td>
                <span :class="{ running: config.enabled }">{{ config.enabled ? "启用" : "停用" }}</span>
              </td>
              <td>{{ formatBeijingTime(config.last_run_at) }}</td>
              <td>{{ config.description || "-" }}</td>
              <td>
                <div class="row-actions">
                  <button class="secondary" @click="runNow(config)" :disabled="runningId === config.id">
                    {{ runningId === config.id ? "执行中" : "立即执行" }}
                  </button>
                  <button class="mini" @click="startEdit(config)">编辑</button>
                  <button
                    class="mini"
                    :class="{ danger: !config.enabled }"
                    @click="toggleEnabled(config)"
                  >
                    {{ config.enabled ? "停用" : "启用" }}
                  </button>
                  <button class="mini danger" @click="remove(config)">删除</button>
                </div>
              </td>
            </tr>
            <tr v-if="configs.length === 0">
              <td colspan="8" class="muted">暂无定时任务，点"新建任务"添加。</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import {
  apiDelete,
  apiGet,
  apiPost,
  apiPut,
  type SchedulerConfig,
  type SchedulerConfigInput,
} from "@/lib/api";

const configs = ref<SchedulerConfig[]>([]);
const taskTypes = ref<string[]>([]);
const loading = ref(false);
const saving = ref(false);
const message = ref("");
const error = ref("");
const editing = ref(false);
const editingId = ref<number | null>(null);
const form = reactive({
  name: "",
  task_type: "sync",
  cron: "0 18 * * 1-5",
  enabled: true as boolean,
  payload_json: { limit: 100 } as Record<string, unknown>,
  description: "",
});

async function loadConfigs() {
  loading.value = true;
  error.value = "";
  try {
    const [configList, types] = await Promise.all([
      apiGet<SchedulerConfig[]>("/scheduler/configs"),
      apiGet<{ task_types: string[] }>("/scheduler/task-types"),
    ]);
    configs.value = configList;
    taskTypes.value = types.task_types;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载定时任务失败";
  } finally {
    loading.value = false;
  }
}

function createBlank() {
  editing.value = true;
  editingId.value = null;
  form.name = "";
  form.task_type = "sync";
  form.cron = "0 18 * * 1-5";
  form.enabled = true;
  form.payload_json = { limit: 100 };
  form.description = "";
}

function startEdit(config: SchedulerConfig) {
  editing.value = true;
  editingId.value = config.id;
  form.name = config.name;
  form.task_type = config.task_type;
  form.cron = config.cron;
  form.enabled = config.enabled;
  form.payload_json = { ...config.payload_json };
  form.description = config.description || "";
}

function cancelEdit() {
  editing.value = false;
  editingId.value = null;
}

function applyTaskDefaults() {
  if (form.task_type === "inst_video") {
    form.payload_json = { days: 10, top: 5, video_seconds: 20, style: "dark" };
  } else if (form.task_type === "new_high_video") {
    form.payload_json = { days: 20, max_videos: 3, video_seconds: 30, lookback_trading_days: 60 };
  } else if (form.task_type === "sync") {
    form.payload_json = { limit: 100 };
  } else {
    form.payload_json = {};
  }
}

async function save() {
  if (!form.name.trim()) {
    error.value = "任务名称不能为空";
    return;
  }
  saving.value = true;
  error.value = "";
  const body: SchedulerConfigInput = {
    name: form.name.trim(),
    task_type: form.task_type,
    cron: form.cron.trim(),
    enabled: form.enabled,
    payload_json: form.payload_json,
    description: form.description.trim() || null,
  };
  try {
    if (editingId.value === null) {
      await apiPost<SchedulerConfig>("/scheduler/configs", body);
      message.value = "任务已创建";
    } else {
      await apiPut<SchedulerConfig>(`/scheduler/configs/${editingId.value}`, body);
      message.value = "任务已更新";
    }
    cancelEdit();
    await loadConfigs();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "保存定时任务失败";
  } finally {
    saving.value = false;
  }
}

const runningId = ref<number | null>(null);

async function runNow(config: SchedulerConfig) {
  runningId.value = config.id;
  message.value = "";
  error.value = "";
  try {
    await apiPost(`/scheduler/configs/${config.id}/run`, {});
    message.value = `已触发「${config.name}」，可在同步日志查看进度`;
    setTimeout(loadConfigs, 1500);
  } catch (err) {
    error.value = err instanceof Error ? err.message : "触发失败";
  } finally {
    runningId.value = null;
  }
}

async function toggleEnabled(config: SchedulerConfig) {
  try {
    await apiPut<SchedulerConfig>(`/scheduler/configs/${config.id}`, { enabled: !config.enabled });
    message.value = config.enabled ? "任务已停用" : "任务已启用";
    await loadConfigs();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "切换任务状态失败";
  }
}

async function remove(config: SchedulerConfig) {
  if (!window.confirm(`确认删除定时任务「${config.name}」？`)) return;
  try {
    await apiDelete<{ deleted: boolean }>(`/scheduler/configs/${config.id}`);
    message.value = "任务已删除";
    if (editingId.value === config.id) cancelEdit();
    await loadConfigs();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "删除定时任务失败";
  }
}

function taskTypeLabel(value: string) {
  const map: Record<string, string> = {
    sync: "同步数据",
    rebuild_factors: "重算因子评分",
    new_high_video: "新高自动出片",
    inst_video: "机构动向自动出片",
  };
  return map[value] || value;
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

onMounted(loadConfigs);
</script>
