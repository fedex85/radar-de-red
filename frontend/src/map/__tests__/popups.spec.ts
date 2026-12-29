import { describe, expect, it } from 'vitest'

import { projects, substations } from '@/test/fixtures'

import { placePopup, substationPopup } from '../popups'

const properties = substations.features[0]!.properties

describe('substationPopup', () => {
  it('muestra la capacidad con su fecha y su fuente', () => {
    const popup = substationPopup(properties)

    expect(popup.textContent).toContain('Langreo, Asturias')
    expect(popup.textContent).toContain('10,2 MW disponibles en su mejor punto (capacidad alta)')
    expect(popup.textContent).toContain('3 dic 2026')
    expect(popup.querySelector('a')!.rel).toBe('noopener noreferrer')
  })

  it('trata los datos externos como texto, nunca como HTML', () => {
    const popup = substationPopup({ ...properties, municipality: '<img src=x onerror=alert(1)>' })

    expect(popup.querySelector('img')).toBeNull()
    expect(popup.textContent).toContain('<img src=x')
  })
})

describe('placePopup', () => {
  it('lista los proyectos con enlace a su último anuncio', () => {
    const [first] = projects.items
    const popup = placePopup({
      municipality: 'Hinojosa del Valle',
      province: 'Badajoz',
      coordinates: [-6.19, 38.47],
      projects: [first!],
    })

    expect(popup.textContent).toContain('BAT Núñez de Balboa, 358,9 MW')
    expect(popup.querySelector('a')!.href).toBe(first!.events[0]!.url)
    expect(popup.textContent).toContain('Ubicación aproximada')
  })
})
