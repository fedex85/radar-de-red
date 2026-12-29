<script setup lang="ts">
import type { ScraperStatus } from '@/api/types'
import type { RemoteState } from '@/composables/useApi'
import { formatDateTime, formatInteger } from '@/format'
import { RUN_STATUS_LABELS, SOURCE_LABELS } from '@/labels'

defineProps<{ state: RemoteState<ScraperStatus[]> }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <section class="panel" aria-labelledby="scrapers-title">
    <h2 id="scrapers-title">Fuentes de datos</h2>

    <p v-if="state.kind === 'loading'" class="state">Cargando el estado de las fuentes…</p>
    <p v-else-if="state.kind === 'error'" class="state state--error">
      No se ha podido cargar el estado de las fuentes: {{ state.message }}
      <button type="button" @click="$emit('retry')">Reintentar</button>
    </p>
    <p v-else-if="state.data.length === 0" class="state" data-test="empty">
      Ninguna fuente se ha ejecutado todavía.
    </p>

    <div v-else class="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Fuente</th>
            <th scope="col">Última ejecución</th>
            <th scope="col">Resultado</th>
            <th scope="col" class="num">Nuevos</th>
            <th scope="col">Último éxito</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="source in state.data" :key="source.code" data-test="row">
            <th scope="row">
              {{ SOURCE_LABELS[source.code] ?? source.code }}
              <span class="name">{{ source.name }}</span>
            </th>
            <td>{{ source.last_run ? formatDateTime(source.last_run.started_at) : '—' }}</td>
            <td>
              <span
                v-if="source.last_run"
                class="status"
                :class="`status--${source.last_run.status}`"
                :data-status="source.last_run.status"
              >
                {{ RUN_STATUS_LABELS[source.last_run.status] ?? source.last_run.status }}
              </span>
              <p v-if="source.last_run?.error" class="error">{{ source.last_run.error }}</p>
            </td>
            <td class="num">{{ source.last_run ? formatInteger(source.last_run.items_new) : '—' }}</td>
            <td>{{ source.last_success_at ? formatDateTime(source.last_success_at) : 'Nunca' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.panel {
  padding: 1.1rem 1.3rem;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: 4px;
}

h2 {
  font-size: 1.75rem;
  padding-bottom: 0.5rem;
  border-bottom: 1px solid var(--rule);
}

.table-wrap {
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.9rem;
}

th,
td {
  text-align: left;
  padding: 0.6rem 1rem 0.6rem 0;
  border-bottom: 1px solid var(--rule);
  vertical-align: top;
}

thead th {
  font-weight: 600;
  font-size: 0.8rem;
  color: var(--ink-soft);
}

tbody th {
  font-weight: 600;
}

.name {
  display: block;
  font-weight: 400;
  font-size: 0.8rem;
  color: var(--ink-soft);
}

.num {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.status::before {
  content: '';
  display: inline-block;
  width: 0.55rem;
  height: 0.55rem;
  margin-right: 0.35rem;
  border-radius: 50%;
  background: var(--unknown);
}

.status--success::before {
  background: var(--high);
}

.status--failed::before {
  border-radius: 0;
  background: var(--exhausted);
}

.error {
  margin: 0.25rem 0 0;
  font-size: 0.8rem;
  color: var(--exhausted-text);
  max-width: 60ch;
  overflow-wrap: anywhere;
}
</style>
