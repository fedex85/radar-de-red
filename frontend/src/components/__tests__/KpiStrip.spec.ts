import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import { stats } from '@/test/fixtures'

import KpiStrip from '../KpiStrip.vue'

describe('KpiStrip', () => {
  it('muestra las lecturas con formato español', () => {
    const text = mount(KpiStrip, { props: { stats } }).text()

    expect(text).toContain('223')
    expect(text).toContain('de 1312 subestaciones admiten nueva generación')
    expect(text).toContain('78 %') // 2333 de 2989 puntos agotados
    expect(text).not.toContain('MW') // la suma de MW no es una lectura válida
    expect(text).toContain('clasificación por revisar, de 6')
  })

  it('no divide entre cero sin datos de capacidad', () => {
    const text = mount(KpiStrip, { props: { stats: { ...stats, nodes: 0, nodes_exhausted: 0 } } }).text()

    expect(text).toContain('—')
  })
})
