import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { Call } from '../test/helpers'
import { change, field, fillSize, layout, open, SAMPLE, serveApi, setUp, spot, view } from '../test/helpers'

// Adding a bin (F6): the details, then the best spots from the server (or no home yet),
// then the steps to put it in the real drawer.

setUp()

const SPOTS = [
  spot({
    placement: { col: 9, row: 1, level: 2, rotated: false },
    sits_on: ['M1'],
    where: 'cols 9–10, rows 1–2, level 2',
    how: 'on top of M1 Fuses & plug tops',
  }),
  spot({ placement: { col: 11, row: 4, level: 1, rotated: false }, score: 3, where: 'cols 11–12, rows 4–5, level 1' }),
  spot({
    placement: { col: 5, row: 3, level: 2, rotated: false },
    covers: ['N1'],
    score: 4,
    where: 'cols 5–6, rows 3–4, level 2',
    how: 'on top of N1 Patch cables',
  }),
]

const NEW = {
  name: 'USB-C hubs',
  short_name: null,
  category: 'U',
  usage: 2,
  size: { width: 2, depth: 2, height: 1 },
  compartments: null,
  contents: '',
  keywords: ['hub', 'dock'],
  notes: '',
}

function server() {
  return serveApi((call: Call) => {
    if (call.url === '/api/suggest') return [200, { spots: SPOTS }]
    if (call.url === '/api/bins?dry_run=1') {
      const { col } = (call.body as { placement: { col: number } }).placement
      return [200, change({ dry_run: true, saved: false, code: 'U5', steps: [`Put U5 at col ${col}`] })]
    }
    if (call.url === '/api/bins') {
      const at = (call.body as { placement?: { col: number } }).placement
      return [
        200,
        change({
          code: 'U5',
          summary: at ? `added U5 USB-C hubs at col ${at.col}` : 'added U5 USB-C hubs with no home',
          steps: at ? [`Put U5 at col ${at.col}`] : [],
        }),
      ]
    }
  })
}

async function details() {
  open('/add')
  fireEvent.change(await screen.findByRole('textbox', { name: 'Name' }), { target: { value: ' USB-C hubs ' } })
  fireEvent.change(screen.getByRole('combobox', { name: 'Category' }), { target: { value: 'U' } })
  fillSize('Size in grid units', ['2', '2', '1'])
  fireEvent.change(field('Keywords'), { target: { value: 'hub, dock' } })
}

describe('adding a bin', () => {
  it('says what is missing before looking for a spot', async () => {
    const api = server()
    open('/add')
    expect(await screen.findByRole('heading', { level: 1, name: 'Add a bin' })).toBeTruthy()
    expect(await screen.findByText('The drawer is 12 × 8, 4 levels deep.')).toBeTruthy()
    expect(screen.getByRole('radio', { name: 'Regular' }).getAttribute('aria-checked')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: 'Find a spot' }))
    expect(screen.getByText('Give it a name.')).toBeTruthy()
    expect(screen.getByText('Choose a category.')).toBeTruthy()
    expect(screen.getByText('Width, depth and height, each a whole number of grid units.')).toBeTruthy()
    expect(api.calls.filter((c) => c.method !== 'GET')).toEqual([])
  })

  it('offers “Empty spare” for the spares category only, and puts the usual usage back on leaving it', async () => {
    server()
    open('/add')
    const category = await screen.findByRole('combobox', { name: 'Category' })
    const usage = (name: string) => screen.queryByRole('radio', { name })
    expect(usage('Empty spare')).toBeNull()

    fireEvent.change(category, { target: { value: 'Z' } })
    expect(usage('Regular')!.getAttribute('aria-checked')).toBe('true')
    fireEvent.click(usage('Empty spare')!)
    expect(usage('Empty spare')!.getAttribute('aria-checked')).toBe('true')

    fireEvent.change(category, { target: { value: 'U' } })
    expect(usage('Empty spare')).toBeNull()
    expect(usage('Regular')!.getAttribute('aria-checked')).toBe('true')
  })

  it('chooses the usage with the arrow keys: nothing is saved until the end', async () => {
    server()
    open('/add')
    const regular = await screen.findByRole('radio', { name: 'Regular' })
    regular.focus()
    fireEvent.keyDown(regular, { key: 'ArrowRight' })
    const occasional = screen.getByRole('radio', { name: 'Occasional' })
    expect(occasional.getAttribute('aria-checked')).toBe('true')
    expect(document.activeElement).toBe(occasional)
  })

  it('offers the best spots, shows the steps for the chosen one and saves it there', async () => {
    const api = server()
    await details()
    fireEvent.click(screen.getByRole('button', { name: 'Find a spot' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Where should USB-C hubs go?' })).toBeTruthy()
    expect(screen.getByText('Data, USB & AV · 2 × 2 × 1')).toBeTruthy()
    expect(api.calls.find((c) => c.url === '/api/suggest')?.body).toEqual({
      size: { width: 2, depth: 2, height: 1 },
      usage: 2,
      category: 'U',
      all: true,
    })
    const options = within(await screen.findByRole('list', { name: 'Best spots' })).getAllByRole('button')
    expect(options.map((o) => o.textContent)).toEqual([
      '1Cols 9–10, rows 1–2, level 2On top of M1 Fuses & plug tops',
      '2Cols 11–12, rows 4–5, level 1On the drawer floor',
      '3Cols 5–6, rows 3–4, level 2On top of N1 Patch cablesCovers N1 (occasional)',
    ])
    // the best is chosen to start with, and the server's dry run gives the steps
    expect(options[0].getAttribute('aria-pressed')).toBe('true')
    const card = within(screen.getByRole('region', { name: 'In the drawer' }))
    expect(await card.findByText('Put U5 at col 9')).toBeTruthy()

    fireEvent.click(options[1])
    expect(await card.findByText('Put U5 at col 11')).toBeTruthy()
    expect(api.writes()).toEqual([]) // dry runs save nothing

    fireEvent.click(card.getByRole('button', { name: 'Put it here' }))
    expect(await screen.findByRole('heading', { name: 'U5 is saved' })).toBeTruthy()
    const [post] = api.writes()
    expect(post).toMatchObject({
      method: 'POST',
      url: '/api/bins',
      body: { ...NEW, placement: { col: 11, row: 4, level: 1, rotated: false } },
      headers: { 'If-Match': `"${SAMPLE.etag}"` },
    })
    expect(screen.getByText('Added U5 USB-C hubs at col 11.')).toBeTruthy()
    expect(screen.getByText('Now, in the drawer')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Show on the map' }).getAttribute('href')).toBe('/map?bin=U5')

    fireEvent.click(screen.getByRole('button', { name: 'Add another' }))
    expect(field('Name').value).toBe('')
  })

  it('keeps the details when going back from the spots', async () => {
    server()
    await details()
    fireEvent.click(screen.getByRole('button', { name: 'Find a spot' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Back to the details' }))
    expect(field('Name').value).toBe(' USB-C hubs ')
  })

  it('saves a bin with no home, from the details or from the spots', async () => {
    const api = server()
    await details()
    fireEvent.click(screen.getByRole('button', { name: 'Save with no home' }))
    expect(await screen.findByRole('heading', { name: 'U5 is saved' })).toBeTruthy()
    expect(api.writes()).toMatchObject([{ method: 'POST', url: '/api/bins', body: NEW }])
    expect(screen.queryByText('Now, in the drawer')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Add another' }))
    await details()
    fireEvent.click(screen.getByRole('button', { name: 'Find a spot' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Save with no home' }))
    expect(await screen.findByRole('heading', { name: 'U5 is saved' })).toBeTruthy()
    expect(api.writes()[1].body).toEqual(NEW)
  })

  it('says when nothing fits', async () => {
    serveApi((call) => (call.url === '/api/suggest' ? [200, { spots: [] }] : undefined))
    await details()
    fireEvent.click(screen.getByRole('button', { name: 'Find a spot' }))
    expect(await screen.findByText(/^Nothing fits a bin this size at the moment/)).toBeTruthy()
  })

  it('shows the steps before the spots on the iPhone', async () => {
    layout(true)
    server()
    await details()
    fireEvent.click(screen.getByRole('button', { name: 'Find a spot' }))
    const card = await screen.findByRole('region', { name: 'In the drawer' })
    const list = screen.getByRole('list', { name: 'Best spots' })
    expect(card.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    await waitFor(() => expect(within(card).getByText('Put U5 at col 9')).toBeTruthy())
  })

  it("can't add bins while the file has errors (F10)", async () => {
    serveApi(() => undefined, () => view({ state: 'invalid', issues: [{ level: 'error', code: 'B1', message: 'B1 floats' }] }))
    open('/add')
    expect(await screen.findByText('Bins can’t be added just now')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Find a spot' })).toBeNull()
  })
})
