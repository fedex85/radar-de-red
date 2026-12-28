// Tipos escritos a mano de momento; en el paso 6 se generarán desde el OpenAPI del backend.
export interface DatabaseStatus {
  ok: boolean
  postgis_version: string | null
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  version: string
  database: DatabaseStatus
}

const TIMEOUT_MS = 5000

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS)
  const response = await fetch('/api/health', {
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  })
  // 503 también trae cuerpo: es la API diciendo que la base de datos no responde.
  if (!response.ok && response.status !== 503) {
    throw new Error(`HTTP ${response.status}`)
  }
  return (await response.json()) as HealthResponse
}
