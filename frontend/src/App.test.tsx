import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { Health } from './api'

function health(drawer: Partial<Health['drawer']>): Health {
  return {
    status: 'ok',
    version: '9.9.9',
    drawer: {
      path: '/data/drawer.json',
      state: 'ok',
      detail: null,
      errors: 0,
      warnings: 0,
      summary: {
        bins: 36,
        placed: 35,
        unplaced: 1,
        volume_used: 201,
        volume_total: 384,
        free_cells: 2,
        grid: { cols: 12, rows: 8, levels: 4 },
      },
      read_at: '2026-12-09T12:00:00+00:00',
      ...drawer,
    },
  }
}

function serve(body: unknown, status = 200) {
  const fetch = vi.fn(async () => new Response(JSON.stringify(body), { status }))
  vi.stubGlobal('fetch', fetch)
  return fetch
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
    serve(health({}))
    render(<App />)
    expect(await screen.findByText('Drawer file loaded')).toBeTruthy()
    expect(screen.getByText('36')).toBeTruthy()
    expect(screen.getByText('12 × 8 × 4')).toBeTruthy()
    expect(screen.getByText('1 bin with no home yet.')).toBeTruthy()
    expect(screen.getByText('Version 9.9.9')).toBeTruthy()
  })

  it('explains a missing drawer file', async () => {
    serve(health({ state: 'missing', summary: null, detail: 'No drawer file at /data/drawer.json' }))
    render(<App />)
    expect(await screen.findByText('No drawer file yet')).toBeTruthy()
    expect(screen.getByText('No drawer file at /data/drawer.json')).toBeTruthy()
  })

  it('says when the drawer is read-only because of errors', async () => {
    serve(health({ state: 'invalid', errors: 2 }))
    render(<App />)
    expect(await screen.findByText('Drawer file has errors')).toBeTruthy()
    expect(screen.getByText("2 errors found. The app stays read-only until they're fixed.")).toBeTruthy()
  })

  it('reloads when the drawer changes and says what changed', async () => {
    const fetch = serve(health({}))
    vi.stubGlobal('EventSource', FakeEventSource)
    const { unmount } = render(<App />)
    await screen.findByText('Drawer file loaded')
    const events = FakeEventSource.last!
    expect(events.url).toBe('/api/events')
    events.send('ready', { etag: 'a', state: 'ok' })
    expect(fetch).toHaveBeenCalledTimes(1) // the first ready is just the connection opening

    serve(health({ summary: { ...health({}).drawer.summary!, bins: 37 } }))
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
