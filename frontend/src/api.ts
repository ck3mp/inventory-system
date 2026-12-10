// Talking to the backend. The API's types are generated from its OpenAPI description
// into api-types.ts: after changing the API, run `uv run python -m inventory.api.openapi`
// in the repo and `npm run api-types` here, and commit both files.

import type { ApiError, DrawerStatus, DrawerView, Health } from './api-types'

export type * from './api-types'

export type DrawerState = DrawerStatus['state']

/**
 * Sent on /api/events when the app changes the drawer, or when a request notices that
 * the file was replaced (a hand edit or a restored backup). The file isn't watched, so
 * that shows once something reads the drawer, such as a page reload.
 */
export interface DrawerChanged {
  etag: string | null
  state: DrawerState
  /** `app` for the app's own changes, `outside` for a file replaced by hand. */
  source: 'app' | 'outside'
  /** The change log line, for the app's own changes. */
  summary: string | null
  at: string
}

/** The version, and the drawer as last read: the server doesn't check the file for this. */
export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch('/api/health', { signal })
  if (!response.ok) throw new Error(`The server answered ${response.status}`)
  return (await response.json()) as Health
}

/**
 * The drawer, after the server has checked the file. When the file is missing or can't be
 * read, the server answers 503 with the file's status, returned here as `unavailable`.
 */
export async function getDrawer(
  signal?: AbortSignal,
): Promise<{ view: DrawerView } | { unavailable: DrawerStatus }> {
  const response = await fetch('/api/drawer', { signal })
  if (response.status === 503) {
    const body = (await response.json()) as ApiError
    if (body.status) return { unavailable: body.status }
  }
  if (!response.ok) throw new Error(`The server answered ${response.status}`)
  return { view: (await response.json()) as DrawerView }
}

/**
 * Calls `onChange` when the drawer changes (see DrawerChanged), and after a lost
 * connection comes back, in case changes were missed. Returns a function that stops
 * listening. The browser reconnects by itself; iOS drops the connection in the background.
 */
export function watchDrawer(onChange: (event: DrawerChanged | null) => void): () => void {
  if (typeof EventSource === 'undefined') return () => {}
  const source = new EventSource('/api/events')
  let connected = false
  source.addEventListener('ready', () => {
    if (connected) onChange(null)
    connected = true
  })
  source.addEventListener('changed', (e) => {
    onChange(JSON.parse((e as MessageEvent<string>).data) as DrawerChanged)
  })
  return () => source.close()
}
