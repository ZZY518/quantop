<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>教学视频</h1>
          <p class="muted">
            把讲解拆成几段，每段一屏大字，适合 1～2 分钟的抖音知识视频。当前 {{ scenes.length }} 段 · 约
            {{ estimate }} 秒。
          </p>
        </div>
        <button class="secondary" @click="loadTemplate">载入 MACD 模板</button>
      </div>

      <div class="grid-editor">
        <label class="field">
          <span>课程标题</span>
          <input v-model.trim="title" maxlength="24" placeholder="3 分钟搞懂 MACD" />
        </label>
        <label class="field">
          <span>副标题</span>
          <input v-model.trim="subtitle" maxlength="30" placeholder="第 1 课 · 指标入门" />
        </label>
        <label class="field">
          <span>配乐</span>
          <select v-model="music">
            <option value="">不加</option>
            <option value="auto">随机</option>
            <option v-for="track in tracks" :key="track" :value="track">{{ track }}</option>
          </select>
        </label>
      </div>

      <div class="scenes">
        <div v-for="(scene, index) in scenes" :key="index" class="scene-card">
          <div class="scene-head">
            <span class="scene-no">{{ String(index + 1).padStart(2, "0") }}</span>
            <input v-model.trim="scene.title" class="scene-title" placeholder="这一段的标题" maxlength="24" />
            <select v-model="scene.chart" class="scene-chart-select">
              <option value="">无配图</option>
              <option value="kline">K线 + MACD</option>
              <option value="macd">MACD 示意</option>
            </select>
            <select v-if="scene.chart === 'kline'" v-model="scene.mark" class="scene-chart-select">
              <option value="">无标注</option>
              <option value="golden">标注金叉</option>
              <option value="death">标注死叉</option>
              <option value="divergence">标注背离</option>
            </select>
            <div class="scene-ops">
              <button class="ghost" :disabled="index === 0" @click="move(index, -1)">↑</button>
              <button class="ghost" :disabled="index === scenes.length - 1" @click="move(index, 1)">↓</button>
              <button class="ghost danger" @click="removeScene(index)">删</button>
            </div>
          </div>
          <textarea v-model="scene.text" rows="4" placeholder="这一屏要讲的内容，建议 2～4 句，每句一行"></textarea>
          <input v-model.trim="scene.points" class="scene-points" maxlength="60" placeholder="本段要点（会单独高亮显示，可留空）" />
        </div>
      </div>

      <div class="actions">
        <button class="secondary" @click="addScene">+ 加一段</button>
        <button @click="generate" :disabled="creating || scenes.length === 0">
          {{ creating ? "提交中" : `生成教学视频（${scenes.length} 段）` }}
        </button>
        <span class="muted" v-if="estimate">约 {{ estimate }} 秒</span>
      </div>
      <p class="muted" v-if="message">{{ message }}</p>
      <p class="error" v-if="error">{{ error }}</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { apiGet, apiPost } from "@/lib/api";

type Scene = { title: string; text: string; chart: string; points?: string; tone?: string; mark?: string };

const title = ref("3 分钟搞懂 MACD");
const subtitle = ref("第 1 课 · 指标入门");
const music = ref("");
const tracks = ref<string[]>([]);
const scenes = ref<Scene[]>([]);
const creating = ref(false);
const message = ref("");
const error = ref("");

const estimate = computed(() => Math.max(10, scenes.value.length * 9));

const MACD_TEMPLATE: Scene[] = [
  {
    title: "先看懂这张图",
    text: "上面是 K 线：红涨绿跌，一根代表一天\n中间的线是 5 日和 20 日均线\n下面那排柱子，就是 MACD 指标",
    points: "先认图，再学信号",
    chart: "kline",
  },
  {
    title: "MACD 到底在算什么",
    text: "DIF = 12 日均线 − 26 日均线\n两条均线离得越远，DIF 的绝对值越大\n柱子 = (DIF − DEA) × 2，看的是变化速度",
    points: "MACD 量的是「距离」，不是价格",
    chart: "kline",
  },
  {
    title: "金叉：白线上穿金线",
    text: "看副图：白线(DIF) 从下往上穿过金线(DEA)\n同时柱子由绿翻红，说明短期在加速\n这时图上的价格往往刚好开始反弹",
    points: "金叉是「开始加速」，不是「马上大涨」",
    chart: "kline",
    mark: "golden",
  },
  {
    title: "死叉：白线下穿金线",
    text: "白线从上往下穿过金线，柱子由红翻绿\n注意：此时价格经常还在涨\n所以死叉是「减速提醒」，不是立刻看空",
    points: "死叉先减仓，别一把梭",
    chart: "kline",
    mark: "death",
  },
  {
    title: "零轴：决定信号可信度",
    text: "零轴上方＝多头区间，这里的金叉更靠谱\n零轴下方＝空头区间，金叉多是反弹\n同一个金叉，位置不同，结果完全不同",
    points: "先看位置，再看金叉死叉",
    chart: "kline",
  },
  {
    title: "背离：价格和指标打架",
    text: "价格创新高，MACD 的高点却比上次低 → 顶背离\n说明上涨在「用更大力气换更少涨幅」\n反过来，价格新低而指标抬高，就是底背离",
    points: "背离是预警，不是立即反转",
    chart: "kline",
    mark: "divergence",
  },
  {
    title: "优点：它擅长什么",
    text: "把趋势和动能合成一个数字，一眼可读\n均线平滑后噪音少，能过滤日常波动\n信号客观，可以复盘、可以回测",
    points: "适合看趋势节奏，不适合抢短",
    tone: "pros",
    chart: "",
  },
  {
    title: "缺点：它不擅长什么",
    text: "天生滞后，等信号出现时价格已经走了一段\n横盘震荡时金叉死叉频繁，来回打脸\n默认 12/26/9 参数，并不适合所有品种",
    points: "别用它在横盘里做短线",
    tone: "cons",
    chart: "",
  },
  {
    title: "怎么用：四步流程",
    text: "第一步 看位置：零轴上下，决定多空背景\n第二步 看信号：金叉死叉，加上柱子方向\n第三步 找背离：价格新高而指标不新高要警惕\n第四步 配仓位：信号决定加不加，不决定满仓",
    points: "位置定方向，信号定节奏，仓位定风险",
    chart: "",
  },
  {
    title: "三个误区与一句话总结",
    text: "误区一 见金叉就买，完全不看零轴位置\n误区二 在震荡市里频繁操作，来回被打\n误区三 把滞后指标当成预测未来的工具\n记住：它不是水晶球，只是速度表",
    points: "顺势跟随，逆势收敛仓位",
    chart: "",
  },
];

function loadTemplate() {
  title.value = "3 分钟搞懂 MACD";
  subtitle.value = "第 1 课 · 指标入门";
  scenes.value = MACD_TEMPLATE.map((scene) => ({ ...scene }));
  message.value = "已载入 MACD 模板";
}

function addScene() {
  scenes.value.push({ title: "", text: "", chart: "", points: "" });
}

function removeScene(index: number) {
  scenes.value.splice(index, 1);
}

function move(index: number, delta: number) {
  const target = index + delta;
  if (target < 0 || target >= scenes.value.length) return;
  const [item] = scenes.value.splice(index, 1);
  scenes.value.splice(target, 0, item);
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
    const payload = {
      title: title.value,
      subtitle: subtitle.value,
      music: music.value,
      scenes: scenes.value.filter((scene) => scene.title || scene.text),
    };
    const result = await apiPost<{ job_id: number; scenes: number; video_seconds: number }>(
      "/video/lesson-job",
      payload,
    );
    message.value = `已提交任务 #${result.job_id}（${result.scenes} 段 / 约 ${result.video_seconds} 秒），到「已生成视频」下载。`;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "提交失败";
  } finally {
    creating.value = false;
  }
}

onMounted(() => {
  loadMusic();
  loadTemplate();
});
</script>

<style scoped>
.grid-editor {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}

.scenes {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.scene-card {
  border: 1px solid #e4e9ef;
  border-radius: 12px;
  padding: 10px 12px;
  background: #fff;
}

.scene-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}

.scene-no {
  color: #98a2b3;
  font-weight: 700;
  font-size: 13px;
}

.scene-title {
  flex: 1;
  min-width: 0;
  border: 1px solid #e4e9ef;
  border-radius: 8px;
  padding: 7px 10px;
  font-weight: 600;
}

.scene-chart-select {
  border: 1px solid #e4e9ef;
  border-radius: 8px;
  padding: 6px 8px;
  font-size: 13px;
  color: #475467;
  background: #fff;
}

.scene-ops {
  display: flex;
  gap: 4px;
}

.ghost {
  background: #f2f4f7;
  color: #475467;
  border: none;
  border-radius: 8px;
  width: 32px;
  height: 30px;
  cursor: pointer;
  font-size: 13px;
}

.ghost.danger {
  color: #b42318;
}

.ghost:disabled {
  opacity: 0.4;
  cursor: default;
}

.scene-card textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid #e4e9ef;
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 14px;
  line-height: 1.7;
  resize: vertical;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 14px;
}

@media (max-width: 640px) {
  .scene-head {
    flex-wrap: wrap;
  }
  .actions button {
    width: auto !important;
  }
}
</style>
