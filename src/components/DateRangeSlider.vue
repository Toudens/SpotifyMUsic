<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = defineProps<{ months: string[]; modelValue: [number, number] }>()
const emit = defineEmits<{ (event: 'update:modelValue', value: [number, number]): void; (event: 'commit'): void }>()
const draft = ref<[number, number]>([...props.modelValue])
watch(() => props.modelValue, value => { draft.value = [...value] }, { deep: true })
const start = computed(() => props.months[draft.value[0]] ?? '—')
const end = computed(() => props.months[draft.value[1]] ?? '—')

function update(index: 0 | 1, raw: string) {
  const value = Number(raw)
  const next: [number, number] = [...draft.value]
  next[index] = index === 0 ? Math.min(value, next[1]) : Math.max(value, next[0])
  draft.value = next
}
function commit() {
  emit('update:modelValue', [...draft.value])
  emit('commit')
}
</script>

<template>
  <div class="date-control">
    <div class="date-label"><span>{{ start }}</span><i /> <span>{{ end }}</span></div>
    <div class="dual-range">
      <input aria-label="开始月份" type="range" min="0" :max="Math.max(0, months.length - 1)" :value="draft[0]" @input="update(0, ($event.target as HTMLInputElement).value)" @change="commit">
      <input aria-label="结束月份" type="range" min="0" :max="Math.max(0, months.length - 1)" :value="draft[1]" @input="update(1, ($event.target as HTMLInputElement).value)" @change="commit">
    </div>
  </div>
</template>
