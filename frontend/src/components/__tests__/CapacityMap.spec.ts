import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'

import { substations } from '@/test/fixtures'

// MapLibre necesita WebGL, que jsdom no tiene: se sustituye por un doble mínimo.
vi.mock('maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url', () => ({ default: 'worker.js' }))
vi.mock('maplibre-gl', () => {
  class FakeMap {
    on = vi.fn<() => void>()
    addControl = vi.fn<() => void>()
    project = (): { x: number; y: number } => ({ x: 0, y: 0 })
    getZoom = (): number => 5
    getContainer = (): HTMLElement => document.createElement('div')
    remove = vi.fn<() => void>()
    getSource = vi.fn<() => undefined>()
  }
  return {
    Map: FakeMap,
    Marker: class {},
    NavigationControl: class {},
    Popup: class {},
    setWorkerUrl: vi.fn<() => void>(),
  }
})

const { default: CapacityMap } = await import('../CapacityMap.vue')

describe('CapacityMap', () => {
  it('avisa si el mapa base no carga, sin dejar de mostrar el mapa', async () => {
    vi.stubGlobal('fetch', vi.fn<() => Promise<Response>>().mockRejectedValue(new TypeError('sin red')))
    const wrapper = mount(CapacityMap, { props: { data: substations } })
    await vi.waitFor(() => expect(wrapper.find('.map-error').exists()).toBe(true))

    expect(wrapper.find('.map-error').text()).toContain('mapa base')
    vi.unstubAllGlobals()
  })

  it('ofrece un resumen en texto y la leyenda con los recuentos', () => {
    const wrapper = mount(CapacityMap, { props: { data: substations } })

    expect(wrapper.text()).toContain('Mapa de 2 subestaciones')
    expect(wrapper.text()).toContain('1 con capacidad alta')
    expect(wrapper.text()).toContain('1 con capacidad agotada')
    expect(wrapper.find('[role="region"]').attributes('aria-label')).toContain('Mapa')
  })
})
