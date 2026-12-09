// Types for the API's JSON. Phase 4 generates these from the OpenAPI description.

export type DrawerState = 'ok' | 'invalid' | 'missing' | 'unreadable'

export interface DrawerSummary {
  bins: number
  placed: number
  unplaced: number
  volume_used: number
  volume_total: number
  free_cells: number
  grid: { cols: number; rows: number; levels: number }
}

export interface DrawerStatus {
  path: string
  state: DrawerState
  detail: string | null
  errors: number
  warnings: number
  summary: DrawerSummary | null
  read_at: string
}

export interface Health {
  status: string
  version: string
  drawer: DrawerStatus
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch('/api/health', { signal })
  if (!response.ok) throw new Error(`The server answered ${response.status}`)
  return (await response.json()) as Health
}
