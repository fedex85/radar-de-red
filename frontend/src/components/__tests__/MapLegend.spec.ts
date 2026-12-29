import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import MapLegend from '../MapLegend.vue'

describe('MapLegend', () => {
  it('explica cada nivel con texto y recuento, no solo con color', () => {
    const wrapper = mount(MapLegend, {
      props: { counts: { high: 120, medium: 80, exhausted: 1100, unknown: 12 } },
    })

    const text = wrapper.text()
    for (const label of ['Alta', 'Media', 'Agotada', 'Sin dato']) expect(text).toContain(label)
    expect(text).toContain('1100')
    expect(wrapper.find('.swatch--exhausted').exists()).toBe(true)
  })
})
