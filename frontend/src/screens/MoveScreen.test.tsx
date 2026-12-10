import { act, fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { Call } from '../test/helpers'
import { change, open, SAMPLE, serveApi, setUp, spot } from '../test/helpers'

// Moving a bin (F7): the same choices as adding one, by the best spots or by hand. A bin
// with others on top says which to move first.

setUp()

const at = (col: number, row: number, level: number, score: number) =>
  spot({ placement: { col, row, level, rotated: false }, score, where: `col ${col}, row ${row}, level ${level}`, how: 'on top of N1 Patch cables' })

// X3 is at col 9, row 7, level 2; the server leaves that spot out.
const SPOTS = [at(5, 3, 2, 1), at(7, 3, 2, 2), at(5, 5, 2, 3)]

function server(code = 'X3') {
  return serveApi((call: Call) => {
    if (call.url === '/api/suggest') return [200, { spots: SPOTS }]
    const placement = (call.body as { placement?: { col: number; row: number } } | undefined)?.placement
    if (call.url === `/api/bins/${code}/move?dry_run=1`) {
      return [200, change({ dry_run: true, saved: false, steps: [`Put ${code} at col ${placement!.col}, row ${placement!.row}`] })]
    }
    if (call.url === `/api/bins/${code}/move`) {
      return [200, change({ code, summary: `moved ${code} to col ${placement!.col}`, steps: [`Put ${code} at col ${placement!.col}`] })]
    }
  })
}

const card = () => within(screen.getByRole('region', { name: 'In the drawer' }))

describe('moving a bin', () => {
  it('offers the best spots, and moves it', async () => {
    const api = server()
    open('/move/X3')
    expect(await screen.findByRole('heading', { level: 1, name: 'Move X3 Magnets' })).toBeTruthy()
    expect(screen.getByText('Now at cols 9–10 · rows 7–8 · level 2')).toBeTruthy()
    expect(api.calls.find((c) => c.url === '/api/suggest')?.body).toEqual({ move: 'X3', all: true })
    const options = within(await screen.findByRole('list', { name: 'Best spots' })).getAllByRole('button')
    expect(options.map((o) => o.textContent!.split('Col')[0])).toEqual(['1', '2', '3'])
    expect(options[0].textContent).toBe('1Col 5, row 3, level 2On top of N1 Patch cables')
    expect(await card().findByText('Put X3 at col 5, row 3')).toBeTruthy()

    fireEvent.click(card().getByRole('button', { name: 'Move X3 here' }))
    expect(await screen.findByRole('heading', { name: 'X3 is saved' })).toBeTruthy()
    expect(api.writes()).toMatchObject([
      {
        method: 'POST',
        url: '/api/bins/X3/move',
        body: { placement: { col: 5, row: 3, level: 2, rotated: false } },
        headers: { 'If-Match': `"${SAMPLE.etag}"` },
      },
    ])
    expect(screen.getByRole('link', { name: 'Show on the map' }).getAttribute('href')).toBe('/map?bin=X3')
  })

  it('places it by hand: it starts at the chosen spot, and the buttons move it to the next spot', async () => {
    const api = server()
    open('/move/X3')
    await screen.findByRole('list', { name: 'Best spots' })
    fireEvent.click(screen.getByRole('radio', { name: 'Place it myself' }))
    expect(screen.getByText(/^Click or drag on the map/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Turn it' })).toBeNull() // square: turning changes nothing
    expect(await card().findByText('Put X3 at col 5, row 3')).toBeTruthy()

    const pad = within(screen.getByRole('group', { name: 'Move it' }))
    fireEvent.click(pad.getByRole('button', { name: 'Right' }))
    expect(await card().findByText('Put X3 at col 7, row 3')).toBeTruthy()
    fireEvent.click(pad.getByRole('button', { name: 'Right' })) // nothing further right: it stays
    fireEvent.click(pad.getByRole('button', { name: 'Left' }))
    fireEvent.click(pad.getByRole('button', { name: 'Towards the back' }))
    expect(await card().findByText('Put X3 at col 5, row 5')).toBeTruthy()

    // the map takes the arrow keys too, and Enter puts it there
    const map = screen.getByRole('application', { name: /^Place X3/ })
    fireEvent.keyDown(map, { key: 'ArrowDown' })
    expect(await card().findByText('Put X3 at col 5, row 3')).toBeTruthy()
    fireEvent.keyDown(map, { key: 'Enter' })
    expect(await screen.findByRole('heading', { name: 'X3 is saved' })).toBeTruthy()
    expect(api.writes()[0].body).toEqual({ placement: { col: 5, row: 3, level: 2, rotated: false } })
  })

  async function byHand() {
    open('/move/X3')
    await screen.findByRole('list', { name: 'Best spots' })
    fireEvent.click(screen.getByRole('radio', { name: 'Place it myself' }))
    return screen.getByRole('application', { name: /^Place X3/ })
  }

  it('leaves keys held with Command, Control or Option to the browser', async () => {
    const api = server()
    const map = await byHand()
    expect(await card().findByText('Put X3 at col 5, row 3')).toBeTruthy()
    for (const held of [{ metaKey: true }, { ctrlKey: true }, { altKey: true }]) {
      // fireEvent says whether the key was left alone (not prevented)
      for (const key of ['ArrowRight', 'r', 'Enter']) expect(fireEvent.keyDown(map, { key, ...held })).toBe(true)
    }
    await new Promise((soon) => setTimeout(soon))
    expect(card().getByText('Put X3 at col 5, row 3')).toBeTruthy()
    expect(api.writes()).toEqual([])
    expect(fireEvent.keyDown(map, { key: 'ArrowRight' })).toBe(false)
    expect(await card().findByText('Put X3 at col 7, row 3')).toBeTruthy()
  })

  it('saves once when Enter is pressed twice', async () => {
    const api = server()
    const map = await byHand()
    await card().findByText('Put X3 at col 5, row 3')
    // both before the page has drawn that it's saving
    act(() => {
      fireEvent.keyDown(map, { key: 'Enter' })
      fireEvent.keyDown(map, { key: 'Enter' })
    })
    expect(await screen.findByRole('heading', { name: 'X3 is saved' })).toBeTruthy()
    expect(api.writes()).toHaveLength(1)
  })

  it("doesn't save with Enter a spot the server has refused", async () => {
    const api = serveApi((call) => {
      if (call.url === '/api/suggest') return [200, { spots: SPOTS }]
      if (call.url.endsWith('dry_run=1')) return [422, { error: 'blocked', detail: 'Lift X3 first', lift: [['X3']] }]
    })
    const map = await byHand()
    expect((await card().findByRole('alert')).textContent).toBe('Lift X3 first')
    expect((card().getByRole('button', { name: 'Move X3 here' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.keyDown(map, { key: 'Enter' })
    await new Promise((soon) => setTimeout(soon))
    expect(api.writes()).toEqual([])
  })

  it('says which bins to move first, and comes back afterwards', async () => {
    server('M4')
    open('/move/M2')
    expect(await screen.findByRole('heading', { name: 'Bins are on top of M2' })).toBeTruthy()
    expect(screen.getByText('To move Power bricks, lift M4, then M3 first, and find them somewhere else to go.')).toBeTruthy()
    const first = screen.getByRole('link', { name: 'Move M4 first' })
    expect(first.getAttribute('href')).toBe('/move/M4?then=M2')
    expect(screen.getByRole('link', { name: 'Cancel' }).getAttribute('href')).toBe('/map?bin=M2')

    fireEvent.click(first)
    await screen.findByRole('list', { name: 'Best spots' })
    fireEvent.click(await card().findByRole('button', { name: 'Move M4 here' }))
    expect((await screen.findByRole('link', { name: 'Now move M2' })).getAttribute('href')).toBe('/move/M2')
  })

  it('finds a bin by an old code', async () => {
    server()
    open('/move/U4')
    expect(await screen.findByRole('heading', { level: 1, name: 'Move U3 USB sticks' })).toBeTruthy()
  })

  it('says when there is no such bin', async () => {
    server()
    open('/move/Q9')
    expect(await screen.findByText('There’s no bin Q9')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'See every bin' }).getAttribute('href')).toBe('/bins')
  })

  it('shows why a spot was refused', async () => {
    serveApi((call) => {
      if (call.url === '/api/suggest') return [200, { spots: SPOTS }]
      if (call.url.endsWith('dry_run=1')) return [200, change({ dry_run: true, saved: false, steps: ['Put it there'] })]
      if (call.method === 'POST') return [422, { error: 'blocked', detail: 'Lift X3 first', lift: [['X3']] }]
    })
    open('/move/X3')
    await screen.findByRole('list', { name: 'Best spots' })
    fireEvent.click(card().getByRole('button', { name: 'Move X3 here' }))
    expect((await screen.findByRole('alert')).textContent).toBe('Lift X3 first')
    expect(screen.queryByRole('heading', { name: 'X3 is saved' })).toBeNull()
  })
})
