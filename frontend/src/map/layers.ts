import type { GeoJSONSourceSpecification, Map as MapLibreMap } from 'maplibre-gl'

import type { SubstationCollection } from '@/api/types'

import { BLUEPRINT, LEVEL_COLORS } from './blueprint'
import { LEVEL_ORDER } from './cluster'

export type GeoJSONData = GeoJSONSourceSpecification['data']

/** Límites oficiales: relleno de España bajo el mar, provincias y costa que se dibuja al cargar. */
export function addBoundaries(target: MapLibreMap, animate: boolean): void {
  target.addSource('spain', {
    type: 'geojson',
    data: `${import.meta.env.BASE_URL}geo/espana.json`,
    lineMetrics: true,
    attribution: 'Límites: © IGN España',
  })
  const first = target.getStyle().layers.find((layer) => layer.type !== 'background')?.id
  target.addLayer(
    {
      id: 'spain-land',
      type: 'fill',
      source: 'spain',
      filter: ['==', ['get', 'kind'], 'land'],
      paint: { 'fill-color': BLUEPRINT.spain },
    },
    first,
  )
  // Los límites van por debajo de los nombres, para que no los tachen.
  const labels = target.getStyle().layers.find((layer) => layer.type === 'symbol')?.id
  // La geometría está simplificada: al acercarse manda el detalle del mapa base.
  const fadeOut = (value: number) =>
    ['interpolate', ['linear'], ['zoom'], 7, value, 9, 0] as unknown as number
  target.addLayer({
    id: 'spain-provinces',
    type: 'line',
    source: 'spain',
    filter: ['==', ['get', 'kind'], 'provinces'],
    paint: {
      'line-color': BLUEPRINT.province,
      'line-width': 0.8,
      'line-dasharray': [4, 3],
      'line-opacity': fadeOut(1),
    },
  }, labels)
  target.addLayer({
    id: 'spain-coast',
    type: 'line',
    source: 'spain',
    filter: ['in', ['get', 'kind'], ['literal', ['mainland', 'islands']]],
    layout: { 'line-join': 'round' },
    paint: { 'line-color': BLUEPRINT.line, 'line-width': 1.3, 'line-opacity': fadeOut(0.95) },
  }, labels)
  if (animate) drawCoast(target)
}

function drawCoast(target: MapLibreMap): void {
  const duration = 1600
  let start: number | null = null
  let removed = false
  target.once('remove', () => (removed = true))
  const step = (now: number): void => {
    if (removed) return
    start ??= now
    const t = Math.min((now - start) / duration, 1)
    const progress = 1 - (1 - t) ** 3
    if (t >= 1) {
      target.setPaintProperty('spain-coast', 'line-gradient', undefined)
      return
    }
    target.setPaintProperty('spain-coast', 'line-gradient', [
      'step',
      ['line-progress'],
      BLUEPRINT.line,
      Math.max(progress, 0.001),
      'rgba(255, 255, 255, 0)',
    ])
    requestAnimationFrame(step)
  }
  requestAnimationFrame(step)
}

/** Subestaciones agrupadas; los grupos se dibujan aparte, como marcadores. */
export function addSubstations(target: MapLibreMap, data: SubstationCollection): void {
  target.addSource('substations', {
    type: 'geojson',
    data: data as unknown as GeoJSONData,
    cluster: true,
    // Se agrupa por zoom entero: en pantalla equivale a entre 24 y 48 px.
    clusterRadius: 24,
    clusterMaxZoom: 8,
    // Recuento por nivel dentro de cada grupo, para dibujar el anillo.
    clusterProperties: Object.fromEntries(
      LEVEL_ORDER.map((level) => [level, ['+', ['case', ['==', ['get', 'level'], level], 1, 0]]]),
    ),
  })
  // Color y forma: alta y media rellenas, agotada como anillo hueco, sin dato pequeña y gris.
  target.addLayer({
    id: 'substations',
    type: 'circle',
    source: 'substations',
    filter: ['!', ['has', 'point_count']],
    paint: {
      'circle-color': [
        'match', ['get', 'level'],
        'high', LEVEL_COLORS.high,
        'medium', LEVEL_COLORS.medium,
        'exhausted', '#0d2a49',
        LEVEL_COLORS.unknown,
      ],
      'circle-radius': ['match', ['get', 'level'], 'unknown', 3.5, 'exhausted', 4, 6],
      'circle-stroke-color': ['match', ['get', 'level'], 'exhausted', LEVEL_COLORS.exhausted, '#0a2340'],
      'circle-stroke-width': ['match', ['get', 'level'], 'exhausted', 2.2, 1.5],
    },
  })
}
