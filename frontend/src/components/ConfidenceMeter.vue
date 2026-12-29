<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  value: number
  calibrated: boolean
  threshold: number
}>()

const percent = computed(() => Math.round(props.value * 100))
const low = computed(() => props.value < props.threshold)
const description = computed(
  () =>
    `Confianza ${percent.value} %, ${props.calibrated ? 'calibrada' : 'declarada por el modelo, sin calibrar'}` +
    (low.value ? '. Por debajo del umbral: necesita revisión.' : ''),
)
</script>

<template>
  <span class="meter" :class="{ 'meter--low': low }" :title="description">
    <span class="bar" aria-hidden="true"><span class="fill" :style="{ width: `${percent}%` }" /></span>
    <span class="value">{{ percent }} %</span>
    <span class="visually-hidden">{{ description }}</span>
    <span v-if="!calibrated" class="note" aria-hidden="true">sin calibrar</span>
  </span>
</template>

<style scoped>
.meter {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-size: 0.85rem;
  color: var(--ink-soft);
}

.bar {
  width: 72px;
  height: 4px;
  background: var(--track);
  border-radius: 3px;
  overflow: hidden;
}

.fill {
  display: block;
  height: 100%;
  background: var(--ink);
  transform-origin: left;
  animation: grow 0.9s cubic-bezier(0.22, 1, 0.36, 1) both;
}

.meter--low .fill {
  background: var(--medium);
}

.meter--low .value {
  color: var(--medium);
}

.value {
  font-variant-numeric: tabular-nums;
  color: var(--ink);
  font-weight: 600;
}

.note {
  color: inherit;
}
</style>
