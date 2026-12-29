import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import { scrapers } from '@/test/fixtures'

import ScraperStatus from '../ScraperStatus.vue'

describe('ScraperStatus', () => {
  it('muestra el resultado de cada fuente y el error si falló', () => {
    const wrapper = mount(ScraperStatus, { props: { state: { kind: 'ready', data: scrapers } } })

    const rows = wrapper.findAll('[data-test="row"]')
    expect(rows).toHaveLength(2)
    expect(rows[0]!.text()).toContain('Correcto')
    expect(rows[1]!.text()).toContain('Fallido')
    expect(rows[1]!.text()).toContain('Cabecera distinta al formato CNMC')
    expect(rows[1]!.text()).toContain('Nunca')
  })

  it('explica cuándo no hay ejecuciones', () => {
    const wrapper = mount(ScraperStatus, { props: { state: { kind: 'ready', data: [] } } })

    expect(wrapper.find('[data-test="empty"]').exists()).toBe(true)
  })
})
