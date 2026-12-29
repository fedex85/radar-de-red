<script setup lang="ts">
import {
  type GeoJSONSource,
  type GeoJSONSourceSpecification,
  Map as MapLibreMap,
  type MapGeoJSONFeature,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import type { CapacityLevel, SubstationCollection, SubstationProperties } from '@/api/types'
import { formatDate, formatNumber } from '@/format'
import { LEVELS } from '@/labels'

import MapLegend from './MapLegend.vue'

setWorkerUrl(workerUrl)

type GeoJSONData = GeoJSONSourceSpecification['data']

const STYLE_URL = import.meta.env.VITE_MAP_STYLE_URL ?? 'https://tiles.openfreemap.org/styles/positron'
const COLORS = { high: '#0e7c66', medium: '#d9952b', exhausted: '#b42318', unknown: '#8995a1' }

const props = defineProps<{ data: SubstationCollection }>()
const emit = defineEmits<{ select: [id: number] }>()

const container = ref<HTMLDivElement | null>(null)
const mapError = ref<string | null>(null)
let map: MapLibreMap | null = null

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
  add(
    'p',
    p.max_available_mw === null
      ? 'Sin dato de capacidad'
      : `${formatNumber(p.max_available_mw)} MW disponibles en su mejor punto (${level?.label.toLowerCase()})`,
  )
  add("p", `${p.nodes} puntos de conexión en la subestación ${p.code} (${p.operator_code})`, "muted")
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

function setData(): void {
  const source = map?.getSource<GeoJSONSource>('substations')
  source?.setData(props.data as unknown as Exclude<GeoJSONData, string>)
}

onMounted(() => {
  if (!container.value) return
  let instance: MapLibreMap
  try {
    instance = new MapLibreMap({
      container: container.value,
      style: STYLE_URL,
      center: [-3.7, 40.3],
      zoom: 5,
      minZoom: 4,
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
      clusterRadius: 38,
      clusterMaxZoom: 8,
    })
    map.addLayer({
      id: 'clusters',
      type: 'circle',
      source: 'substations',
      filter: ['has', 'point_count'],
      paint: {
        'circle-color': '#15233b',
        'circle-opacity': 0.85,
        'circle-radius': ['step', ['get', 'point_count'], 13, 25, 17, 100, 22],
        'circle-stroke-color': '#f8fafb',
        'circle-stroke-width': 1.5,
      },
    })
    map.addLayer({
      id: 'cluster-count',
      type: 'symbol',
      source: 'substations',
      filter: ['has', 'point_count'],
      layout: {
        'text-field': ['get', 'point_count_abbreviated'],
        'text-font': ['Noto Sans Regular'],
        'text-size': 12,
      },
      paint: { 'text-color': '#f8fafb' },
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

    map.on('click', 'clusters', async (event) => {
      const feature = event.features?.[0]
      const source = map.getSource<GeoJSONSource>('substations')
      if (!feature || !source || feature.geometry.type !== 'Point') return
      const zoom = await source.getClusterExpansionZoom(feature.properties.cluster_id as number)
      map.easeTo({ center: feature.geometry.coordinates as [number, number], zoom })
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

    for (const layer of ['clusters', 'substations']) {
      map.on('mouseenter', layer, () => (map.getCanvas().style.cursor = 'pointer'))
      map.on('mouseleave', layer, () => (map.getCanvas().style.cursor = ''))
    }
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
  left: 0.75rem;
  bottom: 0.75rem;
  max-width: calc(100% - 1.5rem);
}

.map-error {
  position: absolute;
  top: 0.75rem;
  left: 0.75rem;
  right: 3.5rem;
  margin: 0;
  padding: 0.5rem 0.75rem;
  background: var(--surface);
  border-left: 3px solid var(--exhausted);
  font-size: 0.85rem;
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
