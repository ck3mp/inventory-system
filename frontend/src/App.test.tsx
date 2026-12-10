import { QueryClient } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import type { Bin, Derived, Document, DrawerView, Health } from './api'
import { routes } from './routes'

const GRID = { cols: 12, rows: 8, levels: 4 }

const SUMMARY = {
  bins: 3,
  placed: 2,
  unplaced: 1,
  volume_used: 201,
  volume_total: 384,
  free_cells: 2,
  grid: GRID,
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

function bin(code: string, category: string): Bin {
  return { code, name: `Bin ${code}`, category, size: { width: 1, depth: 1, height: 1 }, placement: null }
}

const DOCUMENT: Document = {
  schema_version: 1,
  drawers: [{ id: 'main', name: 'Sample drawer', grid: GRID }],
  categories: [
    { id: 'W', name: 'Wires & cable', fill: '#ffd9b3', ink: '#b45309' },
    { id: 'B', name: 'Batteries', fill: '#cfe2ff' },
  ],
  usage_tiers: [{ tier: 1, name: 'Most used', weight: 4 }],
  bins: [bin('W1', 'W'), bin('W2', 'W'), bin('B1', 'B')],
}

const DERIVED = {
  drawer: { id: 'main', name: 'Sample drawer', ...GRID },
  bins: {},
  levels: [],
  free_cells: [],
  volume: { used: 201, total: 384 },
  counts: { bins: 3, placed: 2, unplaced: 1, on_top: 2, buried: 0 },
} as Derived

function view(over: Partial<DrawerView> = {}): DrawerView {
  return {
    etag: 'a',
    state: 'ok',
    detail: null,
    read_at: '2026-12-09T12:00:00+00:00',
    issues: [{ level: 'warning', code: 'B1', message: 'B1 has no home yet' }],
    summary: SUMMARY,
    document: DOCUMENT,
    derived: DERIVED,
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

// jsdom has no matchMedia; this one says whether the screen is a phone's.
function layout(phone: boolean) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: phone,
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }))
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

function open(path = '/') {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const rendered = render(<App router={router} client={client} />)
  return { router, ...rendered }
}

function current(name: string) {
  return screen.getByRole('link', { name }).getAttribute('aria-current')
}

beforeEach(() => layout(false))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('layout', () => {
  it('opens on the map on desktop, with the sidebar and the drawer in the top bar', async () => {
    serve(view())
    const { router } = open('/')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(await within(nav).findByText('Sample drawer')).toBeTruthy()
    expect(within(nav).getByText('12 × 8 × 4')).toBeTruthy()
    expect(router.state.location.pathname).toBe('/map')
    expect(screen.getByRole('heading', { level: 1, name: 'Map' })).toBeTruthy()
    expect(within(nav).getAllByRole('link').map((a) => a.textContent)).toEqual([
      'Map',
      'Levels',
      'Bins',
      'Add',
      'Improve',
    ])
    expect(current('Map')).toBe('page')
    expect(current('Bins')).toBeNull()
    expect(screen.getByText(/of the space used/).closest('p')!.textContent).toBe(
      '3 bins2 on top0 buried52% of the space used',
    )
    expect(await within(nav).findByText('Version 9.9.9')).toBeTruthy()
  })

  it('opens on Find on the iPhone, with the tab bar', async () => {
    layout(true)
    serve(view())
    const { router } = open('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'Find' })).toBeTruthy()
    expect(router.state.location.pathname).toBe('/find')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(within(nav).getAllByRole('link').map((a) => a.textContent)).toEqual([
      'Find',
      'Map',
      'Bins',
      'Add',
    ])
    expect(current('Find')).toBe('page')
    expect(screen.queryByText(/of the space used/)).toBeNull() // no top bar
    expect(await screen.findByText('Sample drawer · 3 bins')).toBeTruthy()
  })

  it('counts the levels as part of the Map tab on the iPhone', async () => {
    layout(true)
    serve(view())
    open('/levels/2')
    expect(await screen.findByRole('heading', { level: 1, name: 'Levels' })).toBeTruthy()
    expect(current('Map')).toBe('page')
  })

  it('moves between screens from the sidebar', async () => {
    const fetch = serve(view())
    open('/map')
    await screen.findByText('Wires & cable')
    fireEvent.click(screen.getByRole('link', { name: 'Bins' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Bins' })).toBeTruthy()
    expect(current('Bins')).toBe('page')
    expect(current('Map')).toBeNull()
    // every screen reads the same cached drawer: moving around doesn't fetch it again
    expect(drawerFetches(fetch)).toBe(1)
  })

  it('has a page for addresses that lead nowhere', async () => {
    serve(view())
    open('/nowhere')
    expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Go to the start' }).getAttribute('href')).toBe('/')
  })
})

describe('map overview', () => {
  it('shows the drawer in numbers and its categories in their colours', async () => {
    serve(view())
    open('/map')
    expect(await screen.findByText('Wires & cable')).toBeTruthy()
    const main = within(screen.getByRole('main'))
    expect(main.getByText('52%')).toBeTruthy()
    expect(main.getByText('2 bins')).toBeTruthy()
    expect(main.getByText('1 bin')).toBeTruthy()
    const badge = main.getByText('W')
    expect(badge.getAttribute('data-cat')).toBe('W')
    expect(badge.style.getPropertyValue('--cat-fill')).toBe('#ffd9b3')
    expect(badge.style.getPropertyValue('--cat-ink')).toBe('#b45309')
    // a category without an ink colour gets one from its fill (tokens.css)
    expect(screen.getByText('B').style.getPropertyValue('--cat-ink')).toBe('')
  })

  it('shows placeholders while the drawer loads', () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    open('/map')
    expect(screen.getByLabelText('Loading the drawer').getAttribute('aria-busy')).toBe('true')
  })
})

describe('drawer status', () => {
  it('explains a missing drawer file', async () => {
    const detail = 'No drawer file at /data/drawer.json'
    const status = { ...HEALTH.drawer, state: 'missing', summary: null, detail, warnings: 0 }
    serve({ error: 'unavailable', detail, status }, 503)
    open('/map')
    expect(await screen.findByText('No drawer file yet')).toBeTruthy()
    expect(screen.getByText(detail)).toBeTruthy()
    expect(screen.getByText('Nothing to show yet')).toBeTruthy()
  })

  it('says when the drawer is read-only because of errors', async () => {
    serve(view({ state: 'invalid', issues: [error('B1 overlaps B2'), error('B3 floats')] }))
    open('/map')
    expect(await screen.findByText('Drawer file has errors')).toBeTruthy()
    expect(screen.getByText("2 errors found. The app stays read-only until they're fixed.")).toBeTruthy()
  })

  it('says nothing when all is well', async () => {
    serve(view())
    open('/map')
    await screen.findByText('Wires & cable')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(screen.queryByText(/Drawer file/)).toBeNull()
  })

  it('says when the server cannot be reached, and tries again', async () => {
    const fetch = serve({}, 502)
    open('/map')
    expect(await screen.findByText("Can't reach the server")).toBeTruthy()
    expect(screen.getByText('The server answered 502')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    await vi.waitFor(() => expect(drawerFetches(fetch)).toBe(2))
  })
})

describe('keeping up to date', () => {
  it('refetches when the drawer changes and says what changed', async () => {
    const fetch = serve(view())
    vi.stubGlobal('EventSource', FakeEventSource)
    const { unmount } = open('/map')
    await screen.findByText('Wires & cable')
    const events = FakeEventSource.last!
    expect(events.url).toBe('/api/events')
    events.send('ready', { etag: 'a', state: 'ok' })
    expect(drawerFetches(fetch)).toBe(1) // the first ready is just the connection opening

    serve(view({ etag: 'b', document: { ...DOCUMENT, bins: [...DOCUMENT.bins, bin('W3', 'W')] } }))
    act(() => {
      events.send('changed', {
        etag: 'b',
        state: 'ok',
        source: 'app',
        summary: 'added W3 Bin W3 at cols 9–10, rows 1–2, level 2',
        at: '2026-12-09T12:00:00+00:00',
      })
    })
    expect(await screen.findByText('3 bins')).toBeTruthy()
    expect(screen.getByText('Added W3 Bin W3 at cols 9–10, rows 1–2, level 2')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }))
    expect(screen.queryByText(/Added W3/)).toBeNull()

    act(() => {
      events.send('changed', { etag: 'c', state: 'ok', source: 'outside', summary: null, at: '' })
    })
    expect(await screen.findByText('The drawer file was changed outside the app.')).toBeTruthy()
    unmount()
    expect(events.closed).toBe(true)
  })

  it("doesn't refetch or announce a change this tab already has", async () => {
    const fetch = serve(view())
    vi.stubGlobal('EventSource', FakeEventSource)
    open('/map')
    await screen.findByText('Wires & cable')
    act(() => {
      FakeEventSource.last!.send('changed', { etag: 'a', state: 'ok', source: 'app', summary: 'moved W1', at: '' })
    })
    expect(drawerFetches(fetch)).toBe(1)
    expect(screen.queryByText('Moved W1')).toBeNull()
  })

  it('refetches after a lost live connection comes back', async () => {
    const fetch = serve(view())
    vi.stubGlobal('EventSource', FakeEventSource)
    open('/map')
    await screen.findByText('Wires & cable')
    const events = FakeEventSource.last!
    events.send('ready', { etag: 'a', state: 'ok' })
    act(() => events.send('ready', { etag: 'a', state: 'ok' }))
    await vi.waitFor(() => expect(drawerFetches(fetch)).toBe(2))
  })

  it('refetches when the app comes back to the foreground', async () => {
    const fetch = serve(view())
    open('/map')
    await screen.findByText('Wires & cable')
    act(() => {
      window.dispatchEvent(new Event('visibilitychange'))
    })
    await vi.waitFor(() => expect(drawerFetches(fetch)).toBe(2))
  })
})
