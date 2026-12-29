<script setup lang="ts">
import type { Bulletin, BulletinPage } from '@/api/types'
import type { RemoteState } from '@/composables/useApi'
import { formatDate, formatNumber } from '@/format'
import { CATEGORY_LABELS, SOURCE_LABELS, TECHNOLOGY_LABELS } from '@/labels'
import { megawatts } from '@/map/projects'

import ConfidenceMeter from './ConfidenceMeter.vue'

defineProps<{ state: RemoteState<BulletinPage>; threshold: number }>()
defineEmits<{ retry: []; locate: [id: number] }>()

function promoter(item: Bulletin): string | null {
  const value = item.classification?.entities?.promotor
  return typeof value === 'string' && value ? value : null
}
</script>

<template>
  <section class="feed" aria-labelledby="feed-title">
    <header>
      <h2 id="feed-title">Boletines oficiales</h2>
      <p v-if="state.kind === 'ready'" class="count">
        {{ state.data.total }} publicaciones de energía
      </p>
    </header>

    <p v-if="state.kind === 'loading'" class="state" data-test="loading">Cargando publicaciones…</p>

    <p v-else-if="state.kind === 'error'" class="state state--error" data-test="error">
      No se han podido cargar las publicaciones: {{ state.message }}
      <button type="button" @click="$emit('retry')">Reintentar</button>
    </p>

    <p v-else-if="state.data.items.length === 0" class="state" data-test="empty">
      Todavía no hay publicaciones. Lánzalas con
      <code>python -m app.scrapers boe</code> desde la carpeta del backend.
    </p>

    <ol v-else class="items">
      <li
        v-for="item in state.data.items"
        :key="item.id"
        class="item"
        :class="{ 'item--review': item.classification?.needs_review }"
        data-test="item"
      >
        <p class="meta">
          <span>{{ SOURCE_LABELS[item.source] ?? item.source }}, {{ formatDate(item.published_on) }}</span>
          <span v-if="item.is_sample" class="sample-tag">Datos de ejemplo</span>
        </p>
        <div class="headline">
          <h3>
            <a :href="item.url" :title="item.title" target="_blank" rel="noopener noreferrer">{{ item.title }}</a>
          </h3>
          <p v-if="megawatts(item) !== null" class="power" data-test="power">
            {{ formatNumber(megawatts(item)!) }}<span> MW</span>
          </p>
        </div>
        <p v-if="promoter(item)" class="promoter">{{ promoter(item) }}</p>

        <template v-if="item.classification?.status === 'ok'">
          <p class="tags">
            <span class="tag">{{ CATEGORY_LABELS[item.classification.category ?? ''] ?? item.classification.category }}</span>
            <span class="tag tag--quiet">
              {{ TECHNOLOGY_LABELS[item.classification.technology ?? ''] ?? item.classification.technology }}
            </span>
          </p>
          <div class="facts">
            <ConfidenceMeter
              v-if="item.classification.model_confidence !== null"
              :value="item.classification.calibrated_confidence ?? item.classification.model_confidence"
              :calibrated="item.classification.calibrated_confidence !== null"
              :threshold="threshold"
            />
            <button v-if="item.location && item.project_id !== null" type="button" class="locate" data-test="locate" @click="$emit('locate', item.project_id)">
              Ver en el mapa
            </button>
          </div>
          <p v-if="item.classification.needs_review" class="review" data-test="review">
            Por debajo del umbral de confianza: pendiente de revisión
          </p>
          <details v-if="item.classification.summary" class="summary">
            <summary>Resumen de la IA</summary>
            <p>{{ item.classification.summary }}</p>
          </details>
        </template>
        <p v-else class="unclassified" data-test="unclassified">
          {{ item.classification ? 'La clasificación falló; se reintentará.' : 'Sin clasificar todavía.' }}
        </p>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.feed {
  padding: 1.1rem 1.3rem 0;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: 4px;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

header {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 0 1rem;
  padding-bottom: 0.5rem;
  border-bottom: 1px solid var(--rule);
}

h2 {
  font-size: 1.75rem;
}

.count {
  margin: 0;
  font-size: 0.85rem;
  color: var(--ink-soft);
}

.items {
  list-style: none;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  scrollbar-width: thin;
  scrollbar-color: var(--rule) transparent;
}

.item {
  display: grid;
  gap: 0.45rem;
  padding: 0.95rem 0.6rem 1rem 0;
}

.item + .item {
  border-top: 1px solid var(--rule);
}

.headline {
  display: flex;
  gap: 1rem;
  justify-content: space-between;
}

.power {
  flex: none;
  margin: 0;
  font-family: var(--font-display);
  font-weight: 600;
  font-size: 1.5rem;
  line-height: 1;
}

.power span {
  font-size: 0.9rem;
  font-weight: 500;
  color: var(--ink-soft);
}

.promoter {
  margin: 0;
  font-size: 0.9rem;
  color: var(--ink-soft);
}

.facts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.4rem 1rem;
}

.locate {
  font-size: 0.85rem;
  padding: 0.15rem 0.6rem;
}

.meta {
  display: flex;
  gap: 0.5rem;
  align-items: center;
  margin: 0;
  font-size: 0.8rem;
  color: var(--ink-soft);
}

h3 {
  font-family: var(--font-body);
  font-size: 1.02rem;
  font-weight: 600;
  line-height: 1.35;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

h3 a {
  text-decoration: none;
}

h3 a:hover {
  text-decoration: underline;
}

.tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem 0.6rem;
  margin: 0;
}

.tag {
  font-size: 0.8rem;
  font-weight: 600;
  padding: 0.05rem 0.45rem;
  border-radius: 3px;
  background: var(--ink);
  color: #0d2a49;
}

.tag--quiet {
  background: transparent;
  color: var(--ink);
  border: 1px solid var(--rule);
  font-weight: 400;
}

.review {
  margin: 0;
  font-size: 0.85rem;
  color: var(--medium);
}

.summary {
  font-size: 0.88rem;
  color: var(--ink-soft);
}

.summary summary {
  cursor: pointer;
}

.summary p {
  margin: 0.35rem 0 0;
}

.unclassified {
  margin: 0;
  font-size: 0.85rem;
  font-style: italic;
  color: var(--ink-soft);
}

code {
  font-size: 0.85em;
}
</style>
