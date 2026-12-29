<script setup lang="ts">
import type { BulletinPage } from '@/api/types'
import type { RemoteState } from '@/composables/useApi'
import { formatDate } from '@/format'
import { CATEGORY_LABELS, SOURCE_LABELS, TECHNOLOGY_LABELS } from '@/labels'

import ConfidenceMeter from './ConfidenceMeter.vue'

defineProps<{ state: RemoteState<BulletinPage>; threshold: number }>()
defineEmits<{ retry: [] }>()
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
        <h3>
          <a :href="item.url" target="_blank" rel="noopener noreferrer">{{ item.title }}</a>
        </h3>

        <template v-if="item.classification?.status === 'ok'">
          <p class="tags">
            <span class="tag">{{ CATEGORY_LABELS[item.classification.category ?? ''] ?? item.classification.category }}</span>
            <span class="tag tag--quiet">
              {{ TECHNOLOGY_LABELS[item.classification.technology ?? ''] ?? item.classification.technology }}
            </span>
            <ConfidenceMeter
              v-if="item.classification.model_confidence !== null"
              :value="item.classification.calibrated_confidence ?? item.classification.model_confidence"
              :calibrated="item.classification.calibrated_confidence !== null"
              :threshold="threshold"
            />
          </p>
          <p v-if="item.classification.needs_review" class="review" data-test="review">
            Por debajo del umbral de confianza: pendiente de revisión
          </p>
          <p v-if="item.classification.summary" class="summary">{{ item.classification.summary }}</p>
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
  display: flex;
  flex-direction: column;
  min-height: 0;
}

header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 1rem;
  padding-bottom: 0.5rem;
  border-bottom: 1px solid var(--rule);
}

h2 {
  font-size: 1.35rem;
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
}

.item {
  padding: 0.85rem 0 0.9rem 0.75rem;
  border-bottom: 1px solid var(--rule);
  border-left: 3px solid transparent;
}

.item--review {
  border-left-color: var(--medium);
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
  font-size: 0.95rem;
  font-weight: 600;
  line-height: 1.35;
  margin: 0.2rem 0 0.45rem;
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
  color: var(--surface);
}

.tag--quiet {
  background: transparent;
  color: var(--ink);
  border: 1px solid var(--rule);
  font-weight: 400;
}

.review {
  margin: 0.4rem 0 0;
  font-size: 0.8rem;
  color: #8a5a10;
}

.summary {
  margin: 0.45rem 0 0;
  font-size: 0.88rem;
  color: var(--ink-soft);
  max-width: 65ch;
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
