<script setup lang="ts">
import type { CapacityLevel } from '@/api/types'
import { formatInteger } from '@/format'
import { LEVELS } from '@/labels'

withDefaults(defineProps<{ counts: Record<CapacityLevel, number>; projects?: boolean }>(), {
  projects: false,
})
</script>

<template>
  <div class="legend">
    <p class="visually-hidden">Capacidad para nueva generación</p>
    <ul>
      <li v-for="item in LEVELS.filter((level) => level.level !== 'unknown' || counts.unknown > 0)" :key="item.level">
        <span class="swatch" :class="`swatch--${item.level}`" aria-hidden="true" />
        <span class="label">{{ item.label }}</span>
        <span class="detail">{{ item.detail }}</span>
        <span class="count">{{ formatInteger(counts[item.level]) }}</span>
      </li>
      <li v-if="projects" class="projects">
        <span class="swatch--project" aria-hidden="true" />
        <span class="label">Proyecto en tramitación</span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.legend {
  padding: 0.7rem 1.1rem;
  border-top: 1px solid var(--rule);
  background: var(--surface);
  font-size: 0.88rem;
}

ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem 1.6rem;
}

li {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
}

.projects {
  margin-left: auto;
}

.detail {
  color: var(--ink-soft);
}

.count {
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}

/* Misma codificación que el mapa: color y forma, para no depender solo del color. */
.swatch {
  flex: none;
  width: 11px;
  height: 11px;
  border-radius: 50%;
}

.swatch--high {
  background: var(--high);
}

.swatch--medium {
  background: var(--medium);
}

.swatch--exhausted {
  border: 2.5px solid var(--exhausted);
}

.swatch--unknown {
  width: 8px;
  height: 8px;
  background: var(--unknown);
}

.swatch--project {
  width: 8px;
  height: 8px;
  margin: 0 2px;
  transform: rotate(45deg);
  background: #fff;
}
</style>
