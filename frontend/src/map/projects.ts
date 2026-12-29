import type { Bulletin, Project } from '@/api/types'

export interface ProjectPlace {
  municipality: string
  province: string
  coordinates: [number, number]
  projects: Project[]
}

export function megawatts(bulletin: Bulletin): number | null {
  const value = bulletin.classification?.entities?.potencia_mw
  return typeof value === 'number' && value > 0 ? value : null
}

/** Una marca por municipio: los proyectos se sitúan en su centro y se superpondrían. */
export function groupByPlace(projects: Project[]): ProjectPlace[] {
  const places = new Map<string, ProjectPlace>()
  for (const project of projects) {
    if (!project.coordinates) continue
    const [lon, lat] = project.coordinates
    const key = `${lon},${lat}`
    const place = places.get(key)
    if (place) place.projects.push(project)
    else {
      places.set(key, {
        municipality: project.municipality ?? '',
        province: project.province ?? '',
        coordinates: [lon, lat],
        projects: [project],
      })
    }
  }
  return [...places.values()]
}
