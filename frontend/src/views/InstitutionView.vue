<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>机构动向</h1>
          <p class="muted">
            手动填两组股票，生成「机构净买入 / 净卖出」双栏榜单视频（1080×1920）。左边填净买入，右边填净卖出。
          </p>
        </div>
        <button class="secondary" @click="fetchAuto" :disabled="loading">
          {{ loading ? "拉取中" : "从龙虎榜填充" }}
        </button>
      </div>

      <div class="two-col">
        <label class="field stacked">
          <span>净买入（每行：名称,净额亿,涨幅%）</span>
          <textarea v-model="buyText" class="inst-input" rows="7"
            placeholder="领先股份,2.61,10.0&#10;恒运昌,2.10,8.89&#10;托伦斯,1.59,1.96"></textarea>
        </label>
        <label class="field stacked">
          <span>净卖出（每行：名称,净额亿,涨幅%）</span>
          <textarea v-model="sellText" class="inst-input" rows="7"
            placeholder="拓维信息,-1.42,-10.0&#10;九安医疗,-1.07,10.0&#10;东信和平,-0.80,10.0"></textarea>
        </label>
      </div>

      <div class="actions">
        <label class="field">
          <span>数据日期</span>
          <input v-model="asOf" type="date" />
        </label>
        <label class="field">
          <span>时长(秒)</span>
          <select v-model.number="seconds">
            <option :value="10">10</option>
            <option :value="12">12</option>
            <option :value="15">15</option>
            <option :value="20">20</option>
          </select>
        </label>
        <label class="field">
          <span>版式</span>
          <select v-model="style">
            <option value="light">板块资金同款（浅色）</option>
            <option value="dark">深色高级</option>
            <option value="focus">抖音强化</option>
          </select>
        </label>
        <label class="field">
          <span>配乐</span>
          <select v-model="music">
            <option value="">不加</option>
            <option value="auto">随机</option>
            <option v-for="track in tracks" :key="track" :value="track">{{ track }}</option>
          </select>
        </label>
        <button @click="generate" :disabled="creating || (buyItems.length === 0 && sellItems.length === 0)">
          {{ creating ? "提交中" : `生成机构动向视频（${buyItems.length}/${sellItems.length}）` }}
        </button>
      </div>
      <p class="muted" v-if="message">{{ message }}</p>
      <p class="error" v-if="error">{{ error }}</p>
      <p class="muted hint">
        格式：<code>名称,净额,涨幅</code>；净额单位是<b>亿</b>，卖出填负数（如 <code>-1.42</code>）。也支持
        <code>代码,名称,净额,涨幅</code> 四段式，代码仅作记录用。
      </p>
    </section>

    <section class="section">
      <div class="two-col">
        <div class="board buy-board">
          <div class="board-head">
            <h2>净买入 TOP{{ buyItems.length }}</h2>
            <span class="muted">按净额排序</span>
          </div>
          <table class="quote-table">
            <thead>
              <tr><th class="rank">#</th><th>股票</th><th>机构净买入</th><th>收盘涨幅</th></tr>
            </thead>
            <tbody>
              <tr v-for="(row, index) in buyItems" :key="`${row.name}-${index}`">
                <td class="rank">{{ index + 1 }}</td>
                <td>{{ row.name }}<span class="code" v-if="row.symbol">{{ row.symbol }}</span></td>
                <td class="num buy">{{ formatNet(row.net) }}</td>
                <td class="num" :class="valueClass(row.pct)">{{ formatPct(row.pct) }}</td>
              </tr>
              <tr v-if="buyItems.length === 0"><td colspan="4" class="muted">左边还没填内容</td></tr>
            </tbody>
          </table>
        </div>

        <div class="board sell-board">
          <div class="board-head">
            <h2>净卖出 TOP{{ sellItems.length }}</h2>
            <span class="muted">按净额排序</span>
          </div>
          <table class="quote-table">
            <thead>
              <tr><th class="rank">#</th><th>股票</th><th>机构净卖出</th><th>收盘涨幅</th></tr>
            </thead>
            <tbody>
              <tr v-for="(row, index) in sellItems" :key="`${row.name}-${index}`">
                <td class="rank">{{ index + 1 }}</td>
                <td>{{ row.name }}<span class="code" v-if="row.symbol">{{ row.symbol }}</span></td>
                <td class="num sell">{{ formatNet(row.net) }}</td>
                <td class="num" :class="valueClass(row.pct)">{{ formatPct(row.pct) }}</td>
              </tr>
              <tr v-if="sellItems.length === 0"><td colspan="4" class="muted">右边还没填内容</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { apiGet, apiPost } from "@/lib/api";

type Row = { name: string; symbol: string; net: number; pct: number };

const buyText = ref("领先股份,2.61,10.0\n恒运昌,2.10,8.89\n托伦斯,1.59,1.96\n冰山冷热,1.04,9.98\n荣联科技,0.72,1.5");
const sellText = ref("拓维信息,-1.42,-10.0\n九安医疗,-1.07,10.0\n东信和平,-0.80,10.0\n天源迪科,-0.57,-15.8\n开润股份,-0.38,15.53");
const asOf = ref(new Date().toISOString().slice(0, 10));
const seconds = ref(10);
const music = ref("");
const style = ref("light");
const tracks = ref<string[]>([]);
const loading = ref(false);
const creating = ref(false);
const message = ref("");
const error = ref("");

/** 每行：名称,净额,涨幅 或 代码,名称,净额,涨幅 */
function parse(text: string, positive: boolean): Row[] {
  const rows: Row[] = [];
  text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .forEach((line) => {
      const parts = line.split(/[,，\t]+/).map((part) => part.trim());
      if (parts.length < 2) return;
      let symbol = "";
      let name = "";
      let net = 0;
      let pct = 0;
      if (parts.length >= 4 && /^\d{6}$/.test(parts[0])) {
        symbol = parts[0];
        name = parts[1];
        net = Number(parts[2]) || 0;
        pct = Number(parts[3]) || 0;
      } else {
        name = parts[0];
        net = Number(parts[1]) || 0;
        pct = Number(parts[2]) || 0;
      }
      if (!name) return;
      // 卖出栏统一成负数，避免填成正的
      if (!positive && net > 0) net = -net;
      rows.push({ name, symbol, net, pct });
    });
  // 卖出榜把「卖得最多」放最前，买入榜反过来
  return rows.sort((a, b) => (positive ? b.net - a.net : a.net - b.net));
}

const buyItems = computed(() => parse(buyText.value, true).filter((row) => row.net > 0));
const sellItems = computed(() => parse(sellText.value, false).filter((row) => row.net < 0));

async function fetchAuto() {
  loading.value = true;
  error.value = "";
  try {
    const data = await apiGet<{ as_of: string | null; buy: Row[]; sell: Row[] }>(
      "/market/institution-flows?days=10&top=5",
    );
    if (data.buy?.length) {
      buyText.value = data.buy.map((row) => `${row.name},${(row.net / 1e8).toFixed(2)},${row.pct ?? 0}`).join("\n");
    }
    if (data.sell?.length) {
      sellText.value = data.sell.map((row) => `${row.name},${(row.net / 1e8).toFixed(2)},${row.pct ?? 0}`).join("\n");
    }
    if (data.as_of) asOf.value = data.as_of;
    message.value = "已从龙虎榜填充，可再手工修改";
  } catch (err) {
    error.value = err instanceof Error ? err.message : "拉取失败";
  } finally {
    loading.value = false;
  }
}

async function loadMusic() {
  try {
    const result = await apiGet<{ tracks: string[] }>("/video/music");
    tracks.value = result.tracks ?? [];
  } catch {
    tracks.value = [];
  }
}

async function generate() {
  creating.value = true;
  error.value = "";
  message.value = "";
  try {
    const result = await apiPost<{ job_id: number; buy: number; sell: number }>("/video/inst-job", {
      as_of: asOf.value,
      buy_items: buyItems.value,
      sell_items: sellItems.value,
      video_seconds: seconds.value,
      music: music.value,
      style: style.value,
    });
    message.value = `已提交任务 #${result.job_id}（买入 ${result.buy} 只 / 卖出 ${result.sell} 只），到视频页下载。`;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "提交失败";
  } finally {
    creating.value = false;
  }
}

function formatNet(value: number) {
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}亿`;
}

function formatPct(value: number) {
  return `${value >= 0 ? "+" : ""}${value.toFixed(2)}%`;
}

function valueClass(value: number) {
  return value > 0 ? "up" : value < 0 ? "down" : "";
}

onMounted(loadMusic);
</script>

<style scoped>
.two-col {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(380px, 1fr));
  gap: 16px;
}

.field.stacked {
  align-items: stretch;
  flex-direction: column;
  gap: 6px;
}

.inst-input {
  width: 100%;
  box-sizing: border-box;
  padding: 12px 14px;
  border: 1px solid #e4e9ef;
  border-radius: 10px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 14px;
  line-height: 1.7;
  resize: vertical;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
  margin-top: 12px;
}

.board {
  border: 1px solid #e4e9ef;
  border-radius: 14px;
  padding: 12px 14px;
  background: #fff;
}

.buy-board {
  border-top: 3px solid #b42318;
}

.sell-board {
  border-top: 3px solid #027a48;
}

.board-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 8px;
}

.board-head h2 {
  font-size: 17px;
  margin: 0;
}

.rank {
  width: 40px;
  color: #98a2b3;
}

.code {
  margin-left: 8px;
  color: #98a2b3;
  font-size: 12px;
}

.num.buy {
  color: #b42318;
  font-weight: 700;
}

.num.sell {
  color: #027a48;
  font-weight: 700;
}

.hint {
  margin-top: 10px;
  font-size: 13px;
  line-height: 1.7;
}

@media (max-width: 720px) {
  .two-col {
    grid-template-columns: 1fr;
  }
  .actions button {
    width: auto !important;
  }
}
</style>
