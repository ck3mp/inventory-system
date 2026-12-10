import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { DrawerView, Health } from './api'

const SUMMARY = {
  bins: 36,
  placed: 35,
  unplaced: 1,
  volume_used: 201,
  volume_total: 384,
  free_cells: 2,
  grid: { cols: 12, rows: 8, levels: 4 },
}

const HEALTH: Health = {
  status: 'ok',
  version: '9.9.9',
  drawer: {
    path: '/data/drawer.json',
    state: 'ok',
    detail: null,
    errors: 0,
    warnings: 1,
    summary: SUMMARY,
    read_at: '2026-12-09T12:00:00+00:00',
  },
}

function view(over: Partial<DrawerView> = {}): DrawerView {
  return {
    etag: 'a',
    state: 'ok',
    detail: null,
    read_at: '2026-12-09T12:00:00+00:00',
    issues: [{ level: 'warning', code: 'Z9', message: 'Z9 has no home yet' }],
    summary: SUMMARY,
    document: {} as DrawerView['document'], // the placeholder doesn't read it
    derived: null,
    ...over,
  }
}

function error(message: string) {
  return { level: 'error' as const, code: 'B1', message }
}

// Answers /api/drawer with `drawer` and /api/health with HEALTH.
function serve(drawer: unknown, status = 200) {
  const fetch = vi.fn(async (url: string) =>
    url === '/api/health'
      ? new Response(JSON.stringify(HEALTH), { status: status === 502 ? 502 : 200 })
      : new Response(JSON.stringify(drawer), { status }),
  )
  vi.stubGlobal('fetch', fetch)
  return fetch
}

function drawerFetches(fetch: ReturnType<typeof serve>) {
  return fetch.mock.calls.filter(([url]) => url === '/api/drawer').length
}

// jsdom has no EventSource; this one lets a test send events.
class FakeEventSource {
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

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('placeholder page', () => {
  it('shows the drawer summary and the version', async () => {
    const fetch = serve(view())
    render(<App />)
    expect(await screen.findByText('Drawer file loaded')).toBeTruthy()
    expect(screen.getByText('36')).toBeTruthy()
    expect(screen.getByText('12 × 8 × 4')).toBeTruthy()
    expect(screen.getByText('1 bin with no home yet.')).toBeTruthy()
    expect(screen.getByText('/data/drawer.json')).toBeTruthy()
    expect(screen.getByText('Version 9.9.9')).toBeTruthy()
    // the drawer comes from /api/drawer, which checks the file; /api/health doesn't
    expect(drawerFetches(fetch)).toBe(1)
  })

  it('explains a missing drawer file', async () => {
    const detail = 'No drawer file at /data/drawer.json'
    const status = { ...HEALTH.drawer, state: 'missing', summary: null, detail, warnings: 0 }
    serve({ error: 'unavailable', detail, status }, 503)
    render(<App />)
    expect(await screen.findByText('No drawer file yet')).toBeTruthy()
    expect(screen.getByText(detail)).toBeTruthy()
  })

  it('says when the drawer is read-only because of errors', async () => {
    serve(view({ state: 'invalid', issues: [error('B1 overlaps B2'), error('B3 floats')] }))
    render(<App />)
    expect(await screen.findByText('Drawer file has errors')).toBeTruthy()
    expect(screen.getByText("2 errors found. The app stays read-only until they're fixed.")).toBeTruthy()
  })

  it('reloads when the drawer changes and says what changed', async () => {
    const fetch = serve(view())
    vi.stubGlobal('EventSource', FakeEventSource)
    const { unmount } = render(<App />)
    await screen.findByText('Drawer file loaded')
    const events = FakeEventSource.last!
    expect(events.url).toBe('/api/events')
    events.send('ready', { etag: 'a', state: 'ok' })
    expect(drawerFetches(fetch)).toBe(1) // the first ready is just the connection opening

    serve(view({ etag: 'b', summary: { ...SUMMARY, bins: 37 } }))
    act(() => {
      events.send('changed', {
        etag: 'b',
        state: 'ok',
        source: 'app',
        summary: 'added U5 USB-C cables at cols 9\u201310, rows 1\u20132, level 2',
        at: '2026-12-09T12:00:00+00:00',
      })
    })
    expect(await screen.findByText('37')).toBeTruthy()
    expect(screen.getByText(/Last change: added U5 USB-C cables/)).toBeTruthy()

    act(() => {
      events.send('changed', { etag: 'c', state: 'ok', source: 'outside', summary: null, at: '' })
    })
    expect(
      await screen.findByText('Last change: The drawer file was changed outside the app.'),
    ).toBeTruthy()
    unmount()
    expect(events.closed).toBe(true)
  })

  it('says when the server cannot be reached', async () => {
    serve({}, 502)
    render(<App />)
    expect(await screen.findByText("Can't reach the server")).toBeTruthy()
    expect(screen.getByText('The server answered 502')).toBeTruthy()
  })
})
