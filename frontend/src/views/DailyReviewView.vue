<template>
  <div class="page dr-page">
    <StudySectionTabs />
    <section class="dr-hero">
      <div class="dr-hero-copy">
        <span class="dr-kicker">📒 学习复盘 / 实战教学 · 模拟盘</span>
        <h1>实战教学</h1>
        <p>逻辑讲解、盘前盘中盘后总结转成原文；交割单、持仓、收益截图按当天顺序<strong>原图直出</strong>。</p>
        <p class="dr-hero-meta" v-if="overview">
          已归档 {{ overview.date_start }} ～ {{ overview.date_end }} · 共 {{ overview.total_days }} 天
        </p>
      </div>
      <div class="dr-legend">
        <span class="dr-legend-pill logic">文字 = 逻辑原文</span>
        <span class="dr-legend-pill image">图片 = 交割单 / 持仓 / 收益原图</span>
      </div>
    </section>

    <section class="dr-stats" aria-label="复盘统计" v-if="overview">
      <div>
        <span>已归档天数</span>
        <strong>{{ overview.total_days }}<small>天</small></strong>
      </div>
      <div>
        <span>逻辑原文</span>
        <strong>{{ overview.total_logic }}<small>条</small></strong>
      </div>
      <div>
        <span>直接贴图</span>
        <strong>{{ overview.total_image_only }}<small>张</small></strong>
      </div>
      <div>
        <span>源截图</span>
        <strong>{{ overview.total_images }}<small>张</small></strong>
      </div>
    </section>

    <p class="dr-error" v-if="error" role="alert">{{ error }}</p>

    <div class="dr-loading" v-if="loadingOverview && !overview">正在读取实战教学…</div>

    <div class="dr-layout" v-else-if="overview && overview.days.length">
      <aside class="dr-dates" aria-label="日期">
        <div class="dr-side-head">
          <h2>日期</h2>
          <span>{{ overview.total_days }} 天</span>
        </div>
        <div class="dr-date-list">
          <button
            v-for="item in overview.days"
            :key="item.date"
            type="button"
            class="dr-date"
            :class="{ active: item.date === selectedDate }"
            :aria-pressed="item.date === selectedDate"
            @click="selectDate(item.date)"
          >
            <span class="dr-date-day">{{ dayNumber(item.date) }}</span>
            <span class="dr-date-meta">
              <strong>{{ monthLabel(item.date) }} · {{ item.weekday }}</strong>
              <small>{{ item.image_count }} 图 · {{ item.logic_count }} 条原文</small>
            </span>
          </button>
        </div>
      </aside>

      <section class="dr-main" aria-live="polite">
        <div class="dr-loading dr-loading-day" v-if="loadingDay">正在加载当日复盘…</div>
        <template v-else-if="currentDay">
          <header class="dr-day-head">
            <div>
              <span class="dr-eyebrow">{{ fullDate(currentDay.date) }} · {{ currentDay.weekday }}</span>
              <h2>{{ currentDay.date }} 复盘</h2>
              <p class="dr-day-sub">
                源截图 {{ currentDay.image_count }} 张 · 逻辑原文 {{ currentDay.logic_count }} 条 ·
                直接贴图 {{ currentDay.image_only_count }} 张
              </p>
            </div>
            <div class="dr-day-order">按源文件修改时间从早到晚</div>
          </header>

          <article
            v-for="item in currentDay.items"
            :key="item.id"
            class="dr-item"
            :class="item.kind === 'logic' ? 'logic' : 'image'"
          >
            <header class="dr-item-head">
              <span class="dr-order">{{ pad(item.order_no) }}</span>
              <div class="dr-item-titlewrap">
                <template v-if="item.kind === 'logic'">
                  <div class="dr-item-meta">
                    <span class="dr-badge logic">逻辑原文</span>
                    <span class="dr-pub" v-if="item.published_time">{{ item.published_time }}</span>
                    <span class="dr-pub missing" v-else>发布时间未显示</span>
                    <span class="dr-pub-cat" v-if="item.category">{{ item.category }}</span>
                  </div>
                  <h3>{{ item.title }}</h3>
                </template>
                <template v-else>
                  <div class="dr-item-meta">
                    <span class="dr-badge image">{{ item.category || "原图" }}</span>
                    <span class="dr-times" v-if="item.images[0]?.times.length">
                      图中时间：{{ item.images[0].times.join(" / ") }}
                    </span>
                  </div>
                  <h3 class="dr-filename">{{ item.images[0]?.original_name }}</h3>
                </template>
              </div>
            </header>

            <template v-if="item.kind === 'logic'">
              <div class="dr-prose">
                <p v-for="(para, idx) in item.paragraphs" :key="idx">{{ para }}</p>
              </div>
              <p class="dr-note" v-for="(note, idx) in item.notes" :key="idx">注：{{ note }}</p>
              <details class="dr-sources" v-if="item.images.length">
                <summary>查看原文截图 · {{ item.images.length }} 张</summary>
                <div class="dr-thumbs">
                  <button
                    v-for="(img, idx) in item.images"
                    :key="img.id"
                    type="button"
                    class="dr-thumb"
                    :aria-label="`查看 ${img.original_name} 原图`"
                    @click="openLightbox(item.images, idx, item)"
                  >
                    <img :src="img.url" :alt="img.original_name" loading="lazy" />
                    <span>{{ img.order_no }}</span>
                  </button>
                </div>
              </details>
            </template>

            <template v-else>
              <button
                type="button"
                class="dr-shot"
                v-if="item.images[0]"
                :aria-label="`放大查看 ${item.images[0].original_name}`"
                @click="openLightbox(item.images, 0, item)"
              >
                <img :src="item.images[0].url" :alt="item.images[0].original_name" loading="lazy" />
              </button>
              <div class="dr-image-foot" v-if="item.images[0]">
                <span>图内时间：{{ item.images[0].times.join(" / ") || "未显示" }}</span>
                <span>源文件修改时间：{{ item.images[0].source_mtime || "-" }}</span>
                <a class="dr-open" :href="item.images[0].url" target="_blank" rel="noreferrer">单独打开原图 ↗</a>
              </div>
            </template>
          </article>
        </template>
      </section>
    </div>

    <div class="dr-loading" v-else-if="!loadingOverview">还没有实战教学数据。</div>

    <Teleport to="body">
      <div
        class="dr-lightbox"
        v-if="lightbox && lightboxImage"
        role="dialog"
        aria-modal="true"
        aria-label="查看原始截图"
        @click.self="closeLightbox"
      >
        <button type="button" class="dr-lb-close" aria-label="关闭大图" @click="closeLightbox">×</button>
        <figure class="dr-lb-figure">
          <a :href="lightboxImage.url" target="_blank" rel="noreferrer" title="点击新窗口打开原图">
            <img :src="lightboxImage.url" :alt="lightboxImage.original_name" />
          </a>
          <figcaption>
            <span class="dr-lb-title">{{ lightbox.caption }}</span>
            <span class="dr-lb-sub">{{ lightboxImage.original_name }} · 点击图片打开完整尺寸 ↗</span>
          </figcaption>
        </figure>
        <div class="dr-lb-nav">
          <button
            v-if="lightbox.images.length > 1"
            type="button"
            class="dr-lb-btn"
            aria-label="上一张截图"
            @click="stepLightbox(-1)"
          >
            ‹
          </button>
          <span>{{ lightbox.index + 1 }} / {{ lightbox.images.length }}</span>
          <button
            v-if="lightbox.images.length > 1"
            type="button"
            class="dr-lb-btn"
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
  dailyReview,
  dailyReviewOverview,
  type DailyReviewDay,
  type DailyReviewImage,
  type DailyReviewItem,
  type DailyReviewOverview,
} from "@/lib/api";
import StudySectionTabs from "@/components/StudySectionTabs.vue";

type LightboxState = {
  images: DailyReviewImage[];
  index: number;
  caption: string;
};

const overview = ref<DailyReviewOverview | null>(null);
const selectedDate = ref("");
const currentDay = ref<DailyReviewDay | null>(null);
const loadingOverview = ref(true);
const loadingDay = ref(false);
const error = ref("");
const lightbox = ref<LightboxState | null>(null);
let requestToken = 0;

const lightboxImage = computed<DailyReviewImage | null>(() => {
  const state = lightbox.value;
  return state?.images[state.index] ?? null;
});

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

function parseLocalDate(value: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, (month || 1) - 1, day || 1);
}

function fullDate(value: string): string {
  const parsed = parseLocalDate(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return `${parsed.getFullYear()}年${parsed.getMonth() + 1}月${parsed.getDate()}日`;
}

function dayNumber(value: string): string {
  return value.split("-")[2]?.replace(/^0/, "") || value;
}

function monthLabel(value: string): string {
  const [, month] = value.split("-");
  return `${Number(month || 1)}月`;
}

function messageOf(caught: unknown): string {
  return caught instanceof Error ? caught.message : String(caught);
}

async function loadOverview() {
  loadingOverview.value = true;
  error.value = "";
  try {
    const data = await dailyReviewOverview();
    overview.value = data;
    const latest = data.days[0]?.date ?? "";
    if (latest) await loadDay(latest);
  } catch (caught) {
    error.value = `读取实战教学失败：${messageOf(caught)}`;
  } finally {
    loadingOverview.value = false;
  }
}

async function loadDay(date: string) {
  const token = ++requestToken;
  selectedDate.value = date;
  currentDay.value = null;
  loadingDay.value = true;
  error.value = "";
  lightbox.value = null;
  try {
    const data = await dailyReview(date);
    if (token !== requestToken) return;
    currentDay.value = data;
  } catch (caught) {
    if (token !== requestToken) return;
    error.value = `读取 ${date} 复盘失败：${messageOf(caught)}`;
  } finally {
    if (token === requestToken) loadingDay.value = false;
  }
}

function selectDate(date: string) {
  if (!loadingDay.value && date === selectedDate.value && currentDay.value) return;
  void loadDay(date);
}

function openLightbox(images: DailyReviewImage[], index: number, item: DailyReviewItem) {
  if (!images[index]) return;
  const caption =
    item.kind === "logic"
      ? item.title || "原文截图"
      : `${item.category || "原图"} · ${images[index].original_name}`;
  lightbox.value = { images, index, caption };
}

function closeLightbox() {
  lightbox.value = null;
}

function stepLightbox(delta: number) {
  const state = lightbox.value;
  if (!state || state.images.length < 2) return;
  state.index = (state.index + delta + state.images.length) % state.images.length;
}

function onKeydown(event: KeyboardEvent) {
  if (!lightbox.value) return;
  if (event.key === "Escape") closeLightbox();
  else if (event.key === "ArrowLeft") stepLightbox(-1);
  else if (event.key === "ArrowRight") stepLightbox(1);
}

onMounted(() => {
  window.addEventListener("keydown", onKeydown);
  void loadOverview();
});

onBeforeUnmount(() => {
  window.removeEventListener("keydown", onKeydown);
});
</script>

<style scoped>
.dr-page {
  gap: 16px;
}

.dr-hero {
  align-items: flex-end;
  background: linear-gradient(135deg, #f8fafc 0%, #ffffff 52%, #fff7ed 100%);
  border: 1px solid #e2e8f0;
  border-radius: 16px;
  display: flex;
  gap: 20px;
  justify-content: space-between;
  padding: 24px 26px;
}

.dr-kicker {
  color: #b45309;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.dr-hero h1 {
  font-size: 30px;
  letter-spacing: -0.02em;
  margin: 8px 0;
}

.dr-hero-copy > p {
  color: #475467;
  line-height: 1.75;
  margin: 0;
}

.dr-hero-copy strong {
  color: #9a3412;
}

.dr-hero-copy .dr-hero-meta {
  color: #667085;
  font-size: 13px;
  margin-top: 8px;
}

.dr-legend {
  display: flex;
  flex: 0 0 auto;
  flex-direction: column;
  gap: 7px;
}

.dr-legend-pill {
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  padding: 6px 12px;
  white-space: nowrap;
}

.dr-legend-pill.logic {
  background: #e6f4f2;
  color: #0f5f59;
}

.dr-legend-pill.image {
  background: #ffedd5;
  color: #9a3412;
}

.dr-stats {
  display: grid;
  gap: 12px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.dr-stats > div {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding: 14px 16px;
}

.dr-stats span {
  color: var(--muted);
  font-size: 12px;
}

.dr-stats strong {
  font-size: 24px;
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
}

.dr-stats small {
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
  margin-left: 3px;
}

.dr-error {
  background: #fef3f2;
  border: 1px solid #fecdca;
  border-radius: 9px;
  color: #b42318;
  font-size: 13px;
  line-height: 1.65;
  margin: 0;
  padding: 10px 14px;
  word-break: break-word;
}

.dr-loading {
  background: #ffffff;
  border: 1px dashed #cbd5e1;
  border-radius: 14px;
  color: var(--muted);
  padding: 40px 20px;
  text-align: center;
}

.dr-loading-day {
  padding: 60px 20px;
}

.dr-layout {
  align-items: start;
  display: grid;
  gap: 16px;
  grid-template-columns: 224px minmax(0, 1fr);
}

.dr-layout > * {
  min-width: 0;
}

.dr-dates {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 14px;
  display: flex;
  flex-direction: column;
  max-height: calc(100vh - 96px);
  padding: 12px;
  position: sticky;
  top: 72px;
}

.dr-side-head {
  align-items: center;
  display: flex;
  gap: 8px;
  justify-content: space-between;
  margin-bottom: 8px;
  padding: 2px 4px;
}

.dr-side-head h2 {
  font-size: 14px;
  margin: 0;
}

.dr-side-head span {
  color: var(--muted);
  font-size: 12px;
}

.dr-date-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
  overflow-y: auto;
  padding-right: 2px;
  scrollbar-width: thin;
}

button.dr-date {
  align-items: center;
  background: #f8fafc;
  border: 1px solid transparent;
  border-radius: 10px;
  box-shadow: none;
  color: #18202a;
  display: flex;
  font-weight: 600;
  gap: 10px;
  height: auto;
  min-height: 56px;
  padding: 8px 9px;
  text-align: left;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
  width: 100%;
}

button.dr-date:hover:not(:disabled) {
  background: #effaf8;
  border-color: #b6e3dc;
  box-shadow: none;
  transform: none;
}

button.dr-date.active {
  background: #0f766e;
  border-color: #0f766e;
  color: #ffffff;
}

button.dr-date.active:hover:not(:disabled) {
  background: #0d6a63;
  color: #ffffff;
}

.dr-date-day {
  align-items: center;
  background: #ffffff;
  border-radius: 9px;
  box-shadow: inset 0 0 0 1px #d5e9e6;
  color: #0f766e;
  display: flex;
  flex: 0 0 36px;
  font-size: 19px;
  font-variant-numeric: tabular-nums;
  font-weight: 800;
  height: 36px;
  justify-content: center;
  line-height: 1;
}

button.dr-date.active .dr-date-day {
  background: rgba(255, 255, 255, 0.17);
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.25);
  color: #ffffff;
}

.dr-date-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.dr-date-meta strong {
  font-size: 13px;
}

.dr-date-meta small {
  color: var(--muted);
  font-size: 11px;
  font-weight: 500;
}

button.dr-date.active .dr-date-meta small {
  color: rgba(255, 255, 255, 0.8);
}

.dr-main {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}

.dr-day-head {
  align-items: flex-end;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: space-between;
  padding: 2px 2px 0;
}

.dr-eyebrow {
  color: #b45309;
  font-size: 13px;
  font-weight: 700;
}

.dr-day-head h2 {
  font-size: 24px;
  margin: 4px 0;
}

.dr-day-sub {
  color: var(--muted);
  font-size: 12px;
  margin: 0;
}

.dr-day-order {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 999px;
  color: var(--muted);
  font-size: 12px;
  padding: 5px 10px;
  white-space: nowrap;
}

.dr-item {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
  min-width: 0;
  padding: 18px 20px;
}

.dr-item.logic {
  border-left: 4px solid #0f766e;
}

.dr-item.image {
  border-left: 4px solid #ea580c;
  padding-bottom: 14px;
}

.dr-item-head {
  align-items: flex-start;
  display: flex;
  gap: 12px;
}

.dr-order {
  align-items: center;
  background: #f1f5f9;
  border-radius: 8px;
  color: #475467;
  display: inline-flex;
  flex: 0 0 auto;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  font-weight: 800;
  justify-content: center;
  line-height: 1;
  margin-top: 1px;
  min-width: 34px;
  padding: 9px 6px;
}

.dr-item.logic .dr-order {
  background: #e6f4f2;
  color: #0f766e;
}

.dr-item.image .dr-order {
  background: #ffedd5;
  color: #9a3412;
}

.dr-item-titlewrap {
  flex: 1;
  min-width: 0;
}

.dr-item-meta {
  align-items: center;
  display: flex;
  flex-wrap: wrap;
  gap: 7px 9px;
  margin-bottom: 6px;
}

.dr-badge {
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
  line-height: 1.55;
  padding: 2px 9px;
}

.dr-badge.logic {
  background: #e6f4f2;
  color: #0f5f59;
}

.dr-badge.image {
  background: #ffedd5;
  color: #9a3412;
}

.dr-pub {
  color: #0f766e;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  font-weight: 700;
}

.dr-pub.missing {
  color: #667085;
  font-weight: 600;
}

.dr-pub-cat,
.dr-times {
  color: #667085;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.dr-item h3 {
  font-size: 19px;
  letter-spacing: -0.01em;
  line-height: 1.5;
  margin: 0;
}

.dr-item h3.dr-filename {
  color: #344054;
  font-family: Consolas, "Courier New", monospace;
  font-size: 15px;
  font-weight: 700;
}

.dr-prose {
  border-top: 1px solid #edf1f3;
  color: #253447;
  font-size: 15px;
  line-height: 1.95;
  margin-top: 14px;
  padding-top: 14px;
}

.dr-prose p {
  margin: 0 0 12px;
}

.dr-prose p:last-child {
  margin-bottom: 0;
}

.dr-note {
  background: #f8fafc;
  border-left: 3px solid #cbd5e1;
  border-radius: 0 6px 6px 0;
  color: #667085;
  font-size: 12px;
  line-height: 1.7;
  margin: 12px 0 0;
  padding: 8px 11px;
}

.dr-sources {
  border-top: 1px dashed #e2e8f0;
  margin-top: 14px;
  padding-top: 10px;
}

.dr-sources summary {
  color: #0f766e;
  cursor: pointer;
  font-size: 13px;
  font-weight: 700;
  user-select: none;
}

.dr-thumbs {
  display: grid;
  gap: 8px;
  grid-template-columns: repeat(auto-fill, minmax(88px, 1fr));
  margin-top: 10px;
}

button.dr-thumb {
  background: #f8fafc;
  border: 1px solid #dbe4e8;
  border-radius: 8px;
  box-shadow: none;
  display: block;
  height: auto;
  min-height: 0;
  overflow: hidden;
  padding: 0;
  position: relative;
  width: 100%;
}

button.dr-thumb:hover:not(:disabled) {
  border-color: #6cc4b8;
  box-shadow: 0 5px 14px rgba(15, 118, 110, 0.15);
  transform: none;
}

.dr-thumb img {
  aspect-ratio: 110 / 190;
  display: block;
  object-fit: cover;
  object-position: top;
  width: 100%;
}

.dr-thumb span {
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
  min-width: 22px;
  padding: 0 6px;
  position: absolute;
  top: 6px;
}

button.dr-shot {
  align-items: center;
  background: #f8fafc;
  border: 1px solid #dbe4e8;
  border-radius: 10px;
  box-shadow: none;
  cursor: zoom-in;
  display: flex;
  height: auto;
  justify-content: center;
  margin-top: 12px;
  overflow: hidden;
  padding: 0;
  width: 100%;
}

button.dr-shot:hover:not(:disabled) {
  background: #f8fafc;
  border-color: #f0a86c;
  box-shadow: 0 6px 18px rgba(154, 52, 18, 0.12);
  transform: none;
}

.dr-shot img {
  background: #ffffff;
  display: block;
  height: auto;
  max-height: 82vh;
  max-width: 100%;
  object-fit: contain;
  width: auto;
}

.dr-image-foot {
  align-items: center;
  color: var(--muted);
  display: flex;
  flex-wrap: wrap;
  font-size: 12px;
  gap: 4px 14px;
  line-height: 1.6;
  margin-top: 9px;
}

.dr-image-foot .dr-open {
  color: #9a3412;
  font-weight: 700;
  margin-left: auto;
  white-space: nowrap;
}

.dr-image-foot .dr-open:hover {
  text-decoration: underline;
}

.dr-lightbox {
  align-items: center;
  background: rgba(5, 15, 20, 0.91);
  backdrop-filter: blur(4px);
  display: flex;
  inset: 0;
  justify-content: center;
  padding: 54px 18px 74px;
  position: fixed;
  z-index: 1000;
}

.dr-lb-close {
  align-items: center;
  background: rgba(255, 255, 255, 0.13);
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

.dr-lb-close:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.25);
  box-shadow: none;
  transform: none;
}

.dr-lb-figure {
  align-items: center;
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  max-height: 100%;
  max-width: min(94vw, 1280px);
}

.dr-lb-figure img {
  background: #ffffff;
  border-radius: 8px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.45);
  display: block;
  height: auto;
  max-height: calc(100vh - 190px);
  max-width: 100%;
  object-fit: contain;
  width: auto;
}

.dr-lb-figure figcaption {
  color: #e2e8f0;
  display: flex;
  flex-direction: column;
  font-size: 12px;
  gap: 2px;
  line-height: 1.6;
  max-width: 100%;
  text-align: center;
  word-break: break-word;
}

.dr-lb-figure .dr-lb-title {
  font-size: 13px;
  font-weight: 700;
}

.dr-lb-figure .dr-lb-sub {
  color: #94a3b8;
  font-size: 11px;
}

.dr-lb-nav {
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

.dr-lb-nav > span {
  font-variant-numeric: tabular-nums;
  min-width: 44px;
  text-align: center;
}

button.dr-lb-btn {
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

button.dr-lb-btn:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.25);
  box-shadow: none;
  transform: none;
}

@media (max-width: 860px) {
  .dr-hero {
    align-items: flex-start;
    flex-direction: column;
    padding: 20px;
  }

  .dr-legend {
    flex-direction: row;
    flex-wrap: wrap;
  }

  .dr-layout {
    grid-template-columns: minmax(0, 1fr);
  }

  .dr-dates {
    max-height: none;
    padding: 11px;
    position: static;
  }

  .dr-date-list {
    flex-direction: row;
    overflow-x: auto;
    overflow-y: hidden;
    padding-bottom: 4px;
  }

  button.dr-date {
    flex: 0 0 auto;
    min-width: 178px;
    width: auto;
  }
}

@media (max-width: 640px) {
  .dr-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .dr-hero h1 {
    font-size: 26px;
  }

  .dr-day-head h2 {
    font-size: 21px;
  }

  .dr-day-order {
    white-space: normal;
  }

  .dr-item {
    padding: 14px 14px 13px;
  }

  .dr-item-head {
    gap: 9px;
  }

  .dr-item h3 {
    font-size: 18px;
  }

  .dr-prose {
    font-size: 15px;
    line-height: 1.9;
    margin-top: 12px;
    padding-top: 12px;
  }

  .dr-thumbs {
    grid-template-columns: repeat(auto-fill, minmax(78px, 1fr));
  }

  .dr-shot {
    margin-left: -4px;
    margin-right: -4px;
    width: calc(100% + 8px);
  }

  .dr-image-foot .dr-open {
    margin-left: 0;
  }
}
</style>
