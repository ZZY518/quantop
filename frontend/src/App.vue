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
      <RouterLink to="/sector-funds">板块资金</RouterLink>
      <RouterLink to="/">总览</RouterLink>
      <RouterLink to="/market">市场</RouterLink>
      <RouterLink to="/hot-rank">人气</RouterLink>
      <RouterLink to="/factors">因子</RouterLink>
      <RouterLink to="/video">视频</RouterLink>
      <RouterLink to="/sync">同步</RouterLink>
    </nav>
  </header>
  <main>
    <RouterView />
  </main>
  <nav class="tabbar">
    <RouterLink to="/"><span class="tab-ico">🏠</span><span>总览</span></RouterLink>
    <RouterLink to="/market"><span class="tab-ico">📈</span><span>市场</span></RouterLink>
    <RouterLink to="/hot-rank"><span class="tab-ico">🔥</span><span>人气</span></RouterLink>
    <RouterLink to="/sector-funds"><span class="tab-ico">💰</span><span>板块</span></RouterLink>
    <RouterLink to="/video"><span class="tab-ico">🎬</span><span>视频</span></RouterLink>
  </nav>
</template>
