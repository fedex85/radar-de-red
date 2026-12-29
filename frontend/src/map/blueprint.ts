import type { LayerSpecification, StyleSpecification } from 'maplibre-gl'

import type { CapacityLevel } from '@/api/types'

/** Paleta del plano. El verde, el ámbar y el rojo quedan reservados para la capacidad. */
export const BLUEPRINT = {
  sea: '#0a2340',
  abroad: '#143658',
  spain: '#1d4c7c',
  river: '#0c2c4e',
  line: '#f4f8fc',
  province: 'rgba(169, 200, 230, 0.38)',
  label: '#dce9f5',
  labelSoft: '#8facc8',
}

export const LEVEL_COLORS: Record<CapacityLevel, string> = {
  high: '#4be3b0',
  medium: '#ffc857',
  exhausted: '#ff7a6b',
  unknown: '#9db4cc',
}

const NAME_ES = ['coalesce', ['get', 'name:es'], ['get', 'name:latin'], ['get', 'name']]
const HIDDEN = /shield|road_area_pier|landcover|landuse|^park$|label_country|label_state/

function lineColor(id: string): string {
  if (id.startsWith('waterway')) return BLUEPRINT.river
  if (id.startsWith('boundary')) return 'rgba(169, 200, 230, 0.45)'
  if (id.includes('casing')) return 'rgba(10, 35, 64, 0.55)'
  if (id.includes('motorway')) return 'rgba(255, 255, 255, 0.26)'
  if (id.includes('major')) return 'rgba(255, 255, 255, 0.17)'
  return 'rgba(255, 255, 255, 0.1)'
}

function recolor(layer: LayerSpecification): LayerSpecification {
  const paint: Record<string, unknown> = { ...layer.paint }
  const layout: Record<string, unknown> = { ...layer.layout }
  switch (layer.type) {
    case 'background':
      paint['background-color'] = BLUEPRINT.abroad
      break
    case 'fill':
      paint['fill-color'] = layer.id === 'water' ? BLUEPRINT.sea : 'rgba(255, 255, 255, 0.07)'
      delete paint['fill-outline-color']
      break
    case 'line':
      paint['line-color'] = lineColor(layer.id)
      break
    case 'symbol': {
      const soft = /water/.test(layer.id)
      paint['text-color'] = soft ? BLUEPRINT.labelSoft : BLUEPRINT.label
      paint['text-halo-color'] = BLUEPRINT.abroad
      if (/^(label|water_name|waterway|airport)/.test(layer.id)) layout['text-field'] = NAME_ES
      delete layout['icon-image'] // los iconos del estilo son negros: no se ven sobre azul
      break
    }
  }
  return { ...layer, paint, layout } as LayerSpecification
}

/** Convierte un estilo claro de OpenMapTiles (Positron) en un plano azul con nombres en español. */
export function blueprintStyle(style: StyleSpecification): StyleSpecification {
  return { ...style, layers: style.layers.filter((layer) => !HIDDEN.test(layer.id)).map(recolor) }
}

/** Sin mapa base (sin red, servicio caído) quedan el mar, los límites y las subestaciones. */
export const FALLBACK_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': BLUEPRINT.sea } }],
}

export async function loadBlueprintStyle(
  url: string,
): Promise<{ style: StyleSpecification; degraded: boolean }> {
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(8000) })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    return { style: blueprintStyle((await response.json()) as StyleSpecification), degraded: false }
  } catch {
    return { style: FALLBACK_STYLE, degraded: true }
  }
}
