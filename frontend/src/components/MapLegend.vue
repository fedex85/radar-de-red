<script setup lang="ts">
import type { CapacityLevel } from '@/api/types'
import { formatInteger } from '@/format'
import { LEVELS } from '@/labels'

defineProps<{ counts: Record<CapacityLevel, number> }>()
</script>

<template>
  <div class="legend">
    <p class="title">Capacidad para nueva generación</p>
    <ul>
      <li v-for="item in LEVELS" :key="item.level">
        <span class="swatch" :class="`swatch--${item.level}`" aria-hidden="true" />
        <span class="label">{{ item.label }}</span>
        <span class="detail">{{ item.detail }}</span>
        <span class="count">{{ formatInteger(counts[item.level]) }}</span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.legend {
  background: rgb(248 250 251 / 0.94);
  border: 1px solid var(--rule);
  border-radius: 4px;
  padding: 0.55rem 0.75rem;
  font-size: 0.8rem;
}

.title {
  margin: 0 0 0.35rem;
  font-weight: 600;
}

ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.2rem;
}

li {
  display: grid;
  grid-template-columns: 1rem auto 1fr auto;
  align-items: center;
  gap: 0.45rem;
}

.detail {
  color: var(--ink-soft);
}

.count {
  font-variant-numeric: tabular-nums;
  font-weight: 600;
  text-align: right;
}

/* Misma codificación que el mapa: color y forma, para no depender solo del color. */
.swatch {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  justify-self: center;
}

.swatch--high {
  background: var(--high);
  border: 1px solid #fff;
}

.swatch--medium {
  background: var(--medium);
  border: 1px solid #fff;
}

.swatch--exhausted {
  border: 2.5px solid var(--exhausted);
  background: transparent;
}

.swatch--unknown {
  width: 8px;
  height: 8px;
  background: var(--unknown);
}
</style>
