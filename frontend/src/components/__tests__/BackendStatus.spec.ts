import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import BackendStatus from '../BackendStatus.vue'

function mockFetch(status: number, body: unknown): void {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': 'application/json' },
      }),
    ),
  )
}

describe('BackendStatus', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('muestra el estado de carga mientras consulta', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    const wrapper = mount(BackendStatus)
    expect(wrapper.find('[data-test="loading"]').exists()).toBe(true)
  })

  it('muestra OK y la versión de PostGIS cuando todo responde', async () => {
    mockFetch(200, {
      status: 'ok',
      version: '0.1.0',
      database: { ok: true, postgis_version: '3.4' },
    })
    const wrapper = mount(BackendStatus)
    await flushPromises()
    expect(wrapper.find('[data-test="ok"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('3.4')
  })

  it('distingue la base de datos caída (503) de la API caída', async () => {
    mockFetch(503, {
      status: 'degraded',
      version: '0.1.0',
      database: { ok: false, postgis_version: null },
    })
    const wrapper = mount(BackendStatus)
    await flushPromises()
    expect(wrapper.find('[data-test="degraded"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('sin conexión')
  })

  it('muestra error si no hay red y permite reintentar', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const wrapper = mount(BackendStatus)
    await flushPromises()
    expect(wrapper.find('[data-test="error"]').exists()).toBe(true)

    mockFetch(200, {
      status: 'ok',
      version: '0.1.0',
      database: { ok: true, postgis_version: '3.4' },
    })
    await wrapper.find('button').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-test="ok"]').exists()).toBe(true)
  })
})
