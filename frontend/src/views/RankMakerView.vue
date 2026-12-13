<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>榜单视频</h1>
          <p class="muted">
            把当天的强势股做成一屏榜单视频（1080×1920）。可以自动筛新高，也可以自己贴 10 个代码。
          </p>
        </div>
        <div class="segmented">
          <button :class="{ secondary: mode !== 'auto' }" @click="mode = 'auto'">自动筛选</button>
          <button :class="{ secondary: mode !== 'manual' }" @click="mode = 'manual'">手动输入</button>
        </div>
      </div>

      <template v-if="mode === 'auto'">
        <div class="filters">
          <div class="segmented">
            <button v-for="option in dayOptions" :key="option" :class="{ secondary: days !== option }" @click="days = option; loadAuto()">
              {{ option === 0 ? "历史新高" : `${option} 日新高` }}
            </button>
          </div>
          <div class="segmented">
            <button :class="{ secondary: basis !== 'close' }" @click="basis = 'close'; loadAuto()">收盘口径</button>
            <button :class="{ secondary: basis !== 'high' }" @click="basis = 'high'; loadAuto()">最高价口径</button>
          </div>
          <div class="segmented">
            <button v-for="option in sortOptions" :key="option.value" :class="{ secondary: sort !== option.value }" @click="sort = option.value; loadAuto()">
              {{ option.label }}
            </button>
          </div>
        </div>
      </template>

      <template v-else>
        <p class="muted hint">
          每行一个：<code>600410</code>、<code>600410.SH</code>、或者直接写中文名 <code>华胜天成</code>（支持
          <code>茅台</code> 这种部分匹配），最多 20 个。名称和涨幅会自动补齐。
        </p>
        <textarea v-model="manualInput" class="manual-input" rows="6" placeholder="华胜天成&#10;常山北明&#10;600519"></textarea>
        <div class="actions">
          <button class="secondary" @click="resolveManual" :disabled="resolving">
            {{ resolving ? "解析中" : "解析代码" }}
          </button>
        </div>
      </template>

      <p class="error" v-if="error">{{ error }}</p>
    </section>

    <section class="section">
      <div class="section-head">
        <h2>
          榜单预览
          <span class="muted count-text">{{ items.length }} 条 · 按涨幅排序</span>
        </h2>
        <button class="secondary" v-if="items.length" @click="items = []">清空</button>
      </div>
      <div class="table-wrap">
        <table class="quote-table">
          <thead>
            <tr>
              <th class="rank-col">#</th>
              <th>代码</th>
              <th>名称</th>
              <th>涨幅</th>
              <th>现价</th>
              <th class="op-col"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in sortedItems" :key="item.symbol">
              <td class="rank-col">{{ index + 1 }}</td>
              <td class="muted">{{ item.symbol }}</td>
              <td>{{ item.name }}</td>
              <td class="num" :class="valueClass(item.pct)">{{ formatPct(item.pct) }}</td>
              <td class="num">{{ item.close ? item.close.toFixed(2) : "-" }}</td>
              <td class="op-col">
                <button class="link" @click="removeItem(item.symbol)">移除</button>
              </td>
            </tr>
            <tr v-if="items.length === 0">
              <td colspan="6" class="muted">
                {{ mode === "auto" ? "没加载到数据，先选天数再试。" : "还没解析代码。" }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="section">
      <h2>生成设置</h2>
      <div class="actions">
        <label class="field">
          <span>标题</span>
          <input v-model.trim="title" placeholder="今日创月新高" />
        </label>
        <label class="field">
          <span>时长(秒)</span>
          <select v-model.number="seconds">
            <option :value="12">12</option>
            <option :value="15">15</option>
            <option :value="20">20</option>
            <option :value="30">30</option>
          </select>
        </label>
        <label class="field">
          <span>版式</span>
          <select v-model="styleMode">
            <option value="classic">经典深色</option>
            <option value="paper">研报白纸</option>
          </select>
        </label>
        <label class="field">
          <span>揭晓方式</span>
          <select v-model="reveal">
            <option value="countdown">倒序（第10名→第1名）</option>
            <option value="normal">顺序（第1名→第10名）</option>
          </select>
        </label>
        <label class="field">
          <span>清晰度</span>
          <select v-model="quality">
            <option value="1080">1080P</option>
            <option value="2k">2K</option>
          </select>
        </label>
        <button @click="generate" :disabled="creating || items.length === 0">
          {{ creating ? "提交中" : `生成榜单视频（${items.length}）` }}
        </button>
      </div>
      <p class="muted" v-if="message">{{ message }}</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { apiGet, apiPost } from "@/lib/api";

type RankItem = { symbol: string; name: string; pct: number; close?: number | null };

const mode = ref<"auto" | "manual">("auto");
const dayOptions = [20, 60, 120, 0];
const sortOptions = [
  { value: "pct", label: "按涨幅" },
  { value: "amount", label: "按成交额" },
  { value: "break", label: "按突破幅度" },
] as const;

const days = ref(20);
const basis = ref<"close" | "high">("close");
const sort = ref<"pct" | "amount" | "break">("pct");
const limit = ref(10);
const items = ref<RankItem[]>([]);
const manualInput = ref("");
const title = ref("今日创月新高");
const seconds = ref(20);
const quality = ref("1080");
const reveal = ref<"countdown" | "normal">("countdown");
const styleMode = ref<"classic" | "paper">("classic");
const loading = ref(false);
const resolving = ref(false);
const creating = ref(false);
const error = ref("");
const message = ref("");

const sortedItems = computed(() => [...items.value].sort((a, b) => b.pct - a.pct));

async function loadAuto() {
  loading.value = true;
  error.value = "";
  try {
    const result = await apiGet<{ hits: Array<{ symbol: string; name: string; pct_chg: number | null; close: number }> }>(
      `/market/new-highs?days=${days.value}&basis=${basis.value}&sort=${sort.value}&limit=${limit.value}`,
    );
    items.value = (result.hits ?? []).map((hit) => ({
      symbol: hit.symbol,
      name: hit.name,
      pct: hit.pct_chg ?? 0,
      close: hit.close,
    }));
    title.value =
      days.value === 0
        ? "今日历史新高"
        : days.value <= 22
          ? "今日创月新高"
          : days.value <= 66
            ? "今日创季新高"
            : "今日创半年新高";
  } catch (err) {
    error.value = err instanceof Error ? err.message : "加载榜单失败";
  } finally {
    loading.value = false;
  }
}

async function resolveManual() {
  const symbols = manualInput.value
    .split(/[\n,，;；\s]+/)
    .map((token) => token.trim())
    .filter(Boolean)
    .slice(0, 20);
  if (symbols.length === 0) {
    error.value = "先输入几个代码";
    return;
  }
  resolving.value = true;
  error.value = "";
  try {
    const result = await apiPost<{ items: RankItem[]; unmatched: string[] }>("/market/resolve-symbols", { symbols });
    items.value = result.items ?? [];
    if (result.unmatched?.length) {
      error.value = `没找到：${result.unmatched.join("、")}`;
    } else if (items.value.length === 0) {
      error.value = "这些代码没查到行情";
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : "解析失败";
  } finally {
    resolving.value = false;
  }
}

function removeItem(symbol: string) {
  items.value = items.value.filter((item) => item.symbol !== symbol);
}

async function generate() {
  creating.value = true;
  error.value = "";
  message.value = "";
  try {
    const result = await apiPost<{ job_id: number; count: number }>("/video/rank-job", {
      title: title.value || "今日创月新高",
      items: sortedItems.value.map((item) => ({ symbol: item.symbol, name: item.name, pct: item.pct })),
      video_seconds: seconds.value,
      quality: quality.value,
      reveal: reveal.value,
      style: styleMode.value,
    });
    message.value = `已提交任务 #${result.job_id}（${result.count} 条），到视频页下载。`;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "提交失败";
  } finally {
    creating.value = false;
  }
}

function formatPct(value: number | null | undefined) {
  if (value == null) return "-";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${numeric >= 0 ? "+" : ""}${numeric.toFixed(2)}%` : "-";
}

function valueClass(value: number | null | undefined) {
  const numeric = Number(value ?? 0);
  if (numeric > 0) return "up";
  if (numeric < 0) return "down";
  return "";
}

onMounted(loadAuto);
</script>

<style scoped>
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.hint {
  font-size: 13px;
  line-height: 1.7;
  margin: 0 0 8px;
}

.manual-input {
  width: 100%;
  box-sizing: border-box;
  padding: 12px 14px;
  border: 1px solid #e4e9ef;
  border-radius: 10px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 14px;
  line-height: 1.6;
  resize: vertical;
}

.rank-col {
  width: 48px;
  text-align: center;
  color: #8a94a6;
}

.op-col {
  width: 72px;
  text-align: right;
}

.link {
  background: none;
  border: none;
  color: #0f766e;
  font-size: 13px;
  cursor: pointer;
  padding: 0;
}

.section-head > button.secondary {
  justify-self: end;
  width: fit-content;
  white-space: nowrap;
}

@media (max-width: 560px) {
  .segmented button,
  .actions button {
    width: auto !important;
  }
}
</style>
