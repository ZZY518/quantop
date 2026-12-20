<template>
  <div class="page study-page">
    <section class="study-hero">
      <div class="study-hero-copy">
        <span class="study-kicker">📚 学习资料 · 每日复盘</span>
        <h1>学习复盘</h1>
        <p>把截图转文字的学习资料按日期归档，一天一份复盘总结，随时回看原文和原图。</p>
        <p class="study-source">
          来源：<a :href="overview?.source_url || fallbackSource" target="_blank" rel="noreferrer">{{
            overview?.source_name || "学习资料专区"
          }}</a>
          · 原文、要点、截图都已保存到本地
        </p>
      </div>
      <div class="study-actions">
        <a class="study-btn ghost" :href="overview?.source_url || fallbackSource" target="_blank" rel="noreferrer">
          打开原站 ↗
        </a>
        <button class="study-btn primary" :disabled="syncing || loading" @click="sync">
          {{ syncing ? "同步中…" : "同步学习专区" }}
        </button>
      </div>
    </section>

    <section class="study-stats" aria-label="归档统计">
      <div>
        <span>已归档天数</span>
        <strong>{{ overview?.total_days ?? 0 }}<small>天</small></strong>
      </div>
      <div>
        <span>学习资料</span>
        <strong>{{ overview?.total_notes ?? 0 }}<small>篇</small></strong>
      </div>
      <div>
        <span>原始截图</span>
        <strong>{{ overview?.total_images ?? 0 }}<small>张</small></strong>
      </div>
      <div>
        <span>最近同步</span>
        <strong class="study-stat-time">{{ formatTime(overview?.last_synced_at) }}</strong>
      </div>
    </section>

    <p class="study-error" v-if="error" role="alert">{{ error }}</p>
    <p class="study-notice" v-if="notice" role="status">{{ notice }}</p>

    <div class="study-loading" v-if="loading && !overview">正在读取本地学习资料…</div>

    <div class="study-layout" v-else-if="overview && overview.days.length">
      <aside class="study-dates" aria-label="日期归档">
        <div class="study-side-head">
          <h2>日期归档</h2>
          <span>{{ overview.total_days }} 天</span>
        </div>
        <div class="study-date-list">
          <button
            v-for="day in overview.days"
            :key="day.date"
            type="button"
            class="study-date"
            :class="{ active: day.date === activeDate }"
            :aria-pressed="day.date === activeDate"
            @click="selectDay(day.date)"
          >
            <span class="study-date-day">{{ dayNumber(day.date) }}</span>
            <span class="study-date-meta">
              <strong>{{ monthLabel(day.date) }} · {{ weekday(day.date) }}</strong>
              <small>{{ day.note_count }} 篇 · {{ day.screenshot_count }} 张图</small>
            </span>
          </button>
        </div>
      </aside>

      <section class="study-main" v-if="activeDay" aria-live="polite">
        <header class="study-day-head">
          <div>
            <span class="study-eyebrow">{{ fullDate(activeDay.date) }}</span>
            <h2>当日复盘总结</h2>
          </div>
          <div class="study-tags">
            <span v-for="category in activeDay.categories" :key="category">{{ category }}</span>
            <span v-if="activeDay.categories.length === 0">未分类</span>
          </div>
        </header>

        <article class="study-card" v-for="(note, noteIndex) in activeDay.notes" :key="note.id">
          <header class="study-note-head">
            <span class="study-note-index">{{ String(noteIndex + 1).padStart(2, "0") }}</span>
            <div>
              <h3>{{ note.title }}</h3>
              <p>
                {{ note.word_count }} 字 · {{ note.images.length }} 张截图
                <template v-if="note.category"> · {{ note.category }}</template>
              </p>
            </div>
          </header>

          <div class="study-summary study-rich" v-if="note.summary_html" v-html="note.summary_html"></div>

          <div class="study-gallery-wrap" v-if="note.images.length">
            <div class="study-gallery-head">
              <strong>原始截图</strong>
              <small>点击看大图 · 共 {{ note.images.length }} 张</small>
            </div>
            <div class="study-gallery">
              <button
                v-for="(image, imageIndex) in note.images"
                :key="image.id"
                type="button"
                class="study-shot"
                :aria-label="`查看第 ${imageIndex + 1} 张原始截图`"
                @click="openLightbox(note, imageIndex)"
              >
                <img :src="image.url" :alt="image.alt" loading="lazy" />
                <span>{{ imageIndex + 1 }}</span>
              </button>
            </div>
          </div>

          <details class="study-original">
            <summary>
              <span>展开 OCR 校正全文</span>
              <small>原文转录 · 补充 · 待补 · {{ note.word_count }} 字</small>
            </summary>
            <div class="study-content study-rich" v-html="note.content_html"></div>
          </details>

          <footer class="study-note-foot">
            <a :href="note.source_url" target="_blank" rel="noreferrer">查看原站整理稿 ↗</a>
            <span>同步于 {{ formatTime(note.last_synced_at) }}</span>
          </footer>
        </article>
      </section>
    </div>

    <div class="study-empty" v-else>
      <strong>还没有学习资料</strong>
      <p>点一下同步，就会从学习专区把截图整理稿抓取进来，按资料日期生成每日复盘。</p>
      <button class="study-btn primary" :disabled="syncing || loading" @click="sync">
        {{ syncing ? "同步中…" : "同步学习专区" }}
      </button>
    </div>

    <Teleport to="body">
      <div
        class="study-lightbox"
        v-if="lightbox && lightboxImage"
        role="dialog"
        aria-modal="true"
        aria-label="查看原始截图"
        @click.self="closeLightbox"
      >
        <button type="button" class="study-lb-close" aria-label="关闭大图" @click="closeLightbox">×</button>
        <figure class="study-lb-figure">
          <img :src="lightboxImage.url" :alt="lightboxImage.alt" />
          <figcaption>
            {{ lightbox.note.title }}<br />
            {{ lightboxImage.alt }}
          </figcaption>
        </figure>
        <div class="study-lb-nav">
          <button
            v-if="lightbox.note.images.length > 1"
            type="button"
            class="study-lb-btn"
            aria-label="上一张截图"
            @click="stepLightbox(-1)"
          >
            ‹
          </button>
          <span>{{ lightbox.index + 1 }} / {{ lightbox.note.images.length }}</span>
          <button
            v-if="lightbox.note.images.length > 1"
            type="button"
            class="study-lb-btn"
            aria-label="下一张截图"
            @click="stepLightbox(1)"
          >
            ›
          </button>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import {
  studyOverview,
  syncStudy,
  type StudyDay,
  type StudyImage,
  type StudyNote,
  type StudyOverview,
} from "@/lib/api";

const fallbackSource = "http://1.12.208.7:8888/study/";

const overview = ref<StudyOverview | null>(null);
const loading = ref(true);
const syncing = ref(false);
const error = ref("");
const notice = ref("");
const activeDate = ref("");
const lightbox = ref<{ note: StudyNote; index: number } | null>(null);

const activeDay = computed<StudyDay | null>(() => {
  return overview.value?.days.find((day) => day.date === activeDate.value) ?? null;
});

const lightboxImage = computed<StudyImage | null>(() => {
  const state = lightbox.value;
  return state?.note.images[state.index] ?? null;
});

function selectDay(value: string) {
  activeDate.value = value;
}

function parseLocalDate(value: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, (month || 1) - 1, day || 1);
}

function weekday(value: string): string {
  return ["周日", "周一", "周二", "周三", "周四", "周五", "周六"][parseLocalDate(value).getDay()] ?? "";
}

function fullDate(value: string): string {
  const parsed = parseLocalDate(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return `${parsed.getFullYear()}年${parsed.getMonth() + 1}月${parsed.getDate()}日 · ${weekday(value)}`;
}

function dayNumber(value: string): string {
  return value.split("-")[2]?.replace(/^0/, "") || value;
}

function monthLabel(value: string): string {
  const [, month] = value.split("-");
  return `${Number(month || 1)}月`;
}

function formatTime(value: string | null | undefined): string {
  if (!value) return "-";
  const parsed = new Date(value.endsWith("Z") ? value : `${value}Z`);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function messageOf(caught: unknown): string {
  return caught instanceof Error ? caught.message : String(caught);
}

async function load(showSpinner = true) {
  if (showSpinner) loading.value = true;
  try {
    const data = await studyOverview();
    overview.value = data;
    if (!data.days.some((day) => day.date === activeDate.value)) {
      activeDate.value = data.days[0]?.date ?? "";
    }
    error.value = "";
  } catch (caught) {
    error.value = `读取学习资料失败：${messageOf(caught)}`;
  } finally {
    loading.value = false;
  }
}

async function sync() {
  if (syncing.value) return;
  syncing.value = true;
  error.value = "";
  notice.value = "";
  try {
    const result = await syncStudy();
    await load(false);
    const counts = `新增 ${result.added} 篇 · 更新 ${result.updated} 篇 · 未变 ${result.unchanged} 篇`;
    if (result.errors.length) {
      error.value = `有 ${result.errors.length} 篇同步失败：${result.errors.join("；")}`;
      notice.value = counts;
    } else if (result.added || result.updated) {
      notice.value = `同步完成：${counts}，下载 ${result.downloaded_images} 张截图。`;
    } else {
      notice.value = `已是最新：共 ${result.total_notes} 篇资料，分布在 ${result.total_days} 天。`;
    }
  } catch (caught) {
    error.value = `同步失败：${messageOf(caught)}`;
  } finally {
    syncing.value = false;
  }
}

function openLightbox(note: StudyNote, index: number) {
  lightbox.value = { note, index };
}

function closeLightbox() {
  lightbox.value = null;
}

function stepLightbox(delta: number) {
  const state = lightbox.value;
  if (!state) return;
  const total = state.note.images.length;
  if (!total) return;
  state.index = (state.index + delta + total) % total;
}

function onKeydown(event: KeyboardEvent) {
  if (!lightbox.value) return;
  if (event.key === "Escape") closeLightbox();
  else if (event.key === "ArrowLeft") stepLightbox(-1);
  else if (event.key === "ArrowRight") stepLightbox(1);
}

onMounted(() => {
  window.addEventListener("keydown", onKeydown);
  void load();
});

onBeforeUnmount(() => {
  window.removeEventListener("keydown", onKeydown);
});
</script>

<style scoped>
.study-page {
  gap: 16px;
}

.study-hero {
  align-items: flex-end;
  background: linear-gradient(135deg, #eefaf7 0%, #ffffff 56%, #f8fafc 100%);
  border: 1px solid #cfe6e2;
  border-radius: 16px;
  display: flex;
  gap: 20px;
  justify-content: space-between;
  padding: 24px 26px;
}

.study-kicker {
  color: #0f766e;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.study-hero h1 {
  font-size: 30px;
  letter-spacing: -0.02em;
  margin: 8px 0;
}

.study-hero-copy > p {
  color: #475467;
  line-height: 1.75;
  margin: 0;
}

.study-hero-copy .study-source {
  color: #667085;
  font-size: 13px;
  margin-top: 8px;
}

.study-source a {
  color: #0f766e;
  font-weight: 700;
}

.study-actions {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 8px;
}

.study-btn {
  align-items: center;
  border-radius: 9px;
  display: inline-flex;
  font-size: 13px;
  font-weight: 700;
  gap: 6px;
  height: 38px;
  justify-content: center;
  padding: 0 15px;
  white-space: nowrap;
}

.study-btn.ghost {
  background: #ffffff;
  border: 1px solid #cbdad8;
  color: #0f5f59;
}

.study-btn.ghost:hover {
  background: #f0fdfa;
  border-color: #8fcfc7;
}

.study-btn.primary {
  box-shadow: 0 4px 12px rgba(15, 118, 110, 0.18);
}

.study-stats {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.study-stats > div {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding: 14px 16px;
}

.study-stats span {
  color: var(--muted);
  font-size: 12px;
}

.study-stats strong {
  font-size: 24px;
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
}

.study-stats small {
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
  margin-left: 3px;
}

.study-stats .study-stat-time {
  font-size: 15px;
  line-height: 1.4;
  margin-top: 5px;
  word-break: break-word;
}

.study-error,
.study-notice {
  border-radius: 9px;
  font-size: 13px;
  line-height: 1.65;
  margin: 0;
  padding: 10px 14px;
  word-break: break-word;
}

.study-error {
  background: #fef3f2;
  border: 1px solid #fecdca;
  color: #b42318;
}

.study-notice {
  background: #ecfdf3;
  border: 1px solid #bbf7d0;
  color: #166534;
}

.study-layout {
  align-items: start;
  display: grid;
  gap: 16px;
  grid-template-columns: 236px minmax(0, 1fr);
}

.study-dates {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 14px;
  position: sticky;
  top: 72px;
}

.study-side-head {
  align-items: center;
  display: flex;
  gap: 8px;
  justify-content: space-between;
  margin-bottom: 10px;
  padding: 0 4px;
}

.study-side-head h2 {
  font-size: 14px;
  margin: 0;
}

.study-side-head span {
  color: var(--muted);
  font-size: 12px;
}

.study-date-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

button.study-date {
  align-items: center;
  background: #f8fafc;
  border: 1px solid transparent;
  border-radius: 10px;
  box-shadow: none;
  color: #18202a;
  display: flex;
  font-weight: 600;
  gap: 12px;
  height: auto;
  min-height: 66px;
  padding: 10px;
  text-align: left;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
  width: 100%;
}

button.study-date:hover:not(:disabled) {
  background: #effaf8;
  border-color: #b6e3dc;
  box-shadow: none;
  transform: none;
}

button.study-date.active {
  background: #0f766e;
  border-color: #0f766e;
  color: #ffffff;
}

button.study-date.active:hover:not(:disabled) {
  background: #0d6a63;
  color: #ffffff;
}

.study-date-day {
  align-items: center;
  background: #ffffff;
  border-radius: 10px;
  box-shadow: inset 0 0 0 1px #d5e9e6;
  color: #0f766e;
  display: flex;
  flex: 0 0 42px;
  font-size: 22px;
  font-variant-numeric: tabular-nums;
  font-weight: 800;
  height: 42px;
  justify-content: center;
  line-height: 1;
}

button.study-date.active .study-date-day {
  background: rgba(255, 255, 255, 0.16);
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.25);
  color: #ffffff;
}

.study-date-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.study-date-meta strong {
  font-size: 13px;
}

.study-date-meta small {
  color: var(--muted);
  font-size: 11px;
  font-weight: 500;
}

button.study-date.active .study-date-meta small {
  color: rgba(255, 255, 255, 0.8);
}

.study-main {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}

.study-day-head {
  align-items: flex-end;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: space-between;
  padding: 2px 2px 0;
}

.study-eyebrow {
  color: #0f766e;
  font-size: 13px;
  font-weight: 700;
}

.study-day-head h2 {
  font-size: 22px;
  margin: 4px 0 0;
}

.study-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.study-tags span {
  background: #e6f4f2;
  border-radius: 999px;
  color: #0f5f59;
  font-size: 12px;
  font-weight: 600;
  padding: 4px 10px;
}

.study-card {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
  min-width: 0;
  padding: 20px;
}

.study-note-head {
  align-items: flex-start;
  border-bottom: 1px solid #e8eef0;
  display: flex;
  gap: 12px;
  padding-bottom: 14px;
}

.study-note-index {
  background: #e6f4f2;
  border-radius: 7px;
  color: #0f766e;
  flex: 0 0 auto;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.03em;
  margin-top: 2px;
  padding: 4px 7px;
}

.study-note-head h3 {
  font-size: 20px;
  line-height: 1.45;
  margin: 0 0 5px;
}

.study-note-head p {
  color: var(--muted);
  font-size: 12px;
  margin: 0;
}

.study-summary {
  background: #f4fbf9;
  border: 1px solid #d4ece7;
  border-radius: 12px;
  color: #253447;
  font-size: 15px;
  line-height: 1.95;
  margin-top: 16px;
  padding: 16px 18px;
}

.study-rich :deep(p) {
  margin: 0 0 10px;
}

.study-rich :deep(p:last-child) {
  margin-bottom: 0;
}

.study-rich :deep(strong),
.study-rich :deep(b) {
  color: #0f3f3a;
  font-weight: 800;
}

.study-rich :deep(ol),
.study-rich :deep(ul) {
  margin: 0 0 10px;
  padding-left: 22px;
}

.study-rich :deep(li) {
  margin: 4px 0;
}

.study-rich :deep(li > p) {
  margin: 4px 0;
}

.study-rich :deep(h2) {
  border-left: 3px solid #0f766e;
  font-size: 16px;
  line-height: 1.4;
  margin: 18px 0 8px;
  padding-left: 9px;
}

.study-rich :deep(h2:first-child) {
  margin-top: 0;
}

.study-rich :deep(h3),
.study-rich :deep(h4) {
  font-size: 15px;
  margin: 14px 0 6px;
}

.study-rich :deep(code) {
  background: #eaf3f2;
  border-radius: 4px;
  font-family: Consolas, "Courier New", monospace;
  font-size: 0.9em;
  padding: 1px 5px;
}

.study-rich :deep(blockquote) {
  background: #f1f7f6;
  border-left: 3px solid #84c9bf;
  border-radius: 0 8px 8px 0;
  margin: 10px 0;
  padding: 8px 12px;
}

.study-rich :deep(a) {
  color: #0f766e;
  text-decoration: underline;
}

.study-rich :deep(table) {
  border-collapse: collapse;
  font-size: 13px;
  margin: 10px 0;
  width: 100%;
}

.study-rich :deep(th),
.study-rich :deep(td) {
  border: 1px solid #dbe7e6;
  padding: 6px 8px;
  text-align: left;
}

.study-gallery-wrap {
  margin-top: 16px;
}

.study-gallery-head {
  align-items: baseline;
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
}

.study-gallery-head strong {
  font-size: 13px;
}

.study-gallery-head small {
  color: var(--muted);
  font-size: 12px;
}

.study-gallery {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(auto-fill, minmax(112px, 1fr));
}

button.study-shot {
  background: #f1f5f9;
  border: 1px solid #dbe4e8;
  border-radius: 9px;
  box-shadow: none;
  display: block;
  height: auto;
  min-height: 0;
  overflow: hidden;
  padding: 0;
  position: relative;
  transition: border-color 0.15s, box-shadow 0.15s, transform 0.15s;
  width: 100%;
}

button.study-shot:hover:not(:disabled) {
  background: #f1f5f9;
  border-color: #6cc4b8;
  box-shadow: 0 6px 16px rgba(15, 118, 110, 0.15);
  transform: translateY(-1px);
}

.study-shot img {
  aspect-ratio: 110 / 190;
  display: block;
  object-fit: cover;
  object-position: top;
  width: 100%;
}

.study-shot span {
  align-items: center;
  background: rgba(15, 23, 42, 0.72);
  border-radius: 999px;
  color: #ffffff;
  display: inline-flex;
  font-size: 11px;
  font-weight: 700;
  height: 22px;
  justify-content: center;
  left: 6px;
  line-height: 1;
  min-width: 22px;
  padding: 0 6px;
  position: absolute;
  top: 6px;
}

.study-original {
  border-bottom: 1px solid #e8eef0;
  border-top: 1px solid #e8eef0;
  margin-top: 16px;
}

.study-original summary {
  align-items: center;
  color: #0f5f59;
  cursor: pointer;
  display: flex;
  font-size: 13px;
  font-weight: 700;
  gap: 10px;
  justify-content: space-between;
  list-style: none;
  padding: 12px 2px;
  user-select: none;
}

.study-original summary::-webkit-details-marker {
  display: none;
}

.study-original summary::before {
  color: #0f766e;
  content: "▸";
  flex: 0 0 auto;
  font-size: 13px;
  margin-right: 2px;
  transition: transform 0.15s;
}

.study-original[open] summary::before {
  transform: rotate(90deg);
}

.study-original summary span {
  flex: 1;
}

.study-original summary small {
  color: var(--muted);
  font-size: 12px;
  font-weight: 500;
  text-align: right;
}

.study-content {
  color: #2f3d4f;
  font-size: 14px;
  line-height: 1.9;
  padding: 4px 2px 16px;
}

.study-note-foot {
  align-items: center;
  color: var(--muted);
  display: flex;
  flex-wrap: wrap;
  font-size: 12px;
  gap: 8px;
  justify-content: space-between;
  margin-top: 14px;
}

.study-note-foot a {
  color: #0f766e;
  font-weight: 700;
}

.study-note-foot a:hover {
  text-decoration: underline;
}

.study-loading,
.study-empty {
  background: #ffffff;
  border: 1px dashed #cbd5e1;
  border-radius: 14px;
  color: var(--muted);
  padding: 40px 20px;
  text-align: center;
}

.study-empty {
  align-items: center;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.study-empty strong {
  color: #18202a;
  font-size: 18px;
}

.study-empty p {
  font-size: 13px;
  line-height: 1.7;
  margin: 0;
  max-width: 420px;
}

.study-lightbox {
  align-items: center;
  background: rgba(5, 15, 20, 0.9);
  backdrop-filter: blur(4px);
  display: flex;
  inset: 0;
  justify-content: center;
  padding: 54px 18px 74px;
  position: fixed;
  z-index: 1000;
}

.study-lb-close {
  align-items: center;
  background: rgba(255, 255, 255, 0.12);
  border-radius: 999px;
  color: #ffffff;
  display: flex;
  font-size: 24px;
  font-weight: 400;
  height: 40px;
  justify-content: center;
  line-height: 1;
  min-height: 40px;
  padding: 0;
  position: absolute;
  right: 16px;
  top: 14px;
  width: 40px;
}

.study-lb-close:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.24);
  box-shadow: none;
  transform: none;
}

.study-lb-figure {
  align-items: center;
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  max-height: 100%;
  max-width: min(92vw, 640px);
}

.study-lb-figure img {
  background: #ffffff;
  border-radius: 10px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.45);
  display: block;
  height: auto;
  max-height: calc(100vh - 180px);
  max-width: 100%;
  width: auto;
}

.study-lb-figure figcaption {
  color: #e2e8f0;
  font-size: 12px;
  line-height: 1.6;
  max-width: 100%;
  text-align: center;
  word-break: break-word;
}

.study-lb-nav {
  align-items: center;
  bottom: 18px;
  color: #e2e8f0;
  display: flex;
  font-size: 12px;
  gap: 14px;
  left: 50%;
  position: absolute;
  transform: translateX(-50%);
}

.study-lb-nav > span {
  font-variant-numeric: tabular-nums;
  min-width: 44px;
  text-align: center;
}

button.study-lb-btn {
  align-items: center;
  background: rgba(255, 255, 255, 0.14);
  border-radius: 999px;
  box-shadow: none;
  color: #ffffff;
  display: flex;
  font-size: 26px;
  font-weight: 400;
  height: 40px;
  justify-content: center;
  line-height: 1;
  min-height: 40px;
  padding: 0;
  width: 40px;
}

button.study-lb-btn:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.25);
  box-shadow: none;
  transform: none;
}

@media (max-width: 860px) {
  .study-hero {
    align-items: flex-start;
    flex-direction: column;
    padding: 20px;
  }

  .study-layout {
    grid-template-columns: 1fr;
  }

  .study-dates {
    padding: 12px;
    position: static;
  }

  .study-date-list {
    flex-direction: row;
    overflow-x: auto;
    padding-bottom: 4px;
  }

  button.study-date {
    flex: 0 0 auto;
    min-width: 186px;
    width: auto;
  }
}

@media (max-width: 640px) {
  .study-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .study-hero h1 {
    font-size: 26px;
  }

  .study-actions {
    width: 100%;
  }

  .study-actions .study-btn {
    flex: 1;
  }

  .study-card {
    padding: 16px 14px;
  }

  .study-note-head h3 {
    font-size: 18px;
  }

  .study-summary {
    font-size: 14px;
    padding: 13px 14px;
  }

  .study-gallery {
    gap: 8px;
    grid-template-columns: repeat(auto-fill, minmax(92px, 1fr));
  }

  .study-original summary {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .study-original summary small {
    flex-basis: 100%;
    padding-left: 18px;
    text-align: left;
  }
}
</style>
