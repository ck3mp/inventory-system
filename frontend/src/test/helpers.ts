// Shared by the frontend's tests: the made-up sample drawer as the API serves it, and
// stand-ins for what jsdom lacks (matchMedia, EventSource, a server).

import { QueryClient } from '@tanstack/react-query'
import { createElement } from 'react'
import { cleanup, render, screen } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, vi } from 'vitest'
import App from '../App'
import type { DrawerView, Health } from '../api'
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
