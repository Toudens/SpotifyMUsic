<script setup lang="ts">
import AppSidebar from '@/components/AppSidebar.vue'
</script>

<template>
  <div class="analysis-shell">
    <AppSidebar />
    <main class="analysis-main"><RouterView /></main>
  </div>
</template>

