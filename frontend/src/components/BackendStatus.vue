<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { fetchHealth } from '@/api/health'
import type { HealthResponse } from '@/api/types'

type State =
  | { kind: 'loading' }
  | { kind: 'ready'; health: HealthResponse }
  | { kind: 'error'; message: string }

const state = ref<State>({ kind: 'loading' })

async function load(): Promise<void> {
  state.value = { kind: 'loading' }
  try {
    state.value = { kind: 'ready', health: await fetchHealth() }
  } catch (error) {
    state.value = { kind: 'error', message: error instanceof Error ? error.message : 'Error' }
  }
}

// PostGIS devuelve "3.4 USE_GEOS=1 USE_PROJ=1 …": basta con el número de versión.
const shortVersion = (version: string): string => version.split(' ')[0] ?? version

onMounted(load)
</script>

<template>
  <section class="health" aria-live="polite" aria-labelledby="health-title">
    <h2 id="health-title">Estado del sistema</h2>

    <p v-if="state.kind === 'loading'" class="badge badge--muted" data-test="loading">Comprobando…</p>

    <template v-else-if="state.kind === 'ready'">
      <p v-if="state.health.status === 'ok'" class="badge badge--ok" data-test="ok">
        API y base de datos operativas
      </p>
      <p v-else class="badge badge--warn" data-test="degraded">La API responde, pero la base de datos no</p>
      <dl>
        <div>
          <dt>Versión de la API</dt>
          <dd>{{ state.health.version }}</dd>
        </div>
        <div>
          <dt>PostGIS</dt>
          <dd>{{ state.health.database.postgis_version ? shortVersion(state.health.database.postgis_version) : 'sin conexión' }}</dd>
        </div>
      </dl>
    </template>

    <p v-else class="badge badge--error" data-test="error">No se puede contactar con la API ({{ state.message }})</p>

    <button v-if="state.kind !== 'loading'" type="button" @click="load">Comprobar de nuevo</button>
  </section>
</template>

<style scoped>
.health {
  padding: 1.1rem 1.3rem;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: 4px;
}

h2 {
  font-size: 1.75rem;
  padding-bottom: 0.5rem;
  border-bottom: 1px solid var(--rule);
  margin-bottom: 0.75rem;
}

.badge {
  margin: 0 0 0.75rem;
  font-weight: 600;
  font-size: 0.9rem;
}

.badge::before {
  content: '';
  display: inline-block;
  width: 0.55rem;
  height: 0.55rem;
  margin-right: 0.4rem;
  border-radius: 50%;
  background: var(--unknown);
}

.badge--ok::before {
  background: var(--high);
}

.badge--warn::before {
  background: var(--medium);
}

.badge--error {
  color: var(--exhausted-text);
}

.badge--error::before {
  border-radius: 0;
  background: var(--exhausted);
}

dl {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem 2rem;
  margin: 0 0 0.75rem;
  font-size: 0.9rem;
}

dt {
  font-size: 0.8rem;
  color: var(--ink-soft);
}

dd {
  margin: 0;
  font-variant-numeric: tabular-nums;
}
</style>
