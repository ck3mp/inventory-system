// Shared by the frontend's tests: the made-up sample drawer as the API serves it, and
// stand-ins for what jsdom lacks (matchMedia, EventSource, a server).

import { QueryClient } from '@tanstack/react-query'
import { createElement } from 'react'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, vi } from 'vitest'
import App from '../App'
import type { Change, DrawerView, Health, Spot } from '../api'
import { buildModel, type DrawerModel } from '../model'
import { routes } from '../routes'
import sample from './sample-view.json'

/**
 * GET /api/drawer for tests/fixtures/sample-drawer.json, written by
 * `uv run python -m inventory.api.openapi` (pytest checks it's up to date).
 */
export const SAMPLE = sample as unknown as DrawerView

export function sampleModel(): DrawerModel {
  return buildModel(SAMPLE)!
}

export const HEALTH: Health = {
  status: 'ok',
  version: '9.9.9',
  drawer: {
    path: '/data/drawer.json',
    state: 'ok',
    detail: null,
    errors: 0,
    warnings: 1,
    summary: SAMPLE.summary,
    read_at: SAMPLE.read_at,
  },
}

export function view(over: Partial<DrawerView> = {}): DrawerView {
  return { ...SAMPLE, ...over }
}

/** Answers /api/drawer with `drawer` and /api/health with HEALTH. */
export function serve(drawer: unknown, status = 200) {
  const fetch = vi.fn(async (url: string) =>
    url === '/api/health'
      ? new Response(JSON.stringify(HEALTH), { status: status === 502 ? 502 : 200 })
      : new Response(JSON.stringify(drawer), { status }),
  )
  vi.stubGlobal('fetch', fetch)
  return fetch
}

/** A request the app made, for tests to check. */
export interface Call {
  method: string
  url: string
  body: unknown
  headers: Record<string, string>
}

type Answer = [number, unknown] | undefined

/**
 * A stand-in server for changes: `answer` gives [status, body] for the requests a test
 * cares about, or a promise of it to keep a request waiting; /api/drawer answers with
 * `drawer()` (so a test can change it after a write) and /api/health with HEALTH.
 * Anything else is a 404.
 */
export function serveApi(answer: (call: Call) => Answer | Promise<Answer>, drawer: () => unknown = () => SAMPLE) {
  const calls: Call[] = []
  const fetch = vi.fn(async (url: string, init: RequestInit = {}) => {
    const call: Call = {
      method: init.method ?? 'GET',
      url,
      body: typeof init.body === 'string' ? JSON.parse(init.body) : undefined,
      headers: (init.headers ?? {}) as Record<string, string>,
    }
    calls.push(call)
    const found = await answer(call)
    if (found) return new Response(JSON.stringify(found[1]), { status: found[0] })
    if (url === '/api/health') return new Response(JSON.stringify(HEALTH))
    if (url === '/api/drawer') return new Response(JSON.stringify(drawer()))
    return new Response(JSON.stringify({ error: 'not_found', detail: `No answer for ${call.method} ${url}` }), { status: 404 })
  })
  vi.stubGlobal('fetch', fetch)
  return { fetch, calls, writes: () => calls.filter((c) => c.method !== 'GET' && !c.url.endsWith('dry_run=1') && c.url !== '/api/suggest') }
}

/** What the API answers to a change. */
export function change(over: Partial<Change> = {}): Change {
  return {
    dry_run: false,
    saved: true,
    summary: 'changed something',
    steps: [],
    renamed: {},
    warnings: [],
    etag: 'after',
    code: null,
    bin: null,
    ...over,
  }
}

/** A spot as /api/suggest gives it; `reason` is made from `where`, `how` and `covers`, as the server does. */
export function spot(over: Partial<Omit<Spot, 'reason'>> & Pick<Spot, 'placement'>): Spot {
  const made: Omit<Spot, 'reason'> = {
    kind: 'place',
    sits_on: [],
    covers: [],
    lifts: null,
    score: 1,
    score_parts: {},
    where: 'somewhere',
    how: 'on the drawer floor',
    ...over,
  }
  const covers = made.covers.length ? `; covers ${made.covers.join(', ')}` : ''
  return { ...made, reason: `${made.where}: ${made.how}${covers}` }
}

/** The sample drawer with one bin's code changed everywhere, the old one kept as a previous code. */
export function recoded(from: string, to: string): DrawerView {
  const next = JSON.parse(JSON.stringify(SAMPLE).replaceAll(`"${from}"`, `"${to}"`)) as DrawerView
  const bin = next.document.bins!.find((b) => b.code === to)!
  bin.category = to.replace(/\d+$/, '')
  bin.previous_codes = [...(bin.previous_codes ?? []), from]
  return { ...next, etag: `${SAMPLE.etag}-${to}` }
}

export function drawerFetches(fetch: ReturnType<typeof serve>) {
  return fetch.mock.calls.filter(([url]) => url === '/api/drawer').length
}

/** jsdom has no matchMedia; this one says whether the screen is a phone's. */
export function layout(phone: boolean) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('reduced-motion') ? false : phone,
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }))
}

/** jsdom has no EventSource; this one lets a test send events. */
export class FakeEventSource {
  static last: FakeEventSource | null = null
  listeners: Record<string, ((e: MessageEvent<string>) => void)[]> = {}
  closed = false
  url: string
  constructor(url: string) {
    this.url = url
    FakeEventSource.last = this
  }
  addEventListener(type: string, listener: (e: MessageEvent<string>) => void) {
    ;(this.listeners[type] ??= []).push(listener)
  }
  send(type: string, data: unknown) {
    const event = new MessageEvent(type, { data: JSON.stringify(data) })
    for (const listener of this.listeners[type] ?? []) listener(event)
  }
  close() {
    this.closed = true
  }
}

export function open(path = '/') {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const rendered = render(createElement(App, { router, client }))
  return { router, ...rendered }
}

/** Where the app is now, e.g. "/map?bin=W1". */
export function address(router: ReturnType<typeof open>['router']) {
  const { pathname, search } = router.state.location
  return pathname + search
}

/** A text field by its label, "(optional)" or not. */
export function field(name: string) {
  return screen.getByRole('textbox', { name: new RegExp(`^${name}\\s?(\\(optional\\))?$`) }) as HTMLInputElement
}

/** Types into a field as a person would, then leaves it. */
export function fill(name: string, value: string) {
  fireEvent.change(field(name), { target: { value } })
  fireEvent.blur(field(name))
}

/** Width, depth and height in a size field. */
export function fillSize(label: string, [width, depth, height]: [string, string, string]) {
  const boxes = within(screen.getByRole('group', { name: label })).getAllByRole('textbox')
  ;[width, depth, height].forEach((value, i) => fireEvent.change(boxes[i], { target: { value } }))
}

export function current(name: string) {
  return screen.getByRole('link', { name }).getAttribute('aria-current')
}

/** Desktop by default; each test file calls this once. */
export function setUp() {
  beforeEach(() => layout(false))
  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })
}
