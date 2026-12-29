const numberFormat = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 1 })
const integerFormat = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0 })
const dateFormat = new Intl.DateTimeFormat('es-ES', { day: 'numeric', month: 'short', year: 'numeric' })
const dateTimeFormat = new Intl.DateTimeFormat('es-ES', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})

export const formatNumber = (value: number): string => numberFormat.format(value)
export const formatInteger = (value: number): string => integerFormat.format(value)

/** Fechas ISO sin hora ("2026-12-03") como fecha local, sin desfase por zona horaria. */
export function formatDate(iso: string): string {
  const [year, month, day] = iso.split('-').map(Number)
  return dateFormat.format(new Date(year!, month! - 1, day!))
}

export const formatDateTime = (iso: string): string => dateTimeFormat.format(new Date(iso))

export function formatPercent(part: number, total: number): string {
  if (!total) return '—'
  return `${integerFormat.format((part / total) * 100)} %`
}
