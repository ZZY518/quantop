<template>
  <div class="study-section-tabs" role="navigation" aria-label="学习复盘">
    <RouterLink to="/study" class="study-section-tab">
      <span class="study-section-tab-ico" aria-hidden="true">📚</span>
      <span>学习资料原文</span>
    </RouterLink>
    <RouterLink to="/daily-review" class="study-section-tab">
      <span class="study-section-tab-ico" aria-hidden="true">📒</span>
      <span>实战教学</span>
    </RouterLink>
  </div>
</template>

<style scoped>
.study-section-tabs {
  align-items: center;
  background: #ffffff;
  border: 1px solid #e4e9ef;
  border-radius: 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 10px;
  position: sticky;
  top: 68px;
  z-index: 9;
}

.study-section-tab {
  align-items: center;
  border-radius: 10px;
  color: #475467;
  display: inline-flex;
  font-size: 14px;
  font-weight: 600;
  gap: 6px;
  line-height: 1.2;
  padding: 9px 16px;
  text-decoration: none;
  transition: background 0.15s ease, color 0.15s ease;
  white-space: nowrap;
}

.study-section-tab:hover {
  background: #f2f5f9;
  color: #18202a;
}

.study-section-tab.router-link-active {
  background: #e9f5f3;
  color: #0f766e;
  font-weight: 700;
}

.study-section-tab-ico {
  font-size: 15px;
  line-height: 1;
}

@media (max-width: 720px) {
  .study-section-tabs {
    gap: 4px;
    padding: 6px;
    top: 66px;
  }

  .study-section-tab {
    font-size: 13px;
    padding: 8px 12px;
  }
}
</style>
