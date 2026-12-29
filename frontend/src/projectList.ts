import type { Project } from '@/api/types'

export type SortKey = 'name' | 'technology' | 'capacity_mw' | 'province' | 'stage' | 'last_published_on'
export interface Sort {
  key: SortKey
  descending: boolean
}

const collator = new Intl.Collator('es', { numeric: true, sensitivity: 'base' })
const fold = (text: string): string =>
  text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase()

/** Filtra por texto (todas las palabras, sin tildes) y por tecnología. */
export function filterProjects(projects: Project[], query: string, technology: string): Project[] {
  const words = fold(query).split(/\s+/).filter(Boolean)
  return projects.filter((project) => {
    if (technology && project.technology !== technology) return false
    const text = fold(
      [project.name, project.promoter, project.case_number, project.municipality, project.province]
        .filter(Boolean)
        .join(' '),
    )
    return words.every((word) => text.includes(word))
  })
}

/** Ordena sin modificar la lista. Los proyectos sin el dato van siempre al final. */
export function sortProjects(
  projects: Project[],
  { key, descending }: Sort,
  label: (project: Project, key: SortKey) => string | number | null = (project, field) => project[field],
): Project[] {
  const direction = descending ? -1 : 1
  return [...projects].sort((first, second) => {
    const a = label(first, key)
    const b = label(second, key)
    if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1
    if (typeof a === 'number' && typeof b === 'number') return (a - b) * direction
    return collator.compare(String(a), String(b)) * direction
  })
}
