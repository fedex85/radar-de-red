<script setup lang="ts">
import { computed, ref } from 'vue'

import type { Project, ProjectPage } from '@/api/types'
import type { RemoteState } from '@/composables/useApi'
import { formatDate, formatInteger, formatNumber } from '@/format'
import { CATEGORY_LABELS, SOURCE_LABELS, TECHNOLOGY_LABELS } from '@/labels'
import { filterProjects, type Sort, type SortKey, sortProjects } from '@/projectList'

const props = withDefaults(defineProps<{ state: RemoteState<ProjectPage>; selected?: number[] }>(), {
  selected: () => [],
})
defineEmits<{ retry: []; locate: [id: number] }>()

const PAGE = 10
const COLUMNS: { key: SortKey; label: string; numeric?: boolean }[] = [
  { key: 'name', label: 'Proyecto' },
  { key: 'technology', label: 'Tecnología' },
  { key: 'capacity_mw', label: 'Potencia (MW)', numeric: true },
  { key: 'province', label: 'Ubicación' },
  { key: 'stage', label: 'Último trámite' },
  { key: 'last_published_on', label: 'Publicado' },
]
const MATCH_LABELS: Record<string, string> = {
  case_number: 'tener el mismo expediente',
  name: 'coincidir en nombre y provincia',
}

const query = ref('')
const technology = ref('')
const sort = ref<Sort>({ key: 'last_published_on', descending: true })
const visible = ref(PAGE)
const open = ref(new Set<number>())

const all = computed(() => (props.state.kind === 'ready' ? props.state.data.items : []))
const technologies = computed(() =>
  Object.entries(TECHNOLOGY_LABELS).filter(([key]) => all.value.some((item) => item.technology === key)),
)

/** Se ordena por el texto que se ve, no por el código interno. */
function sortValue(project: Project, key: SortKey): string | number | null {
  if (key === 'technology') return project.technology && (TECHNOLOGY_LABELS[project.technology] ?? project.technology)
  if (key === 'stage') return CATEGORY_LABELS[project.stage] ?? project.stage
  return project[key]
}

const matching = computed(() =>
  sortProjects(filterProjects(all.value, query.value, technology.value), sort.value, sortValue),
)
// Los que se eligen en el mapa suben al principio: podrían estar en otra página de la tabla.
const rows = computed(() => {
  const chosen = matching.value.filter((item) => props.selected.includes(item.id))
  const rest = matching.value.filter((item) => !props.selected.includes(item.id))
  return [...chosen, ...rest].slice(0, Math.max(visible.value, chosen.length))
})

function sortBy(key: SortKey): void {
  const numericOrDate = key === 'capacity_mw' || key === 'last_published_on'
  sort.value =
    sort.value.key === key ? { key, descending: !sort.value.descending } : { key, descending: numericOrDate }
}

function ariaSort(key: SortKey): 'ascending' | 'descending' | 'none' {
  if (sort.value.key !== key) return 'none'
  return sort.value.descending ? 'descending' : 'ascending'
}

function toggle(id: number): void {
  const next = new Set(open.value)
  if (!next.delete(id)) next.add(id)
  open.value = next
}
</script>

<template>
  <section class="panel" aria-labelledby="projects-title">
    <header>
      <h2 id="projects-title">Proyectos detectados</h2>
      <div v-if="all.length > 0" class="filters">
        <label>
          <span class="visually-hidden">Buscar proyecto</span>
          <input v-model="query" type="search" placeholder="Nombre, promotor, provincia o expediente" />
        </label>
        <label>
          <span class="visually-hidden">Tecnología</span>
          <select v-model="technology">
            <option value="">Todas las tecnologías</option>
            <option v-for="[key, label] in technologies" :key="key" :value="key">{{ label }}</option>
          </select>
        </label>
      </div>
    </header>

    <p v-if="state.kind === 'loading'" class="state">Cargando proyectos…</p>
    <p v-else-if="state.kind === 'error'" class="state state--error" data-test="error">
      No se han podido cargar los proyectos: {{ state.message }}
      <button type="button" @click="$emit('retry')">Reintentar</button>
    </p>
    <p v-else-if="all.length === 0" class="state" data-test="empty">
      Todavía no hay proyectos. Agrúpalos con <code>python -m app.projects</code> desde la carpeta del backend.
    </p>
    <p v-else-if="matching.length === 0" class="state" data-test="no-match">
      Ningún proyecto coincide con el filtro.
      <button type="button" @click="((query = ''), (technology = ''))">Quitar filtros</button>
    </p>

    <template v-else>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th
                v-for="column in COLUMNS"
                :key="column.key"
                scope="col"
                :class="{ num: column.numeric }"
                :aria-sort="ariaSort(column.key)"
              >
                <button type="button" class="sort" :data-test="`sort-${column.key}`" @click="sortBy(column.key)">
                  {{ column.label }}
                </button>
              </th>
              <th scope="col"><span class="visually-hidden">Acciones</span></th>
            </tr>
          </thead>
          <tbody v-for="project in rows" :key="project.id" :class="{ selected: selected.includes(project.id) }">
            <tr data-test="row">
              <th scope="row">
                {{ project.name }}
                <span v-if="project.is_sample" class="sample-tag">Datos de ejemplo</span>
                <span v-if="project.promoter" class="detail">{{ project.promoter }}</span>
              </th>
              <td>{{ project.technology ? (TECHNOLOGY_LABELS[project.technology] ?? project.technology) : '—' }}</td>
              <td class="num power">{{ project.capacity_mw === null ? '—' : formatNumber(project.capacity_mw) }}</td>
              <td>
                {{ project.municipality ?? project.province ?? '—' }}
                <span v-if="project.municipality" class="detail">{{ project.province }}</span>
              </td>
              <td>
                {{ CATEGORY_LABELS[project.stage] ?? project.stage }}
                <span v-if="project.events[0]?.needs_review" class="detail review">Pendiente de revisión</span>
              </td>
              <td class="date">{{ formatDate(project.last_published_on) }}</td>
              <td class="actions">
                <button
                  type="button"
                  data-test="toggle"
                  :aria-expanded="open.has(project.id)"
                  :aria-label="`Publicaciones de ${project.name}`"
                  @click="toggle(project.id)"
                >
                  {{ project.events.length === 1 ? '1 publicación' : `${project.events.length} publicaciones` }}
                </button>
                <button
                  v-if="project.coordinates"
                  type="button"
                  data-test="locate"
                  :aria-label="`Ver ${project.name} en el mapa`"
                  @click="$emit('locate', project.id)"
                >
                  Mapa
                </button>
              </td>
            </tr>
            <tr v-if="open.has(project.id)" class="history" data-test="history">
              <td :colspan="COLUMNS.length + 1">
                <p v-if="project.case_number" class="detail">Expediente {{ project.case_number }}</p>
                <ol>
                  <li v-for="event in project.events" :key="event.bulletin_id">
                    <span class="date">{{ SOURCE_LABELS[event.source] ?? event.source }}, {{ formatDate(event.published_on) }}</span>
                    <span>
                      <a :href="event.url" :title="event.title" target="_blank" rel="noopener noreferrer">
                        {{ CATEGORY_LABELS[event.category] ?? event.category }}
                      </a>
                      <template v-if="event.summary">. {{ event.summary }}</template>
                      <span v-if="MATCH_LABELS[event.match_method]" class="detail">
                        Unida al proyecto por {{ MATCH_LABELS[event.match_method] }}
                      </span>
                    </span>
                  </li>
                </ol>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <footer>
        <p class="detail">
          {{ formatInteger(rows.length) }} de {{ formatInteger(matching.length) }} proyectos. Potencia y promotor
          extraídos con IA; el texto oficial es el del boletín.
        </p>
        <button v-if="rows.length < matching.length" type="button" data-test="more" @click="visible += PAGE * 2">
          Mostrar más
        </button>
      </footer>
    </template>
  </section>
</template>

<style scoped>
.panel {
  padding: 1.1rem 1.3rem;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: 4px;
  min-width: 0;
}

header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem 1.5rem;
  padding-bottom: 0.6rem;
  border-bottom: 1px solid var(--rule);
}

h2 {
  font-size: 1.75rem;
}

.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.filters input,
.filters select {
  font: inherit;
  font-size: 0.9rem;
  padding: 0.3rem 0.6rem;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: 3px;
}

.filters input {
  width: min(19rem, 78vw);
}

.filters input::placeholder {
  color: var(--ink-soft);
}

.table-wrap {
  overflow-x: auto;
}

table {
  width: 100%;
  min-width: 860px;
  border-collapse: collapse;
  font-size: 0.92rem;
}

th,
td {
  text-align: left;
  padding: 0.65rem 1.1rem 0.65rem 0;
  vertical-align: top;
}

thead th {
  padding-block: 0.45rem;
  vertical-align: middle;
  line-height: 1.2;
}

tbody {
  border-top: 1px solid var(--rule);
}

tbody th {
  font-weight: 600;
  max-width: 24rem;
  overflow-wrap: anywhere;
}

.selected {
  background: rgb(255 255 255 / 0.07);
  box-shadow: inset 3px 0 0 var(--ink);
}

.selected th,
.selected .history td {
  padding-left: 0.8rem;
}

.sort {
  padding: 0;
  border: 0;
  background: none;
  font-weight: 600;
  font-size: 0.8rem;
  color: var(--ink-soft);
}

.sort::after {
  content: '';
  display: inline-block;
  width: 0;
  height: 0;
  margin-left: 0.35rem;
  vertical-align: middle;
  border: 4px solid transparent;
}

[aria-sort='ascending'] .sort,
[aria-sort='descending'] .sort {
  color: var(--ink);
}

[aria-sort='ascending'] .sort::after {
  border-bottom-color: currentcolor;
  margin-bottom: 4px;
}

[aria-sort='descending'] .sort::after {
  border-top-color: currentcolor;
  margin-top: 4px;
}

.num {
  text-align: right;
}

.power {
  font-family: var(--font-display);
  font-size: 1.15rem;
  font-weight: 600;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}

.date {
  white-space: nowrap;
}

.detail {
  display: block;
  margin: 0;
  font-weight: 400;
  font-size: 0.82rem;
  color: var(--ink-soft);
}

.review {
  color: var(--medium);
}

.actions {
  white-space: nowrap;
  text-align: right;
  padding-right: 0;
}

.actions button {
  font-size: 0.82rem;
  padding: 0.15rem 0.55rem;
}

.actions button + button {
  margin-left: 0.4rem;
}

.history td {
  padding: 0 0 1rem;
}

.history ol {
  list-style: none;
  margin: 0.4rem 0 0;
  padding: 0;
  display: grid;
  gap: 0.6rem;
}

.history li {
  display: grid;
  grid-template-columns: 9.5rem minmax(0, 80ch);
  gap: 0.2rem 1rem;
  font-size: 0.88rem;
}

.history .date {
  color: var(--ink-soft);
}

footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem 1rem;
  padding-top: 0.7rem;
  border-top: 1px solid var(--rule);
}
</style>
