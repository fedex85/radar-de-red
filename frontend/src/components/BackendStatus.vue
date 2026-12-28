<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { fetchHealth, type HealthResponse } from '@/api/health'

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

onMounted(load)
</script>

<template>
  <section class="status" aria-live="polite" aria-labelledby="status-title">
    <h2 id="status-title">Estado del sistema</h2>

    <p v-if="state.kind === 'loading'" class="badge badge--muted" data-test="loading">
      Comprobando…
    </p>

    <template v-else-if="state.kind === 'ready'">
      <p v-if="state.health.status === 'ok'" class="badge badge--ok" data-test="ok">
        ✓ API y base de datos operativas
      </p>
      <p v-else class="badge badge--warn" data-test="degraded">
        ! La API responde, pero la base de datos no
      </p>
      <dl>
        <dt>Versión de la API</dt>
        <dd>{{ state.health.version }}</dd>
        <dt>PostGIS</dt>
        <dd>{{ state.health.database.postgis_version ?? 'sin conexión' }}</dd>
      </dl>
    </template>

    <template v-else>
      <p class="badge badge--error" data-test="error">
        ✕ No se puede contactar con la API ({{ state.message }})
      </p>
    </template>

    <button v-if="state.kind !== 'loading'" type="button" @click="load">Reintentar</button>
  </section>
</template>

<style scoped>
.status {
  border: 1px solid #d0d7de;
  border-radius: 8px;
  padding: 1rem 1.25rem;
  max-width: 32rem;
}
h2 {
  font-size: 1rem;
  margin: 0 0 0.75rem;
}
.badge {
  display: inline-block;
  padding: 0.25rem 0.6rem;
  border-radius: 999px;
  font-weight: 600;
  margin: 0 0 0.75rem;
}
.badge--ok {
  background: #dafbe1;
  color: #116329;
}
.badge--warn {
  background: #fff8c5;
  color: #7d4e00;
}
.badge--error {
  background: #ffebe9;
  color: #a40e26;
}
.badge--muted {
  background: #eaeef2;
  color: #57606a;
}
dl {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 0.25rem 1rem;
  margin: 0 0 0.75rem;
}
dt {
  color: #57606a;
}
dd {
  margin: 0;
  overflow-wrap: anywhere;
}
</style>
