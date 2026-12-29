<script setup lang="ts">
import {
  type GeoJSONSource,
  type GeoJSONSourceSpecification,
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

import type { CapacityLevel, SubstationCollection, SubstationProperties } from '@/api/types'
import { formatDate, formatInteger, formatNumber } from '@/format'
import { LEVELS } from '@/labels'

import MapLegend from './MapLegend.vue'

setWorkerUrl(workerUrl)

type GeoJSONData = GeoJSONSourceSpecification['data']

const STYLE_URL = import.meta.env.VITE_MAP_STYLE_URL ?? 'https://tiles.openfreemap.org/styles/positron'
const COLORS: Record<CapacityLevel, string> = {
  high: '#0e7c66',
  medium: '#d9952b',
  exhausted: '#b42318',
  unknown: '#8995a1',
}
const LEVEL_ORDER: CapacityLevel[] = ['high', 'medium', 'exhausted', 'unknown']
// España con Canarias y Baleares: no tiene sentido alejarse a otros continentes.
const MAX_BOUNDS: LngLatBoundsLike = [
  [-20, 26],
  [7, 45.5],
]
const LOCALE = {
  'CooperativeGesturesHandler.WindowsHelpText': 'Usa Ctrl + rueda del ratón para hacer zoom en el mapa',
  'CooperativeGesturesHandler.MacHelpText': 'Usa ⌘ + rueda del ratón para hacer zoom en el mapa',
  'CooperativeGesturesHandler.MobileHelpText': 'Usa dos dedos para mover el mapa',
  'NavigationControl.ZoomIn': 'Acercar',
  'NavigationControl.ZoomOut': 'Alejar',
  'Popup.Close': 'Cerrar',
}

const props = defineProps<{ data: SubstationCollection }>()
const emit = defineEmits<{ select: [id: number] }>()

const container = ref<HTMLDivElement | null>(null)
const mapError = ref<string | null>(null)
let map: MapLibreMap | null = null
const clusterMarkers = new Map<number, Marker>()
let visibleMarkers = new Map<number, Marker>()

const counts = computed(() => {
  const result: Record<CapacityLevel, number> = { high: 0, medium: 0, exhausted: 0, unknown: 0 }
  for (const feature of props.data.features) result[feature.properties.level] += 1
  return result
})

// Alternativa en texto al mapa para lectores de pantalla.
const summary = computed(() => {
  const parts = LEVELS.map((item) => `${counts.value[item.level]} con capacidad ${item.label.toLowerCase()}`)
  return `Mapa de ${props.data.features.length} subestaciones: ${parts.join(', ')}.`
})

function dataBounds(): LngLatBoundsLike | undefined {
  const features = props.data.features
  if (features.length === 0) return undefined
  let [minLon, minLat, maxLon, maxLat] = [180, 90, -180, -90]
  for (const { geometry } of features) {
    const [lon, lat] = geometry.coordinates
    minLon = Math.min(minLon, lon)
    maxLon = Math.max(maxLon, lon)
    minLat = Math.min(minLat, lat)
    maxLat = Math.max(maxLat, lat)
  }
  return [
    [minLon, minLat],
    [maxLon, maxLat],
  ]
}

function popupContent(p: SubstationProperties): HTMLElement {
  // Construido con nodos de texto, nunca con innerHTML: los datos vienen de fuentes externas.
  const root = document.createElement('div')
  root.className = 'popup'
  const add = (tag: string, text: string, className?: string): HTMLElement => {
    const element = document.createElement(tag)
    element.textContent = text
    if (className) element.className = className
    root.append(element)
    return element
  }
  add('strong', [p.municipality, p.province].filter(Boolean).join(', ') || `Subestación ${p.code}`)
  const level = LEVELS.find((item) => item.level === p.level)
  let capacity = 'Sin dato de capacidad'
  if (p.max_available_mw === 0) capacity = 'Sin capacidad disponible en ninguno de sus puntos'
  else if (p.max_available_mw !== null) {
    const levelText = level ? ` (capacidad ${level.label.toLowerCase()})` : ''
    capacity = `${formatNumber(p.max_available_mw)} MW disponibles en su mejor punto${levelText}`
  }
  add('p', capacity)
  const points = p.nodes === 1 ? '1 punto de conexión' : `${p.nodes} puntos de conexión`
  add('p', `${points} en la subestación ${p.code} (${p.operator_code})`, 'muted')
  if (p.regulatory_reserved) add('p', 'Parte de la capacidad está reservada para concursos.', 'muted')
  if (p.published_on) {
    const source = add('p', `Dato publicado el ${formatDate(p.published_on)}. `, 'muted')
    if (p.source_url) {
      const link = document.createElement('a')
      link.href = p.source_url
      link.target = '_blank'
      link.rel = 'noopener noreferrer'
      link.textContent = 'Fuente'
      source.append(link)
    }
  }
  if (p.is_sample) add('p', 'Datos de ejemplo', 'sample-tag')
  add('p', 'Orientativo: cada solicitud requiere un estudio individual del gestor.', 'muted small')
  return root
}

/** Grupo de subestaciones como anillo: cada tramo es la proporción de un nivel de capacidad. */
function clusterElement(byLevel: Record<CapacityLevel, number>, total: number): HTMLButtonElement {
  const outer = total >= 100 ? 25 : total >= 25 ? 21 : 17
  const stroke = 7
  const radius = outer - stroke / 2
  const circumference = 2 * Math.PI * radius
  let offset = 0
  // Solo números y colores propios en el SVG: nada de texto de fuentes externas.
  const segments = LEVEL_ORDER.filter((level) => byLevel[level] > 0)
    .map((level) => {
      const length = (circumference * byLevel[level]) / total
      const segment =
        `<circle r="${radius}" cx="${outer}" cy="${outer}" fill="none" stroke="${COLORS[level]}" ` +
        `stroke-width="${stroke}" stroke-dasharray="${length} ${circumference - length}" ` +
        `stroke-dashoffset="${-offset}" transform="rotate(-90 ${outer} ${outer})" />`
      offset += length
      return segment
    })
    .join('')
  const button = document.createElement('button')
  button.type = 'button'
  button.className = 'cluster'
  const breakdown = LEVELS.filter((item) => byLevel[item.level] > 0)
    .map((item) => `${byLevel[item.level]} ${item.label.toLowerCase()}`)
    .join(', ')
  button.setAttribute('aria-label', `Grupo de ${total} subestaciones (${breakdown}). Acercar`)
  button.title = `${total} subestaciones: ${breakdown}`
  button.innerHTML =
    `<svg width="${outer * 2}" height="${outer * 2}" viewBox="0 0 ${outer * 2} ${outer * 2}" aria-hidden="true">` +
    `<circle r="${outer - stroke}" cx="${outer}" cy="${outer}" fill="#f8fafb" />${segments}` +
    `<text x="50%" y="50%" text-anchor="middle" dominant-baseline="central">${formatInteger(total)}</text></svg>`
  return button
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
      const coordinates = feature.geometry.coordinates as [number, number]
      const byLevel = Object.fromEntries(LEVEL_ORDER.map((level) => [level, Number(p[level] ?? 0)])) as Record<
        CapacityLevel,
        number
      >
      const element = clusterElement(byLevel, Number(p.point_count))
      element.addEventListener('click', async () => {
        const source = map?.getSource<GeoJSONSource>('substations')
        if (!source || !map) return
        map.easeTo({ center: coordinates, zoom: await source.getClusterExpansionZoom(id) })
      })
      marker = new Marker({ element }).setLngLat(coordinates)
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

onMounted(() => {
  if (!container.value) return
  let instance: MapLibreMap
  try {
    instance = new MapLibreMap({
      container: container.value,
      style: STYLE_URL,
      bounds: dataBounds() ?? [
        [-9.6, 36],
        [3.4, 43.9],
      ],
      // Margen inferior extra: la leyenda ocupa la esquina de abajo.
      fitBoundsOptions: { padding: { top: 24, right: 56, bottom: 110, left: 24 } },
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
  instance.on('error', (event) => {
    if (!mapError.value && event.error?.message?.includes('style')) {
      mapError.value = 'No se ha podido cargar el mapa base. Las subestaciones siguen disponibles en la leyenda.'
    }
  })

  instance.on('load', () => {
    const map = instance
    map.addSource('substations', {
      type: 'geojson',
      data: props.data as unknown as GeoJSONData,
      cluster: true,
      clusterRadius: 42,
      clusterMaxZoom: 8,
      // Recuento por nivel dentro de cada grupo, para dibujar el anillo.
      clusterProperties: Object.fromEntries(
        LEVEL_ORDER.map((level) => [level, ['+', ['case', ['==', ['get', 'level'], level], 1, 0]]]),
      ),
    })
    // Color y forma: alta y media rellenas, agotada como anillo hueco, sin dato pequeña y gris.
    map.addLayer({
      id: 'substations',
      type: 'circle',
      source: 'substations',
      filter: ['!', ['has', 'point_count']],
      paint: {
        'circle-color': [
          'match', ['get', 'level'],
          'high', COLORS.high,
          'medium', COLORS.medium,
          'exhausted', 'rgba(0,0,0,0)',
          COLORS.unknown,
        ],
        'circle-radius': ['match', ['get', 'level'], 'unknown', 3.5, 'exhausted', 4.5, 6],
        'circle-stroke-color': ['match', ['get', 'level'], 'exhausted', COLORS.exhausted, '#ffffff'],
        'circle-stroke-width': ['match', ['get', 'level'], 'exhausted', 2.5, 1],
      },
    })

    // En cada fotograma, solo con las teselas ya cargadas: si se actualiza al acabar el
    // movimiento, quedan anillos del zoom anterior mientras llegan las teselas nuevas.
    map.on('render', () => {
      if (map.isSourceLoaded('substations')) updateClusterMarkers()
    })

    map.on('click', 'substations', (event) => {
      const feature = event.features?.[0] as MapGeoJSONFeature | undefined
      if (!feature || feature.geometry.type !== 'Point') return
      const properties = feature.properties as unknown as SubstationProperties
      new Popup({ maxWidth: '280px' })
        .setLngLat(feature.geometry.coordinates as [number, number])
        .setDOMContent(popupContent(properties))
        .addTo(map)
      emit('select', properties.id)
    })
    map.on('mouseenter', 'substations', () => (map.getCanvas().style.cursor = 'pointer'))
    map.on('mouseleave', 'substations', () => (map.getCanvas().style.cursor = ''))
  })
})

watch(() => props.data, setData)

onBeforeUnmount(() => {
  map?.remove()
  map = null
})
</script>

<template>
  <section class="map-section" aria-labelledby="map-title">
    <h2 id="map-title" class="visually-hidden">Mapa de capacidad de la red</h2>
    <p class="visually-hidden">{{ summary }}</p>
    <div ref="container" class="map" role="region" aria-label="Mapa interactivo de subestaciones" />
    <p v-if="mapError" class="map-error" role="status">{{ mapError }}</p>
    <MapLegend class="legend" :counts="counts" />
  </section>
</template>

<style scoped>
.map-section {
  position: relative;
  min-height: 420px;
  height: min(72vh, 680px);
  border: 1px solid var(--rule);
  border-radius: 4px;
  overflow: hidden;
  background: #dfe6ea;
}

.map {
  position: absolute;
  inset: 0;
}

.legend {
  position: absolute;
  z-index: 2;
  left: 0.75rem;
  bottom: 0.75rem;
  max-width: calc(100% - 1.5rem);
}

.map-error {
  position: absolute;
  z-index: 2;
  top: 0.75rem;
  left: 0.75rem;
  right: 3.5rem;
  margin: 0;
  padding: 0.5rem 0.75rem;
  background: var(--surface);
  border-left: 3px solid var(--exhausted);
  font-size: 0.85rem;
}

:deep(.cluster) {
  padding: 0;
  border: 0;
  background: none;
  border-radius: 50%;
  cursor: pointer;
  filter: drop-shadow(0 1px 1px rgb(21 35 59 / 0.35));
}

:deep(.cluster text) {
  font-family: var(--font-display);
  font-weight: 600;
  font-size: 12px;
  fill: var(--ink);
}

:deep(.popup) {
  font-family: var(--font-body);
  font-size: 0.85rem;
  color: var(--ink);
}

:deep(.popup p) {
  margin: 0.25rem 0 0;
}

:deep(.popup .muted) {
  color: var(--ink-soft);
}

:deep(.popup .small) {
  font-size: 0.75rem;
}
</style>
