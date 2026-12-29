import { onMounted, ref, type Ref } from 'vue'

import { apiGet } from '@/api/client'

export type RemoteState<T> =
  | { kind: 'loading' }
  | { kind: 'ready'; data: T }
  | { kind: 'error'; message: string }

/** Carga un recurso de la API con estados de carga y error, y permite reintentar. */
export function useApi<T>(path: string): { state: Ref<RemoteState<T>>; reload: () => Promise<void> } {
  const state = ref<RemoteState<T>>({ kind: 'loading' }) as Ref<RemoteState<T>>

  async function reload(): Promise<void> {
    state.value = { kind: 'loading' }
    try {
      state.value = { kind: 'ready', data: await apiGet<T>(path) }
    } catch (error) {
      state.value = { kind: 'error', message: error instanceof Error ? error.message : 'Error' }
    }
  }

  onMounted(reload)
  return { state, reload }
}
