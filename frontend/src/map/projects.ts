import type { Bulletin } from '@/api/types'

export interface ProjectPlace {
  municipality: string
  province: string
  coordinates: [number, number]
  megawatts: number | null
  bulletins: Bulletin[]
}

export function megawatts(bulletin: Bulletin): number | null {
  const value = bulletin.classification?.entities?.potencia_mw
  return typeof value === 'number' && value > 0 ? value : null
}

/** Una marca por municipio: varios anuncios del mismo sitio se superpondrían. */
export function groupByPlace(bulletins: Bulletin[]): ProjectPlace[] {
  const places = new Map<string, ProjectPlace>()
  for (const bulletin of bulletins) {
    const location = bulletin.location
    if (!location) continue
    const key = `${location.lon},${location.lat}`
    const place = places.get(key)
    const mw = megawatts(bulletin)
    if (place) {
      place.bulletins.push(bulletin)
      // Varios anuncios pueden ser del mismo proyecto: se toma el mayor, no la suma.
      if (mw !== null) place.megawatts = Math.max(mw, place.megawatts ?? 0)
    } else {
      places.set(key, {
        municipality: location.municipality,
        province: location.province,
        coordinates: [location.lon, location.lat],
        megawatts: mw,
        bulletins: [bulletin],
      })
    }
  }
  return [...places.values()]
}
