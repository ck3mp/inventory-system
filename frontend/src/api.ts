// Talking to the backend. The API's types are generated from its OpenAPI description
// into api-types.ts: after changing the API, run `uv run python -m inventory.api.openapi`
// in the repo and `npm run api-types` here, and commit both files.

import type {
  AddBin,
  ApiError,
  BinUpdate,
  Change,
  DrawerStatus,
  DrawerView,
  Health,
  Improvement,
  MoveBin,
  SuggestRequest,
  Suggestions,
} from './api-types'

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

/** A request the server refused, with its error body (`error`, `detail`, `issues`, `lift`…). */
export class ApiFailure extends Error {
  readonly status: number
  readonly body: ApiError
  constructor(status: number, body: ApiError) {
    super(body.detail)
    this.name = 'ApiFailure'
    this.status = status
    this.body = body
  }
}

async function send<T>(method: string, url: string, body?: unknown, etag?: string): Promise<T> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (etag) headers['If-Match'] = `"${etag}"`
  const response = await fetch(url, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    let error: ApiError | null = null
    try {
      error = (await response.json()) as ApiError
    } catch {
      // not JSON: a proxy's error page, say
    }
    if (error?.error) throw new ApiFailure(response.status, error)
    throw new Error(`The server answered ${response.status}`)
  }
  return (await response.json()) as T
}

/**
 * How a change is sent: with the drawer's ETag, so it can't overwrite a version this page
 * hasn't seen, or as a dry run, which checks it and saves nothing.
 */
export type Send = { etag: string; dryRun?: false } | { etag?: string; dryRun: true }

function changeUrl(path: string, how: Send): string {
  return how.dryRun ? `${path}?dry_run=1` : path
}

export function addBin(bin: AddBin, how: Send): Promise<Change> {
  return send('POST', changeUrl('/api/bins', how), bin, how.etag)
}

export function updateBin(code: string, changes: BinUpdate, how: Send): Promise<Change> {
  return send('PATCH', changeUrl(`/api/bins/${code}`, how), changes, how.etag)
}

export function moveBin(code: string, to: MoveBin, how: Send): Promise<Change> {
  return send('POST', changeUrl(`/api/bins/${code}/move`, how), to, how.etag)
}

export function unplaceBin(code: string, how: Send): Promise<Change> {
  return send('POST', changeUrl(`/api/bins/${code}/unplace`, how), undefined, how.etag)
}

export function deleteBin(code: string, how: Send): Promise<Change> {
  return send('DELETE', changeUrl(`/api/bins/${code}`, how), undefined, how.etag)
}

export function renumber(how: Send): Promise<Change> {
  return send('POST', changeUrl('/api/renumber', how), undefined, how.etag)
}

/** Ranked spots for a new bin or one to move; `all` for every valid spot. */
export function suggest(request: SuggestRequest): Promise<Suggestions> {
  return send('POST', '/api/suggest', request)
}

/** Moves that would make the layout better, and the drawer's total. */
export async function getImprove(signal?: AbortSignal): Promise<Improvement> {
  const response = await fetch('/api/improve', { signal })
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ApiError | null
    if (body?.error) throw new ApiFailure(response.status, body)
    throw new Error(`The server answered ${response.status}`)
  }
  return (await response.json()) as Improvement
}
