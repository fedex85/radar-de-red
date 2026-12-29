<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'

import type { BulletinPage, ScraperStatus as ScraperStatusData, Stats, SubstationCollection } from '@/api/types'
import BackendStatus from '@/components/BackendStatus.vue'
import BulletinFeed from '@/components/BulletinFeed.vue'
import KpiStrip from '@/components/KpiStrip.vue'
import ScraperStatus from '@/components/ScraperStatus.vue'
import { useApi } from '@/composables/useApi'
import { formatDate } from '@/format'

// MapLibre pesa ~800 kB: se carga aparte para que el resto del panel aparezca antes.
const CapacityMap = defineAsyncComponent(() => import('@/components/CapacityMap.vue'))

const stats = useApi<Stats>('/api/v1/stats')
const substations = useApi<SubstationCollection>('/api/v1/substations')
const bulletins = useApi<BulletinPage>('/api/v1/bulletins?limit=30')
const scrapers = useApi<ScraperStatusData[]>('/api/v1/scrapers')

const threshold = computed(() =>
  stats.state.value.kind === 'ready' ? stats.state.value.data.review_threshold : 0.9,
)
const freshness = computed(() => {
  const state = stats.state.value
  if (state.kind !== 'ready' || !state.data.capacity_published_on) return null
  return `Capacidad publicada por i-DE el ${formatDate(state.data.capacity_published_on)}`
})
</script>

<template>
  <div class="page">
    <header class="masthead">
      <div>
        <h1>Radar de Red</h1>
        <p class="tagline">
          Dónde queda capacidad para conectar generación a la red eléctrica, y qué proyectos aparecen
          en los boletines oficiales.
        </p>
      </div>
      <p v-if="freshness" class="freshness">{{ freshness }}</p>
    </header>

    <section aria-label="Lecturas principales" class="kpis">
      <p v-if="stats.state.value.kind === 'loading'" class="state">Cargando lecturas…</p>
      <p v-else-if="stats.state.value.kind === 'error'" class="state state--error">
        No se han podido cargar las lecturas: {{ stats.state.value.message }}
        <button type="button" @click="stats.reload">Reintentar</button>
      </p>
      <KpiStrip v-else :stats="stats.state.value.data" />
    </section>

    <main class="workspace">
      <div class="map-column">
        <CapacityMap v-if="substations.state.value.kind === 'ready'" :data="substations.state.value.data" />
        <div v-else class="map-placeholder">
          <p v-if="substations.state.value.kind === 'loading'" class="state">Cargando subestaciones…</p>
          <p v-else class="state state--error">
            No se han podido cargar las subestaciones: {{ substations.state.value.message }}
            <button type="button" @click="substations.reload">Reintentar</button>
          </p>
        </div>
        <p
          v-if="substations.state.value.kind === 'ready' && substations.state.value.data.features.length === 0"
          class="state"
        >
          Aún no hay datos de capacidad. Cárgalos con <code>python -m app.scrapers ide</code>.
        </p>
      </div>
      <BulletinFeed
        class="feed-column"
        :state="bulletins.state.value"
        :threshold="threshold"
        @retry="bulletins.reload"
      />
    </main>

    <footer class="system">
      <ScraperStatus :state="scrapers.state.value" @retry="scrapers.reload" />
      <BackendStatus />
    </footer>
  </div>
</template>

<style scoped>
.page {
  max-width: 1440px;
  margin: 0 auto;
  padding: 1.5rem clamp(1rem, 3vw, 2.5rem) 3rem;
  display: grid;
  gap: 1.5rem;
}

.masthead {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 0.5rem 2rem;
}

h1 {
  font-size: 2.4rem;
  letter-spacing: 0.01em;
}

.tagline {
  margin: 0.3rem 0 0;
  color: var(--ink-soft);
  max-width: 62ch;
}

.freshness {
  margin: 0;
  font-size: 0.85rem;
  color: var(--ink-soft);
}

.workspace {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(300px, 1fr);
  gap: 1.5rem;
  align-items: start;
}

.feed-column {
  max-height: min(72vh, 680px);
}

.map-placeholder {
  display: grid;
  place-items: center;
  min-height: 420px;
  border: 1px dashed var(--rule);
  border-radius: 4px;
}

.system {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(260px, 1fr);
  gap: 1.5rem;
  align-items: start;
}

@media (max-width: 960px) {
  .workspace,
  .system {
    grid-template-columns: 1fr;
  }

  .feed-column {
    max-height: none;
  }
}
</style>
