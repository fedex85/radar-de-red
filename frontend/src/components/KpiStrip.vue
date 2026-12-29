<script setup lang="ts">
import { computed } from 'vue'

import type { Stats } from '@/api/types'
import { formatInteger, formatPercent } from '@/format'

const props = defineProps<{ stats: Stats }>()

// Sin "MW disponibles en total": sumar puntos no tiene sentido físico, comparten limitaciones.
const readings = computed(() => [
  {
    value: formatInteger(props.stats.substations_with_capacity),
    unit: '',
    label: `de ${formatInteger(props.stats.substations)} subestaciones admiten nueva generación`,
  },
  {
    value: formatPercent(props.stats.nodes_exhausted, props.stats.nodes),
    unit: '',
    label: `de los ${formatInteger(props.stats.nodes)} puntos de conexión sin capacidad`,
  },
  {
    value: formatInteger(props.stats.bulletins_last_30_days),
    unit: '',
    label: 'publicaciones de energía en 30 días',
  },
  {
    value: formatInteger(props.stats.pending_review),
    unit: '',
    label: 'clasificaciones por revisar',
  },
])
</script>

<template>
  <dl class="readings">
    <div v-for="reading in readings" :key="reading.label" class="reading">
      <dt>{{ reading.label }}</dt>
      <dd>
        {{ reading.value }}<span v-if="reading.unit" class="unit">{{ reading.unit }}</span>
      </dd>
    </div>
  </dl>
</template>

<style scoped>
.readings {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  margin: 0;
  border-top: 2px solid var(--ink);
  border-bottom: 1px solid var(--rule);
}

.reading {
  display: flex;
  flex-direction: column-reverse;
  justify-content: flex-end;
  padding: 0.75rem 1rem 0.85rem;
  border-left: 1px solid var(--rule);
}

.reading:first-child {
  border-left: 0;
  padding-left: 0;
}

dd {
  margin: 0;
  font-family: var(--font-display);
  font-weight: 600;
  font-size: 2.1rem;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}

.unit {
  font-size: 1rem;
  font-weight: 500;
  margin-left: 0.2rem;
  color: var(--ink-soft);
}

dt {
  margin-top: 0.35rem;
  font-size: 0.85rem;
  color: var(--ink-soft);
  max-width: 22ch;
}

@media (max-width: 640px) {
  .reading,
  .reading:first-child {
    border-left: 0;
    padding-left: 0;
    border-top: 1px solid var(--rule);
  }

  .reading:first-child {
    border-top: 0;
  }
}
</style>
