import type { CapacityLevel } from '@/api/types'

export const CATEGORY_LABELS: Record<string, string> = {
  informacion_publica: 'Información pública',
  autorizacion_administrativa_previa: 'Autorización previa',
  autorizacion_construccion: 'Autorización de construcción',
  declaracion_utilidad_publica: 'Utilidad pública',
  evaluacion_ambiental: 'Evaluación ambiental',
  concurso_capacidad: 'Concurso de capacidad',
  otro_energia: 'Otro del sector',
  no_relevante: 'No relevante',
}

export const TECHNOLOGY_LABELS: Record<string, string> = {
  fotovoltaica: 'Fotovoltaica',
  eolica: 'Eólica',
  almacenamiento: 'Almacenamiento',
  hibrida: 'Híbrida',
  hidrogeno: 'Hidrógeno',
  linea_subestacion: 'Línea o subestación',
  otra: 'Otra',
}

export const LEVELS: { level: CapacityLevel; label: string; detail: string }[] = [
  { level: 'high', label: 'Alta', detail: '10 MW o más en algún punto' },
  { level: 'medium', label: 'Media', detail: 'menos de 10 MW' },
  { level: 'exhausted', label: 'Agotada', detail: '0 MW en todos sus puntos' },
  { level: 'unknown', label: 'Sin dato', detail: 'no publicado' },
]

export const RUN_STATUS_LABELS: Record<string, string> = {
  success: 'Correcto',
  empty: 'Sin publicación',
  failed: 'Fallido',
  running: 'En curso',
}

export const SOURCE_LABELS: Record<string, string> = {
  boe: 'BOE',
  'ide-capacidad-generacion': 'i-DE',
}
