import type { StyleSpecification } from 'maplibre-gl'
import { describe, expect, it } from 'vitest'

import { bulletins } from '@/test/fixtures'

import { BLUEPRINT, blueprintStyle } from '../blueprint'
import { clusterElement, pulseDelay, SWEEP_MS, sweepAngle } from '../cluster'
import { groupByPlace } from '../projects'

describe('blueprintStyle', () => {
  const style = {
    version: 8,
    sources: {},
    layers: [
      { id: 'background', type: 'background', paint: { 'background-color': '#fff' } },
      { id: 'water', type: 'fill', source: 'x', paint: { 'fill-color': '#ccc' } },
      { id: 'highway-shield-non-us', type: 'symbol', source: 'x' },
      { id: 'label_city', type: 'symbol', source: 'x', layout: { 'icon-image': 'dot', 'text-field': 'x' } },
    ],
  } as unknown as StyleSpecification

  it('recolorea el mapa base y pone los nombres en español', () => {
    const result = blueprintStyle(style)

    expect(result.layers.map((layer) => layer.id)).toEqual(['background', 'water', 'label_city'])
    expect(result.layers[1]!.paint).toMatchObject({ 'fill-color': BLUEPRINT.sea })
    expect(JSON.stringify(result.layers[2]!.layout)).toContain('name:es')
    expect(result.layers[2]!.layout).not.toHaveProperty('icon-image')
  })
})

describe('barrido del radar', () => {
  const center: [number, number] = [0, 0]

  it('mide el ángulo en sentido horario desde el norte', () => {
    expect(sweepAngle(center, [0, 10])).toBeCloseTo(0)
    expect(sweepAngle(center, [10, 0])).toBeCloseTo(90)
    expect(sweepAngle(center, [0, -10])).toBeCloseTo(180)
    expect(sweepAngle(center, [-10, 0])).toBeCloseTo(270)
  })

  it('sincroniza el pulso de un grupo creado a mitad de una vuelta', () => {
    // A media vuelta (180°), un grupo a 180° debe pulsar ya: fase 0 de la animación.
    const phase = -pulseDelay(180, SWEEP_MS / 2) % SWEEP_MS
    expect(phase).toBeCloseTo(0)
  })
})

describe('clusterElement', () => {
  it('describe el grupo en texto y solo pulsa si hay capacidad relevante', () => {
    const open = clusterElement({ high: 5, medium: 1, exhausted: 4, unknown: 0 }, 10, 0)
    const full = clusterElement({ high: 0, medium: 0, exhausted: 10, unknown: 0 }, 10, 0)

    expect(open.getAttribute('aria-label')).toContain('5 alta, 1 media, 4 agotada')
    expect(open.querySelector('.cluster-pulse')).not.toBeNull()
    expect(full.querySelector('.cluster-pulse')).toBeNull()
  })
})

describe('groupByPlace', () => {
  it('agrupa por municipio y no suma la potencia del mismo proyecto', () => {
    const item = bulletins.items[0]!
    const places = groupByPlace([item, { ...item, id: 99 }, bulletins.items[2]!])

    expect(places).toHaveLength(1)
    expect(places[0]!.bulletins).toHaveLength(2)
    expect(places[0]!.megawatts).toBeCloseTo(358.875)
  })
})
