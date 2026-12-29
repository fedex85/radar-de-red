import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import { stats } from '@/test/fixtures'

import KpiStrip from '../KpiStrip.vue'

describe('KpiStrip', () => {
  it('muestra las lecturas con formato español', () => {
    const text = mount(KpiStrip, { props: { stats } }).text()

    expect(text).toContain('1312')
    expect(text).toContain('78 %') // 2333 de 2989 puntos agotados
    expect(text).toContain('18.234,6')
    expect(text).toContain('clasificaciones por revisar')
  })

  it('no divide entre cero sin datos de capacidad', () => {
    const text = mount(KpiStrip, { props: { stats: { ...stats, nodes: 0, nodes_exhausted: 0 } } }).text()

    expect(text).toContain('—')
  })
})
