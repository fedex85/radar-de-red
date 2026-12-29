<script setup lang="ts">
import { computed } from 'vue'

import type { Stats } from '@/api/types'
import { formatInteger, formatPercent } from '@/format'

const props = defineProps<{ stats: Stats }>()

const share = (part: number, total: number): number | null => (total > 0 ? (part / total) * 100 : null)

// Sin "MW disponibles en total": sumar puntos no tiene sentido físico, comparten limitaciones.
// La barra acompaña solo a las lecturas que son parte de un total.
const readings = computed(() => {
  const s = props.stats
  return [
    {
      value: formatInteger(s.substations_with_capacity),
      label: `de ${formatInteger(s.substations)} subestaciones admiten nueva generación`,
      tone: 'high',
      share: share(s.substations_with_capacity, s.substations),
    },
    {
      value: formatPercent(s.nodes_exhausted, s.nodes),
      label: `de los ${formatInteger(s.nodes)} puntos de conexión, sin capacidad`,
      tone: 'exhausted',
      share: share(s.nodes_exhausted, s.nodes),
    },
    {
      value: formatInteger(s.bulletins_last_30_days),
      label: `${s.bulletins_last_30_days === 1 ? 'publicación' : 'publicaciones'} de energía en 30 días`,
      tone: 'plain',
      share: null,
    },
    {
      value: formatInteger(s.pending_review),
      label: `${s.pending_review === 1 ? 'clasificación' : 'clasificaciones'} por revisar, de ${formatInteger(s.classified)}`,
      tone: 'medium',
      share: share(s.pending_review, s.classified),
    },
  ]
})
</script>

<template>
  <dl class="readings">
    <div v-for="(reading, index) in readings" :key="index" class="reading" :class="`reading--${reading.tone}`">
      <dt>{{ reading.label }}</dt>
      <dd>{{ reading.value }}</dd>
      <span v-if="reading.share !== null" class="track" aria-hidden="true">
        <span class="fill" :style="{ width: `${reading.share}%` }" />
      </span>
    </div>
  </dl>
</template>

<style scoped>
.readings {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 1px;
  margin: 0;
  background: var(--rule);
  border: 1px solid var(--rule);
  border-radius: 4px;
  overflow: hidden;
}

.reading {
  --tone: var(--ink);
  --tone-text: var(--tone);
  display: grid;
  grid-template-rows: auto 1fr auto;
  gap: 0.5rem;
  padding: 1.1rem 1.35rem 1.25rem;
  background: var(--surface);
}

.reading--high {
  --tone: var(--high);
}

.reading--exhausted {
  --tone: var(--exhausted);
  --tone-text: var(--exhausted-text);
}

.reading--medium {
  --tone: var(--medium);
}

dd {
  grid-row: 1;
  margin: 0;
  font-family: var(--font-display);
  font-weight: 600;
  font-size: 3rem;
  line-height: 0.95;
  font-variant-numeric: tabular-nums;
  color: var(--tone-text);
}

dt {
  grid-row: 2;
  line-height: 1.35;
  color: var(--ink-soft);
}

.track {
  grid-row: 3;
  height: 5px;
  border-radius: 3px;
  background: var(--track);
  overflow: hidden;
}

.fill {
  display: block;
  height: 100%;
  background: var(--tone);
  transform-origin: left;
  animation: grow 0.9s cubic-bezier(0.22, 1, 0.36, 1) 0.2s both;
}
</style>
