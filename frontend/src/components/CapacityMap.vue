<script setup lang="ts">
import {
  type GeoJSONSource,
  type LngLatBoundsLike,
  Map as MapLibreMap,
  type MapGeoJSONFeature,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import type { Project, SubstationCollection, SubstationProperties } from '@/api/types'
import { formatNumber } from '@/format'
import { LEVELS } from '@/labels'
import { loadBlueprintStyle } from '@/map/blueprint'
import { clusterElement, LEVEL_ORDER, type LevelCounts, pulseDelay, sweepAngle } from '@/map/cluster'
import { addBoundaries, addSubstations, type GeoJSONData } from '@/map/layers'
import { placePopup, substationPopup } from '@/map/popups'
import { groupByPlace } from '@/map/projects'

import MapLegend from './MapLegend.vue'

setWorkerUrl(workerUrl)

type View = 'peninsula' | 'canarias'

const STYLE_URL = import.meta.env.VITE_MAP_STYLE_URL ?? 'https://tiles.openfreemap.org/styles/positron'
const MADRID: [number, number] = [-3.7, 40.42]
// España con Canarias y Baleares: no tiene sentido alejarse a otros continentes.
const MAX_BOUNDS: LngLatBoundsLike = [
  [-24, 25],
  [12, 47],
]
const VIEWS: Record<View, { label: string; bounds: LngLatBoundsLike }> = {
  peninsula: {
    label: 'Península y Baleares',
    bounds: [
      [-9.6, 35.8],
      [4.5, 43.9],
    ],
  },
  canarias: {
    label: 'Canarias',
    bounds: [
      [-18.3, 27.5],
      [-13.3, 29.5],
    ],
  },
}
const LOCALE = {
  'CooperativeGesturesHandler.WindowsHelpText': 'Usa Ctrl + rueda del ratón para hacer zoom en el mapa',
  'CooperativeGesturesHandler.MacHelpText': 'Usa ⌘ + rueda del ratón para hacer zoom en el mapa',
  'CooperativeGesturesHandler.MobileHelpText': 'Usa dos dedos para mover el mapa',
  'NavigationControl.ZoomIn': 'Acercar',
  'NavigationControl.ZoomOut': 'Alejar',
  'Popup.Close': 'Cerrar',
}

const props = withDefaults(
  defineProps<{ data: SubstationCollection; projects?: Project[]; focus?: number | null }>(),
  { projects: () => [], focus: null },
)
const emit = defineEmits<{ projects: [ids: number[]] }>()

const container = ref<HTMLDivElement | null>(null)
const sweep = ref<HTMLDivElement | null>(null)
const mapError = ref<string | null>(null)
const coordinates = ref('')
const places = computed(() => groupByPlace(props.projects))
let map: MapLibreMap | null = null
let disposed = false
let popup: Popup | null = null
let projectMarkers: Marker[] = []
const mountedAt = performance.now()
const clusterMarkers = new Map<number, Marker>()
let visibleMarkers = new Map<number, Marker>()

const reducedMotion = (): boolean => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

const counts = computed(() => {
  const result: LevelCounts = { high: 0, medium: 0, exhausted: 0, unknown: 0 }
  for (const feature of props.data.features) result[feature.properties.level] += 1
  return result
})

// Alternativa en texto al mapa para lectores de pantalla.
const summary = computed(() => {
  const parts = LEVELS.map((item) => `${counts.value[item.level]} con capacidad ${item.label.toLowerCase()}`)
  return `Mapa de ${props.data.features.length} subestaciones: ${parts.join(', ')}.`
})

function openPopup(at: [number, number], content: HTMLElement): void {
  if (!map) return
  popup?.remove()
  popup = new Popup({ maxWidth: '300px', offset: 12 }).setLngLat(at).setDOMContent(content).addTo(map)
}

function updateProjectMarkers(): void {
  for (const marker of projectMarkers) marker.remove()
  projectMarkers = []
  if (!map) return
  for (const place of places.value) {
    const button = document.createElement('button')
    button.type = 'button'
    button.className = 'project'
    const [only] = place.projects
    let label = `${place.projects.length} proyectos`
    if (place.projects.length === 1) {
      label = only!.capacity_mw === null ? '' : `${formatNumber(only!.capacity_mw)} MW`
    }
    button.setAttribute('aria-label', `Proyecto en ${place.municipality}${label ? `, ${label}` : ''}`)
    const diamond = document.createElement('span')
    diamond.className = 'project-mark'
    button.append(diamond)
    if (label) {
      const text = document.createElement('span')
      text.className = 'project-label'
      text.textContent = label
      button.append(text)
    }
    button.addEventListener('click', (event) => {
      event.stopPropagation()
      openPopup(place.coordinates, placePopup(place))
      emit('projects', place.projects.map((project) => project.id))
    })
    projectMarkers.push(new Marker({ element: button }).setLngLat(place.coordinates).addTo(map))
  }
}

function updateClusterMarkers(): void {
  if (!map) return
  const next = new Map<number, Marker>()
  for (const feature of map.querySourceFeatures('substations')) {
    const p = feature.properties
    if (!p.cluster || feature.geometry.type !== 'Point') continue
    const id = p.cluster_id as number
    if (next.has(id)) continue
    let marker = clusterMarkers.get(id)
    if (!marker) {
      const at = feature.geometry.coordinates as [number, number]
      const byLevel = Object.fromEntries(LEVEL_ORDER.map((level) => [level, Number(p[level] ?? 0)])) as LevelCounts
      const delay = pulseDelay(sweepAngle(MADRID, at), performance.now() - mountedAt)
      const element = clusterElement(byLevel, Number(p.point_count), delay)
      element.addEventListener('click', async () => {
        const source = map?.getSource<GeoJSONSource>('substations')
        if (!source || !map) return
        map.easeTo({ center: at, zoom: await source.getClusterExpansionZoom(id) })
      })
      marker = new Marker({ element }).setLngLat(at)
      clusterMarkers.set(id, marker)
    }
    next.set(id, marker)
    if (!visibleMarkers.has(id)) marker.addTo(map)
  }
  for (const [id, marker] of visibleMarkers) if (!next.has(id)) marker.remove()
  visibleMarkers = next
}

function setData(): void {
  // Con datos nuevos los identificadores de grupo cambian: se rehacen los marcadores.
  for (const marker of visibleMarkers.values()) marker.remove()
  clusterMarkers.clear()
  visibleMarkers = new Map()
  map?.getSource<GeoJSONSource>('substations')?.setData(props.data as unknown as Exclude<GeoJSONData, string>)
}

/** Con el mapa muy alejado (móvil) las potencias se pisan: quedan los rombos y su detalle. */
function toggleLabels(): void {
  map?.getContainer().classList.toggle('far', map.getZoom() < 5)
}

/** El barrido gira alrededor de Madrid y se apaga al acercarse, donde solo estorbaría. */
function placeSweep(): void {
  if (!map || !sweep.value) return
  const { x, y } = map.project(MADRID)
  const { clientWidth, clientHeight } = map.getContainer()
  const radius = Math.hypot(clientWidth, clientHeight)
  Object.assign(sweep.value.style, {
    width: `${radius * 2}px`,
    height: `${radius * 2}px`,
    left: `${x - radius}px`,
    top: `${y - radius}px`,
    opacity: map.getZoom() > 7.5 ? '0' : '1',
  })
}

function showCoordinates(lng: number, lat: number): void {
  const text = (value: number): string => Math.abs(value).toFixed(2).replace('.', ',')
  coordinates.value = `${text(lat)}° ${lat < 0 ? 'S' : 'N'}, ${text(lng)}° ${lng < 0 ? 'O' : 'E'}`
}

function show(view: View): void {
  popup?.remove()
  map?.fitBounds(VIEWS[view].bounds, { padding: 16, animate: !reducedMotion() })
}

async function createMap(): Promise<void> {
  const { style, degraded } = await loadBlueprintStyle(STYLE_URL)
  if (disposed || !container.value) return
  if (degraded) mapError.value = 'No se ha podido cargar el mapa base. Las subestaciones se muestran sobre los límites de España.'
  let instance: MapLibreMap
  try {
    instance = new MapLibreMap({
      container: container.value,
      style,
      bounds: VIEWS.peninsula.bounds,
      fitBoundsOptions: { padding: 16 },
      maxBounds: MAX_BOUNDS,
      cooperativeGestures: true,
      locale: LOCALE,
      attributionControl: { compact: true },
    })
  } catch (error) {
    mapError.value = error instanceof Error ? error.message : 'No se pudo crear el mapa'
    return
  }
  map = instance
  instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')
  instance.on('mousemove', (event) => showCoordinates(event.lngLat.lng, event.lngLat.lat))
  instance.on('move', placeSweep)
  instance.on('zoom', toggleLabels)
  instance.on('resize', placeSweep)
  placeSweep()
  toggleLabels()

  instance.on('load', () => {
    addBoundaries(instance, !reducedMotion())
    addSubstations(instance, props.data)
    updateProjectMarkers()

    // En cada fotograma, solo con las teselas ya cargadas: si se actualiza al acabar el
    // movimiento, quedan anillos del zoom anterior mientras llegan las teselas nuevas.
    instance.on('render', () => {
      if (instance.isSourceLoaded('substations')) updateClusterMarkers()
    })
    instance.on('click', 'substations', (event) => {
      const feature = event.features?.[0] as MapGeoJSONFeature | undefined
      if (!feature || feature.geometry.type !== 'Point') return
      const properties = feature.properties as unknown as SubstationProperties
      openPopup(feature.geometry.coordinates as [number, number], substationPopup(properties))
    })
    instance.on('mouseenter', 'substations', () => (instance.getCanvas().style.cursor = 'pointer'))
    instance.on('mouseleave', 'substations', () => (instance.getCanvas().style.cursor = ''))
  })
}

onMounted(createMap)
watch(() => props.data, setData)
watch(places, updateProjectMarkers)
watch(
  () => props.focus,
  (id) => {
    const place = places.value.find((item) => item.projects.some((project) => project.id === id))
    if (!place || !map) return
    map.flyTo({ center: place.coordinates, zoom: 8.5, animate: !reducedMotion() })
    openPopup(place.coordinates, placePopup(place))
  },
)

onBeforeUnmount(() => {
  disposed = true
  map?.remove()
  map = null
})
</script>

<template>
  <section class="map-section" aria-labelledby="map-title">
    <h2 id="map-title" class="visually-hidden">Mapa de capacidad de la red</h2>
    <p class="visually-hidden">{{ summary }}</p>
    <div class="stage">
      <div ref="container" class="map" role="region" aria-label="Mapa interactivo de subestaciones" />
      <div ref="sweep" class="sweep" aria-hidden="true" />
      <div class="views" role="group" aria-label="Zona del mapa">
        <button v-for="(view, key) in VIEWS" :key="key" type="button" @click="show(key)">{{ view.label }}</button>
      </div>
      <p v-if="mapError" class="map-error" role="status">{{ mapError }}</p>
      <p class="notice"><strong>Dato orientativo.</strong> Cada solicitud requiere un estudio individual del gestor.</p>
      <p class="coordinates" aria-hidden="true">{{ coordinates }}</p>
    </div>
    <MapLegend :counts="counts" :projects="places.length > 0" />
  </section>
</template>

<style scoped>
.map-section {
  --sweep: 10s;
  display: flex;
  flex-direction: column;
  border: 1px solid var(--rule);
  border-radius: 4px;
  overflow: hidden;
  background: #0a2340;
}

.stage {
  position: relative;
  height: clamp(420px, 76vh, 700px);
  overflow: hidden;
}

.map {
  position: absolute;
  inset: 0;
}

.sweep {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
  background: conic-gradient(
    transparent 0deg 305deg,
    rgb(150 205 255 / 0.02) 306deg,
    rgb(150 205 255 / 0.14) 359.5deg,
    rgb(220 240 255 / 0.4) 360deg
  );
  transition: opacity 0.3s;
  animation: sweep var(--sweep) linear infinite;
}

@keyframes sweep {
  to {
    transform: rotate(360deg);
  }
}

.views {
  position: absolute;
  z-index: 3;
  top: 0.75rem;
  left: 0.75rem;
  display: flex;
  gap: 0.35rem;
}

.views button {
  font-size: 0.85rem;
}

.notice,
.map-error {
  position: absolute;
  z-index: 3;
  margin: 0;
  padding: 0.45rem 0.75rem;
  background: var(--surface);
  border: 1px solid var(--rule);
  border-radius: 3px;
  font-size: 0.82rem;
  line-height: 1.4;
  color: var(--ink-soft);
}

.notice {
  left: 0.75rem;
  bottom: 2.9rem;
  max-width: 250px;
}

.notice strong {
  color: var(--ink);
}

.map-error {
  top: 3.4rem;
  left: 0.75rem;
  max-width: 320px;
  color: var(--exhausted-text);
}

.coordinates {
  position: absolute;
  z-index: 2;
  top: 0.9rem;
  right: 3.6rem;
  margin: 0;
  font-size: 0.85rem;
  font-variant-numeric: tabular-nums;
  color: var(--ink-soft);
  pointer-events: none;
}

@media (max-width: 640px) {
  .coordinates {
    display: none;
  }

  /* La atribución ocupa dos líneas en pantallas estrechas. */
  .notice {
    bottom: 4.4rem;
  }
}

/* MapLibre coloca cada marcador con position y transform: aquí no se tocan, y las animaciones
   van en los elementos interiores. */
:deep(.cluster) {
  padding: 0;
  border: 0;
  background: none;
  border-radius: 50%;
}

:deep(.cluster:hover),
:deep(.cluster:focus-visible) {
  z-index: 4;
}

:deep(.cluster-body) {
  display: block;
  animation: pop 0.42s cubic-bezier(0.22, 1, 0.36, 1) both;
}

:deep(.cluster svg) {
  display: block;
}

:deep(.cluster text) {
  font-family: var(--font-display);
  font-weight: 600;
  fill: #fff;
}

:deep(.cluster-pulse) {
  position: absolute;
  inset: 0;
  border: 2px solid var(--high);
  border-radius: 50%;
  opacity: 0;
  pointer-events: none;
  animation: pulse var(--sweep) ease-out infinite;
}

:deep(.cluster-tip) {
  position: absolute;
  left: 50%;
  bottom: calc(100% + 8px);
  transform: translateX(-50%);
  width: max-content;
  padding: 0.45rem 0.7rem;
  border-radius: 4px;
  background: #f4f8fc;
  color: #0d2a49;
  font-size: 0.82rem;
  line-height: 1.4;
  text-align: left;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.14s;
}

:deep(.cluster:hover .cluster-tip),
:deep(.cluster:focus-visible .cluster-tip) {
  opacity: 1;
}

:deep(.project) {
  z-index: 3;
  display: block;
  padding: 6px;
  border: 0;
  background: none;
}

:deep(.project-mark) {
  display: block;
  width: 12px;
  height: 12px;
  transform: rotate(45deg);
  background: #fff;
  border: 3px solid #1d4c7c;
  outline: 1.5px solid #fff;
}

:deep(.project-label) {
  position: absolute;
  left: 26px;
  top: 50%;
  transform: translateY(-50%);
  width: max-content;
  font-size: 0.85rem;
  font-weight: 600;
  color: #fff;
  text-shadow: 0 0 3px #0a2340, 0 0 3px #0a2340;
}

@keyframes pop {
  from {
    opacity: 0;
    transform: scale(0.3);
  }
}

@keyframes pulse {
  0% {
    opacity: 0.95;
    transform: scale(1);
  }
  14%,
  100% {
    opacity: 0;
    transform: scale(1.75);
  }
}

:deep(.maplibregl-ctrl-group) {
  background: var(--surface);
  border: 1px solid var(--rule);
  box-shadow: none;
}

:deep(.maplibregl-ctrl-group button) {
  background: none;
  border-radius: 0;
}

:deep(.maplibregl-ctrl-group .maplibregl-ctrl-icon) {
  filter: invert(1);
}

:deep(.far .project-label) {
  display: none;
}

:deep(.maplibregl-ctrl-attrib) {
  background: rgb(14 44 76 / 0.9);
  color: var(--ink-soft);
}

:deep(.maplibregl-ctrl-attrib a) {
  color: var(--ink-soft);
}

:deep(.maplibregl-ctrl-attrib-button) {
  filter: invert(1);
}

:deep(.maplibregl-popup-content) {
  padding: 0.8rem 1rem;
  border-radius: 4px;
  background: #f4f8fc;
}

:deep(.maplibregl-popup-close-button) {
  border: 0;
  background: none;
  color: #0d2a49;
}

:deep(.popup) {
  font-family: var(--font-body);
  font-size: 0.88rem;
  color: #0d2a49;
}

:deep(.popup p) {
  margin: 0.3rem 0 0;
}

:deep(.popup .muted) {
  color: #456080;
}

:deep(.popup .small) {
  font-size: 0.8rem;
}
</style>
