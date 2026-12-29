import type { SubstationProperties } from '@/api/types'
import { formatDate, formatNumber } from '@/format'
import { CATEGORY_LABELS, LEVELS } from '@/labels'

import type { ProjectPlace } from './projects'

// Todo se construye con nodos de texto, nunca con innerHTML: los datos vienen de fuentes externas.

/** Ficha de una subestación. */
export function substationPopup(p: SubstationProperties): HTMLElement {
  const root = document.createElement('div')
  root.className = 'popup'
  const add = (tag: string, text: string, className?: string): HTMLElement => {
    const element = document.createElement(tag)
    element.textContent = text
    if (className) element.className = className
    root.append(element)
    return element
  }
  add('strong', [p.municipality, p.province].filter(Boolean).join(', ') || `Subestación ${p.code}`)
  const level = LEVELS.find((item) => item.level === p.level)
  let capacity = 'Sin dato de capacidad'
  if (p.max_available_mw === 0) capacity = 'Sin capacidad disponible en ninguno de sus puntos'
  else if (p.max_available_mw !== null) {
    const levelText = level ? ` (capacidad ${level.label.toLowerCase()})` : ''
    capacity = `${formatNumber(p.max_available_mw)} MW disponibles en su mejor punto${levelText}`
  }
  add('p', capacity)
  const points = p.nodes === 1 ? '1 punto de conexión' : `${p.nodes} puntos de conexión`
  add('p', `${points} en la subestación ${p.code} (${p.operator_code})`, 'muted')
  if (p.regulatory_reserved) add('p', 'Parte de la capacidad está reservada para concursos.', 'muted')
  if (p.published_on) {
    const source = add('p', `Dato publicado el ${formatDate(p.published_on)}. `, 'muted')
    if (p.source_url) {
      const link = document.createElement('a')
      link.href = p.source_url
      link.target = '_blank'
      link.rel = 'noopener noreferrer'
      link.textContent = 'Fuente'
      source.append(link)
    }
  }
  if (p.is_sample) add('p', 'Datos de ejemplo', 'sample-tag')
  add('p', 'Orientativo: cada solicitud requiere un estudio individual del gestor.', 'muted small')
  return root
}

/** Proyectos situados en un municipio. */
export function placePopup(place: ProjectPlace): HTMLElement {
  const root = document.createElement('div')
  root.className = 'popup'
  const heading = document.createElement('strong')
  heading.textContent = [place.municipality, place.province].filter(Boolean).join(', ')
  root.append(heading)
  for (const project of place.projects) {
    const paragraph = document.createElement('p')
    const power = project.capacity_mw === null ? '' : `, ${formatNumber(project.capacity_mw)} MW`
    paragraph.append(`${project.name}${power}. `)
    const latest = project.events[0]
    if (latest) {
      const link = document.createElement('a')
      link.href = latest.url
      link.target = '_blank'
      link.rel = 'noopener noreferrer'
      link.textContent = `${CATEGORY_LABELS[latest.category] ?? latest.category}, ${formatDate(latest.published_on)}`
      paragraph.append(link)
    }
    root.append(paragraph)
  }
  const note = document.createElement('p')
  note.className = 'muted small'
  note.textContent = 'Ubicación aproximada: centro del municipio que cita el anuncio.'
  root.append(note)
  return root
}
