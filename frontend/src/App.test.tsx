import { act, fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import {
  change,
  current,
  drawerFetches,
  FakeEventSource,
  fill,
  HEALTH,
  layout,
  open,
  SAMPLE,
  serve,
  serveApi,
  setUp,
  view,
} from './test/helpers'

// The frame around the screens: layouts, the drawer's status and live updates. Each
// screen has its own tests next to it.

setUp()

const mapShown = () => screen.findByRole('group', { name: 'Drawer map from above' })

function error(message: string) {
  return { level: 'error' as const, code: 'B1', message }
}

describe('layout', () => {
  it('opens on the map on desktop, with the sidebar and the drawer in the top bar', async () => {
    serve(view())
    const { router } = open('/')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(await within(nav).findByText('Sample drawer')).toBeTruthy()
    expect(within(nav).getByText('12 × 8 × 4')).toBeTruthy()
    expect(router.state.location.pathname).toBe('/map')
    expect(screen.getByRole('heading', { level: 1, name: 'From above' })).toBeTruthy()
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
      '36 bins22 on top13 buried52% of the space used',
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
    expect(await screen.findByText('Sample drawer · 36 bins')).toBeTruthy()
  })

  it('counts the levels as part of the Map tab on the iPhone', async () => {
    layout(true)
    serve(view())
    open('/levels/2')
    expect(await screen.findByText('Level 2 of 4 · 12 × 8 × 4')).toBeTruthy()
    expect(screen.getByRole('heading', { level: 1, name: 'Map' })).toBeTruthy()
    expect(current('Map')).toBe('page')
  })

  it('moves between screens from the sidebar', async () => {
    const fetch = serve(view())
    open('/map')
    await mapShown()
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

describe('drawer status', () => {
  it('explains a missing drawer file', async () => {
    const detail = 'No drawer file at /data/drawer.json'
    const status = { ...HEALTH.drawer, state: 'missing', summary: null, detail, warnings: 0 }
    serve({ error: 'unavailable', detail, status }, 503)
    open('/map')
    expect(await screen.findByText('No drawer file yet')).toBeTruthy()
    expect(screen.getByText(detail)).toBeTruthy()
    expect(screen.getByText("The map can't be drawn")).toBeTruthy()
  })

  it('lists the errors when the file breaks the rules, and nothing can be changed (F10)', async () => {
    serve(view({ state: 'invalid', issues: [error('B1 overlaps B2'), error('B3 floats')] }))
    open('/map?bin=W1')
    expect(await screen.findByText('Drawer file has errors')).toBeTruthy()
    // the way out is a backup: the file is never corrected by hand
    expect(
      screen.getByText('2 errors found. You can look around, but nothing can be changed until the file is fixed: restore a backup, then reload the page.'),
    ).toBeTruthy()
    const errors = within(screen.getByRole('list', { name: 'Errors in the drawer file' }))
    expect(errors.getAllByRole('listitem').map((li) => li.textContent)).toEqual(['B1: B1 overlaps B2', 'B1: B3 floats'])
    // read-only: no editing, and the actions are off
    const details = within(screen.getByRole('complementary', { name: 'Bin details' }))
    expect(details.queryByRole('button', { name: 'Edit W1' })).toBeNull()
    expect((details.getByRole('button', { name: 'Delete' }) as HTMLButtonElement).disabled).toBe(true)
    expect((details.getByRole('button', { name: 'Move' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('says nothing when all is well', async () => {
    serve(view())
    open('/map')
    await mapShown()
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
    await mapShown()
    const events = FakeEventSource.last!
    expect(events.url).toBe('/api/events')
    events.send('ready', { etag: 'a', state: 'ok' })
    expect(drawerFetches(fetch)).toBe(1) // the first ready is just the connection opening

    const derived = SAMPLE.derived!
    serve(view({ etag: 'b', derived: { ...derived, counts: { ...derived.counts, bins: 37 } } }))
    act(() => {
      events.send('changed', {
        etag: 'b',
        state: 'ok',
        source: 'app',
        summary: 'added W3 Bin W3 at cols 9–10, rows 1–2, level 2',
        at: '2026-12-09T12:00:00+00:00',
      })
    })
    expect(await screen.findByText('37')).toBeTruthy()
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
    await mapShown()
    act(() => {
      FakeEventSource.last!.send('changed', { etag: SAMPLE.etag, state: 'ok', source: 'app', summary: 'moved W1', at: '' })
    })
    expect(drawerFetches(fetch)).toBe(1)
    expect(screen.queryByText('Moved W1')).toBeNull()
  })

  // The server announces a change before it answers the request that made it, so the
  // live update for a save reaches the page before the page knows what it saved.
  const live = (etag: string, summary: string) =>
    FakeEventSource.last!.send('changed', { etag, state: 'ok', source: 'app', summary, at: '' })

  it("doesn't announce a change this page is making, or fetch the drawer twice for it", async () => {
    vi.stubGlobal('EventSource', FakeEventSource)
    let drawer = view()
    const server = serveApi(
      (call) => {
        if (call.method !== 'PATCH') return
        drawer = view({ etag: 'saved' })
        live('saved', 'changed the notes of W1 Hook-up wire')
        return [200, change({ etag: 'saved', summary: 'changed the notes of W1 Hook-up wire' })]
      },
      () => drawer,
    )
    open('/map?bin=W1')
    fireEvent.click(await screen.findByRole('button', { name: 'Edit W1' }))
    fill('Notes', 'Top shelf')
    expect(await screen.findByText('Saved')).toBeTruthy()
    expect(drawerFetches(server.fetch)).toBe(2) // when the page opened, and once after the save
    expect(screen.queryByText(/^Changed the notes/)).toBeNull()
  })

  it('still announces a change from another device that arrives while its own is being saved', async () => {
    vi.stubGlobal('EventSource', FakeEventSource)
    let drawer = view()
    serveApi(
      (call) => {
        if (call.method !== 'PATCH') return
        drawer = view({ etag: 'theirs' })
        live('saved', 'changed the notes of W1 Hook-up wire')
        live('theirs', 'moved X3 Magnets to col 1, row 8, level 1')
        return [200, change({ etag: 'saved', summary: 'changed the notes of W1 Hook-up wire' })]
      },
      () => drawer,
    )
    open('/map?bin=W1')
    fireEvent.click(await screen.findByRole('button', { name: 'Edit W1' }))
    fill('Notes', 'Top shelf')
    expect(await screen.findByText('Moved X3 Magnets to col 1, row 8, level 1')).toBeTruthy()
    expect(screen.queryByText(/^Changed the notes/)).toBeNull()
  })

  it('refetches after a lost live connection comes back', async () => {
    const fetch = serve(view())
    vi.stubGlobal('EventSource', FakeEventSource)
    open('/map')
    await mapShown()
    const events = FakeEventSource.last!
    events.send('ready', { etag: 'a', state: 'ok' })
    act(() => events.send('ready', { etag: 'a', state: 'ok' }))
    await vi.waitFor(() => expect(drawerFetches(fetch)).toBe(2))
  })

  it('refetches when the app comes back to the foreground', async () => {
    const fetch = serve(view())
    open('/map')
    await mapShown()
    act(() => {
      window.dispatchEvent(new Event('visibilitychange'))
    })
    await vi.waitFor(() => expect(drawerFetches(fetch)).toBe(2))
  })
})
