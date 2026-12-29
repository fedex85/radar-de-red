import type { CapacityLevel } from '@/api/types'
import { formatInteger } from '@/format'
import { LEVELS } from '@/labels'

import { LEVEL_COLORS } from './blueprint'

export type LevelCounts = Record<CapacityLevel, number>
export const LEVEL_ORDER: CapacityLevel[] = ['high', 'medium', 'exhausted', 'unknown']
/** Duración de una vuelta del radar. Debe coincidir con --sweep en CapacityMap.vue. */
export const SWEEP_MS = 10_000

function size(total: number): { outer: number; stroke: number; font: number } {
  if (total >= 100) return { outer: 24, stroke: 5, font: 16 }
  if (total >= 50) return { outer: 19, stroke: 5, font: 16 }
  if (total >= 20) return { outer: 16, stroke: 5, font: 14 }
  if (total >= 8) return { outer: 14, stroke: 4, font: 14 }
  return { outer: 11, stroke: 3, font: 13 }
}

/** Ángulo (0–360, en sentido horario desde el norte) de un punto visto desde el centro. */
export function sweepAngle(center: [number, number], point: [number, number]): number {
  const mercator = (lat: number): number => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
  const dx = ((point[0] - center[0]) * Math.PI) / 180
  const dy = mercator(point[1]) - mercator(center[1])
  return ((Math.atan2(dx, dy) * 180) / Math.PI + 360) % 360
}

/** Retardo CSS para que el pulso salte justo cuando pasa el barrido, aunque el grupo sea nuevo. */
export function pulseDelay(angle: number, elapsedMs: number): number {
  return (angle / 360) * SWEEP_MS - (elapsedMs % SWEEP_MS) - SWEEP_MS
}

/** Grupo de subestaciones como anillo: cada tramo es la proporción de un nivel de capacidad. */
export function clusterElement(byLevel: LevelCounts, total: number, delayMs: number): HTMLButtonElement {
  const { outer, stroke, font } = size(total)
  const radius = outer - stroke / 2 - 0.5
  const circumference = 2 * Math.PI * radius
  let offset = 0
  // Solo números y colores propios en el SVG: nada de texto de fuentes externas.
  const segments = LEVEL_ORDER.filter((level) => byLevel[level] > 0)
    .map((level) => {
      const length = (circumference * byLevel[level]) / total
      const segment =
        `<circle r="${radius}" cx="${outer}" cy="${outer}" fill="none" stroke="${LEVEL_COLORS[level]}" ` +
        `stroke-width="${stroke}" stroke-dasharray="${length} ${circumference - length}" ` +
        `stroke-dashoffset="${-offset}" transform="rotate(-90 ${outer} ${outer})" />`
      offset += length
      return segment
    })
    .join('')

  const breakdown = LEVELS.filter((item) => byLevel[item.level] > 0)
    .map((item) => `${byLevel[item.level]} ${item.label.toLowerCase()}`)
    .join(', ')
  const button = document.createElement('button')
  button.type = 'button'
  button.className = 'cluster'
  button.setAttribute('aria-label', `Grupo de ${total} subestaciones (${breakdown}). Acercar`)

  if (byLevel.high / total >= 0.2) {
    const pulse = document.createElement('span')
    pulse.className = 'cluster-pulse'
    pulse.style.animationDelay = `${Math.round(delayMs)}ms`
    button.append(pulse)
  }
  const body = document.createElement('span')
  body.className = 'cluster-body'
  body.innerHTML =
    `<svg width="${outer * 2}" height="${outer * 2}" viewBox="0 0 ${outer * 2} ${outer * 2}" aria-hidden="true">` +
    `<circle r="${outer - 1}" cx="${outer}" cy="${outer}" fill="#0b2542" />${segments}` +
    `<text x="${outer}" y="${outer}" font-size="${font}" text-anchor="middle" dominant-baseline="central">` +
    `${formatInteger(total)}</text></svg>`
  const tip = document.createElement('span')
  tip.className = 'cluster-tip'
  const strong = document.createElement('strong')
  strong.textContent = `${total} subestaciones`
  tip.append(strong, document.createElement('br'), breakdown)
  button.append(body, tip)
  return button
}
