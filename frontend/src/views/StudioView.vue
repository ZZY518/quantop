<template>
  <div class="studio page">
    <div class="studio-bar">
      <div class="studio-tabs">
        <RouterLink v-for="tab in tabs" :key="tab.path" :to="tab.path" class="studio-tab">
          <span class="studio-tab-ico">{{ tab.icon }}</span>
          <span>{{ tab.label }}</span>
        </RouterLink>
      </div>
      <div class="studio-links">
        <RouterLink class="studio-jobs" to="/video/library">已生成视频</RouterLink>
        <RouterLink class="studio-jobs" to="/video/jobs">任务记录</RouterLink>
      </div>
    </div>
    <RouterView />
  </div>
</template>

<script setup lang="ts">
const tabs = [
  { path: "/video/rank", label: "榜单视频", icon: "🏆" },
  { path: "/video/text", label: "心法视频", icon: "✍️" },
  { path: "/video/inst", label: "机构动向", icon: "🏦" },
  { path: "/video/lesson", label: "教学视频", icon: "🎓" },
  { path: "/video/lesson?style=cartoon", label: "卡通教学", icon: "🎨" },
  { path: "/video/stock", label: "个股视频", icon: "📈" },
];
</script>

<style scoped>
.studio {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.studio-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 10px;
  background: #fff;
  border: 1px solid #e4e9ef;
  border-radius: 14px;
  position: sticky;
  top: 8px;
  z-index: 20;
}

.studio-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.studio-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 9px 16px;
  border-radius: 10px;
  color: #475467;
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
  transition: background 0.15s ease, color 0.15s ease;
}

.studio-tab:hover {
  background: #f2f5f9;
}

.studio-tab.router-link-active {
  background: #eef2ff;
  color: #4338ca;
}

.studio-tab-ico {
  font-size: 15px;
}

.studio-links {
  display: flex;
  align-items: center;
  gap: 14px;
  white-space: nowrap;
}

.studio-jobs {
  font-size: 13px;
  color: #667085;
  text-decoration: none;
  white-space: nowrap;
}

.studio-jobs:hover,
.studio-jobs.router-link-active {
  color: #4338ca;
}

@media (max-width: 720px) {
  .studio-bar {
    flex-direction: column;
    align-items: stretch;
    position: static;
  }

  .studio-tabs {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .studio-tab {
    justify-content: center;
    padding: 10px 8px;
    background: #f7f9fc;
  }

  .studio-links {
  display: flex;
  align-items: center;
  gap: 14px;
  white-space: nowrap;
}

.studio-jobs {
    text-align: right;
  }
}
</style>
