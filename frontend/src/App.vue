<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";

const route = useRoute();
const studyNav = ref<HTMLDetailsElement | null>(null);
const studyActive = computed(() => route.path === "/study" || route.path === "/daily-review");

function closeStudyNav() {
  if (studyNav.value) studyNav.value.open = false;
}

function onDocumentPointerDown(event: PointerEvent) {
  if (event.target instanceof Node && studyNav.value && !studyNav.value.contains(event.target)) {
    closeStudyNav();
  }
}

function onDocumentKeydown(event: KeyboardEvent) {
  if (event.key === "Escape" && studyNav.value?.open) {
    closeStudyNav();
    studyNav.value.querySelector("summary")?.focus();
  }
}

watch(() => route.fullPath, closeStudyNav);
onMounted(() => {
  document.addEventListener("pointerdown", onDocumentPointerDown);
  document.addEventListener("keydown", onDocumentKeydown);
});
onBeforeUnmount(() => {
  document.removeEventListener("pointerdown", onDocumentPointerDown);
  document.removeEventListener("keydown", onDocumentKeydown);
});
</script>

<template>
  <header class="topbar">
    <RouterLink class="brand" to="/">
      <svg class="brand-icon" viewBox="0 0 32 32" aria-hidden="true">
        <path class="brand-icon-shell" d="M16 3.5 27 9.8v12.4l-11 6.3-11-6.3V9.8L16 3.5Z" />
        <path class="brand-icon-glow" d="M10 20.5 14.2 15l4.2 3.2 4.8-7" />
        <path class="brand-icon-line" d="M9.2 21.2 14.2 15l4.2 3.2 5.4-8" />
        <circle class="brand-icon-dot" cx="23.8" cy="10.2" r="2.2" />
      </svg>
      <span>quantop</span>
    </RouterLink>
    <nav class="topnav">
      <RouterLink to="/">总览</RouterLink>
      <RouterLink to="/market">市场</RouterLink>
      <RouterLink to="/hot-rank">人气</RouterLink>
      <RouterLink to="/factors">因子</RouterLink>
      <RouterLink to="/us-sectors">美股板块</RouterLink>
      <RouterLink to="/us-concepts">美股概念</RouterLink>
      <RouterLink to="/qdii">QDII基金</RouterLink>
      <RouterLink to="/huawei">华为算力</RouterLink>
      <RouterLink to="/new-highs">新高选股</RouterLink>
      <RouterLink to="/sector-funds">板块资金</RouterLink>
      <RouterLink to="/video">视频制作</RouterLink>
      <RouterLink to="/backtest">回测</RouterLink>
      <details class="study-nav" :class="{ active: studyActive }" ref="studyNav">
        <summary>
          <span>学习复盘</span>
          <span class="study-nav-caret" aria-hidden="true">▾</span>
        </summary>
        <div class="study-nav-menu" aria-label="学习复盘子菜单">
          <RouterLink to="/study" @click="closeStudyNav">学习资料原文</RouterLink>
          <RouterLink to="/daily-review" @click="closeStudyNav">实战教学</RouterLink>
        </div>
      </details>
      <RouterLink to="/sync">同步</RouterLink>
      <RouterLink to="/scheduler">定时任务</RouterLink>
    </nav>
  </header>
  <main>
    <RouterView />
  </main>
  <nav class="tabbar">
    <RouterLink to="/"><span class="tab-ico">🏠</span><span>总览</span></RouterLink>
    <RouterLink to="/market"><span class="tab-ico">📈</span><span>市场</span></RouterLink>
    <RouterLink to="/hot-rank"><span class="tab-ico">🔥</span><span>人气</span></RouterLink>
    <RouterLink to="/video"><span class="tab-ico">🎬</span><span>视频</span></RouterLink>
  </nav>
</template>

<style scoped>
.study-nav {
  flex: 0 0 auto;
  position: relative;
}

.study-nav > summary {
  align-items: center;
  border-radius: 6px;
  color: #526173;
  cursor: pointer;
  display: flex;
  font-size: 13px;
  font-weight: 600;
  gap: 4px;
  line-height: 1;
  list-style: none;
  padding: 9px 10px 9px 12px;
  transition: background 160ms ease, color 160ms ease, box-shadow 160ms ease;
  user-select: none;
  white-space: nowrap;
}

.study-nav > summary::-webkit-details-marker {
  display: none;
}

.study-nav > summary:hover,
.study-nav[open] > summary {
  background: #ffffff;
  color: var(--text);
}

.study-nav.active > summary {
  background: #ffffff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
  color: var(--accent);
}

.study-nav > summary:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.study-nav-caret {
  font-size: 10px;
  line-height: 1;
  opacity: 0.7;
  transition: transform 160ms ease;
}

.study-nav[open] .study-nav-caret {
  transform: rotate(180deg);
}

.study-nav-menu {
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 10px;
  box-shadow: 0 14px 34px rgba(15, 23, 42, 0.14);
  display: flex;
  flex-direction: column;
  gap: 2px;
  left: 0;
  min-width: 148px;
  padding: 6px;
  position: absolute;
  top: calc(100% + 10px);
  z-index: 30;
}

.study-nav-menu a {
  border-radius: 6px;
  color: #526173;
  display: block;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.2;
  padding: 9px 12px;
  white-space: nowrap;
}

.study-nav-menu a:hover {
  background: #f3f6f9;
  color: var(--text);
}

.study-nav-menu a.router-link-active {
  background: #e9f5f3;
  box-shadow: none;
  color: var(--accent);
  font-weight: 700;
}

@media (max-width: 720px) {
  .study-nav-menu {
    left: 12px;
    min-width: 0;
    position: fixed;
    right: 12px;
    top: 66px;
  }
}
</style>
