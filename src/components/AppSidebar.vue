<script setup lang="ts">
const items = [
  { to: '/markets', number: '01', label: '全球市场', sub: 'Market ecology' },
  { to: '/synchronization', number: '02', label: '同步关系', sub: 'Synchronization' },
  { to: '/diffusion', number: '03', label: '传播扩散', sub: 'Diffusion' },
  { to: '/homogenization', number: '04', label: '同质化', sub: 'Homogenization' },
]
</script>

<template>
  <aside class="sidebar">
    <div class="sidebar-inner">
      <div class="brand">
        <span class="brand-mark">♪</span>
        <div><strong>SPOTIFY<br>ATLAS</strong></div>
      </div>
      <nav aria-label="主导航">
        <RouterLink v-for="item in items" :key="item.to" :to="item.to" class="nav-item">
          <span>{{ item.number }}</span><div>{{ item.label }}</div>
        </RouterLink>
      </nav>
      <div class="sidebar-note"><span class="status-dot" />FULL DATASET</div>
    </div>
  </aside>
</template>
