import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import { bulletins } from '@/test/fixtures'

import BulletinFeed from '../BulletinFeed.vue'

const mountFeed = (state: InstanceType<typeof BulletinFeed>['$props']['state']) =>
  mount(BulletinFeed, { props: { state, threshold: 0.9 } })

describe('BulletinFeed', () => {
  it('muestra cada publicación con su categoría en lenguaje claro', () => {
    const wrapper = mountFeed({ kind: 'ready', data: bulletins })

    expect(wrapper.findAll('[data-test="item"]')).toHaveLength(3)
    expect(wrapper.text()).toContain('Información pública')
    expect(wrapper.text()).toContain('Almacenamiento')
    expect(wrapper.text()).toContain('3 publicaciones de energía')
  })

  it('marca las de baja confianza para revisión', () => {
    const wrapper = mountFeed({ kind: 'ready', data: bulletins })

    const items = wrapper.findAll('[data-test="item"]')
    expect(items[1]!.classes()).toContain('item--review')
    expect(items[1]!.find('[data-test="review"]').exists()).toBe(true)
    expect(items[0]!.find('[data-test="review"]').exists()).toBe(false)
  })

  it('indica que la confianza no está calibrada', () => {
    const wrapper = mountFeed({ kind: 'ready', data: bulletins })

    expect(wrapper.text()).toContain('sin calibrar')
    expect(wrapper.text()).toContain('93 %')
  })

  it('etiqueta los datos de ejemplo y lo pendiente de clasificar', () => {
    const wrapper = mountFeed({ kind: 'ready', data: bulletins })

    expect(wrapper.text()).toContain('Datos de ejemplo')
    expect(wrapper.find('[data-test="unclassified"]').text()).toContain('Sin clasificar')
  })

  it('muestra potencia y promotor, y permite situar en el mapa', async () => {
    const wrapper = mountFeed({ kind: 'ready', data: bulletins })

    const first = wrapper.findAll('[data-test="item"]')[0]!
    expect(first.find('[data-test="power"]').text()).toBe('358,9 MW')
    expect(first.text()).toContain('Proyecto Núñez de Balboa, S.L.')
    await first.find('[data-test="locate"]').trigger('click')
    expect(wrapper.emitted('locate')).toEqual([[1]])
    expect(wrapper.findAll('[data-test="locate"]')).toHaveLength(1) // el resto no tiene ubicación
  })

  it('tiene estados de carga, error con reintento y vacío', async () => {
    expect(mountFeed({ kind: 'loading' }).find('[data-test="loading"]').exists()).toBe(true)

    const failed = mountFeed({ kind: 'error', message: 'La API respondió 500' })
    expect(failed.find('[data-test="error"]').text()).toContain('La API respondió 500')
    await failed.find('button').trigger('click')
    expect(failed.emitted('retry')).toHaveLength(1)

    const empty = mountFeed({ kind: 'ready', data: { ...bulletins, items: [], total: 0 } })
    expect(empty.find('[data-test="empty"]').text()).toContain('python -m app.scrapers boe')
  })
})
