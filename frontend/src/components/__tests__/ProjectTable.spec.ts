import { mount, type VueWrapper } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import { projects } from '@/test/fixtures'

import ProjectTable from '../ProjectTable.vue'

const ready = { kind: 'ready' as const, data: projects }
const names = (wrapper: VueWrapper): string[] =>
  wrapper.findAll('[data-test="row"]').map((row) => row.find('th').element.firstChild!.textContent!.trim())

describe('ProjectTable', () => {
  it('ordena por fecha al empezar y por la columna que se pulse', async () => {
    const wrapper = mount(ProjectTable, { props: { state: ready } })
    expect(names(wrapper)).toEqual(['Línea Drago', 'BAT Núñez de Balboa', 'Las Quinientas'])

    const power = wrapper.find('[data-test="sort-capacity_mw"]')
    await power.trigger('click')
    expect(names(wrapper)).toEqual(['BAT Núñez de Balboa', 'Las Quinientas', 'Línea Drago'])
    expect(power.element.closest('th')!.getAttribute('aria-sort')).toBe('descending')

    await power.trigger('click') // sin potencia, siempre al final
    expect(names(wrapper)).toEqual(['Las Quinientas', 'BAT Núñez de Balboa', 'Línea Drago'])
  })

  it('filtra por texto sin tildes y por tecnología', async () => {
    const wrapper = mount(ProjectTable, { props: { state: ready } })

    await wrapper.find('input').setValue('nunez balboa')
    await wrapper.find('select').setValue('almacenamiento')
    expect(names(wrapper)).toEqual(['BAT Núñez de Balboa'])

    await wrapper.find('select').setValue('fotovoltaica')
    await wrapper.find('[data-test="no-match"] button').trigger('click')
    expect(names(wrapper)).toHaveLength(3)
  })

  it('despliega las publicaciones y explica por qué se unieron', async () => {
    const wrapper = mount(ProjectTable, { props: { state: ready, selected: [1] } })
    expect(names(wrapper)[0]).toBe('BAT Núñez de Balboa') // el elegido en el mapa, primero

    await wrapper.find('[data-test="toggle"]').trigger('click')
    const history = wrapper.find('[data-test="history"]')
    expect(history.text()).toContain('Expediente PFOT-031-ALM')
    expect(history.findAll('li')).toHaveLength(2)
    expect(history.text()).toContain('mismo expediente')
  })

  it('marca los datos de ejemplo y lo pendiente de revisar', () => {
    const wrapper = mount(ProjectTable, { props: { state: ready } })

    expect(wrapper.text()).toContain('Datos de ejemplo')
    expect(wrapper.text()).toContain('Pendiente de revisión')
  })

  it('solo ofrece el mapa si hay ubicación, y tiene estados de error y vacío', async () => {
    const wrapper = mount(ProjectTable, { props: { state: ready } })
    expect(wrapper.findAll('[data-test="locate"]')).toHaveLength(2)
    await wrapper.findAll('[data-test="locate"]')[1]!.trigger('click')
    expect(wrapper.emitted('locate')).toEqual([[1]])

    const failed = mount(ProjectTable, { props: { state: { kind: 'error', message: 'Sin red' } } })
    await failed.find('[data-test="error"] button').trigger('click')
    expect(failed.emitted('retry')).toHaveLength(1)

    const empty = mount(ProjectTable, {
      props: { state: { kind: 'ready', data: { ...projects, items: [], total: 0 } } },
    })
    expect(empty.find('[data-test="empty"]').exists()).toBe(true)
  })
})
