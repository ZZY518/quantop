<template>
  <div class="page">
    <section class="section">
      <div class="section-head">
        <div>
          <h1>心法视频</h1>
          <p class="muted">
            写一段炒股感悟，生成手抄报风格的竖屏视频（1080×1920），内容会逐字浮现，结尾盖一枚印章。
          </p>
        </div>
        <button class="secondary" @click="reset">清空</button>
      </div>

      <div class="grid-editor">
        <label class="field">
          <span>标题</span>
          <input v-model.trim="title" placeholder="炒股心法 / 我的交易纪律" maxlength="20" />
        </label>
        <label class="field">
          <span>落款</span>
          <input v-model.trim="signature" placeholder="老张 / 一个散户的复盘" maxlength="16" />
        </label>
        <label class="field">
          <span>纸张</span>
          <select v-model="theme">
            <option value="paper">米黄纸</option>
            <option value="ink">墨黑</option>
            <option value="mint">青绿</option>
          </select>
        </label>
        <label class="field">
          <span>时长</span>
          <select v-model.number="seconds">
            <option :value="0">按字数自动</option>
            <option :value="15">15 秒</option>
            <option :value="25">25 秒</option>
            <option :value="40">40 秒</option>
          </select>
        </label>
      </div>

      <label class="field stacked">
        <span>正文（{{ body.length }} / 1200 字）</span>
        <textarea v-model="body" class="body-input" rows="10" maxlength="1200"
          placeholder="例如：&#10;买入靠耐心，持有靠信心，卖出靠决心。&#10;不追高，不满仓，不重仓单一标的。&#10;亏损时先离场，等信号再进场。"></textarea>
      </label>

      <div class="actions">
        <button @click="generate" :disabled="creating || body.trim().length < 5">
          {{ creating ? "提交中" : "生成心法视频" }}
        </button>
        <span class="muted" v-if="estimate">{{ estimate }}</span>
      </div>
      <p class="muted" v-if="message">{{ message }}</p>
      <p class="error" v-if="error">{{ error }}</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { apiPost } from "@/lib/api";

const title = ref("炒股心法");
const signature = ref("");
const theme = ref("paper");
const seconds = ref(0);
const body = ref("");
const creating = ref(false);
const message = ref("");
const error = ref("");

const estimate = computed(() => {
  const chars = body.value.trim().length;
  if (chars < 5) return "";
  const auto = Math.max(8, Math.min(75, Math.round(chars / 12) + 4));
  const final = seconds.value || auto;
  return `约 ${final} 秒 · ${chars} 字`;
});

async function generate() {
  const text = body.value.trim();
  if (text.length < 5) return;
  creating.value = true;
  error.value = "";
  message.value = "";
  try {
    const result = await apiPost<{ job_id: number; video_seconds: number }>("/video/text-job", {
      title: title.value,
      text,
      signature: signature.value,
      theme: theme.value,
      video_seconds: seconds.value || undefined,
    });
    message.value = `已提交任务 #${result.job_id}（约 ${result.video_seconds} 秒），到视频页下载。`;
  } catch (err) {
    error.value = err instanceof Error ? err.message : "提交失败";
  } finally {
    creating.value = false;
  }
}

function reset() {
  title.value = "炒股心法";
  signature.value = "";
  body.value = "";
  message.value = "";
  error.value = "";
}
</script>

<style scoped>
.grid-editor {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}

.field.stacked {
  align-items: stretch;
  flex-direction: column;
  gap: 6px;
}

.body-input {
  width: 100%;
  box-sizing: border-box;
  padding: 12px 14px;
  border: 1px solid #e4e9ef;
  border-radius: 10px;
  font-family: KaiTi, "STKaiti", "Microsoft YaHei", serif;
  font-size: 15px;
  line-height: 1.8;
  resize: vertical;
}

.section-head > button.secondary {
  justify-self: end;
  width: fit-content;
  white-space: nowrap;
}

@media (max-width: 560px) {
  .actions button {
    width: auto !important;
  }
}
</style>
