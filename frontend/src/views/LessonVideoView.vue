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
            <label class="scene-chart">
              <input type="checkbox" :checked="scene.chart === 'macd'" @change="toggleChart(index)" />
              <span>MACD 示意图</span>
            </label>
            <div class="scene-ops">
              <button class="ghost" :disabled="index === 0" @click="move(index, -1)">↑</button>
              <button class="ghost" :disabled="index === scenes.length - 1" @click="move(index, 1)">↓</button>
              <button class="ghost danger" @click="removeScene(index)">删</button>
            </div>
          </div>
          <textarea v-model="scene.text" rows="3" placeholder="这一屏要讲的内容，建议 1～3 句，每句一行"></textarea>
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

type Scene = { title: string; text: string; chart: string };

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
    title: "MACD 到底是什么",
    text: "它是均线的差\n本质是「快慢两条均线之间的距离」\n距离拉大，趋势在加强",
    chart: "",
  },
  {
    title: "三根东西：DIF、DEA、柱子",
    text: "DIF 快线，反应最近的变化\nDEA 慢线，是 DIF 的平滑\n柱子是两者的差，代表动能",
    chart: "macd",
  },
  {
    title: "金叉：柱子由绿转红",
    text: "DIF 上穿 DEA\n说明短期动能开始强于中期\n这是最常见的买入参考信号",
    chart: "macd",
  },
  {
    title: "死叉：柱子由红转绿",
    text: "DIF 下穿 DEA\n动能转弱，往往先于价格走弱\n不是卖出命令，是提醒你降杠杆",
    chart: "macd",
  },
  {
    title: "零轴之上和之下",
    text: "零轴上方＝多头区间，金叉更可信\n零轴下方＝空头区间，金叉多为反弹\n位置比信号本身更重要",
    chart: "macd",
  },
  {
    title: "背离：最有价值的用法",
    text: "股价新高，MACD 没新高 → 顶背离\n股价新低，MACD 没新低 → 底背离\n背离出现时，趋势大概率要变",
    chart: "macd",
  },
  {
    title: "三个常见误区",
    text: "一、看到金叉就买，不看位置\n二、震荡市里频繁操作，来回被打\n三、把指标当预测，忘了它是滞后的",
    chart: "",
  },
  {
    title: "一句话总结",
    text: "MACD 不告诉你未来\n它只告诉你「现在是加速还是减速」\n用它管理节奏，别用它代替判断",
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
  scenes.value.push({ title: "", text: "", chart: "" });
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

function toggleChart(index: number) {
  const scene = scenes.value[index];
  scene.chart = scene.chart === "macd" ? "" : "macd";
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

.scene-chart {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #667085;
  font-size: 13px;
  white-space: nowrap;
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
