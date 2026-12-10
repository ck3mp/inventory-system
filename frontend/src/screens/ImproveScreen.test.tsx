import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { ImproveMove, Improvement } from '../api'
import { address, change, layout, open, SAMPLE, serveApi, setUp, spot } from '../test/helpers'

// Improve (F9): the drawer's score, and the moves that would lower it, biggest gain first.
// Applying one is an ordinary move, and the list is worked out again.

setUp()

const parts = { front: 0, hidden: 0, apart: 0, height: 0 }

function move(code: string, gain: number, col: number, over: Partial<ImproveMove> = {}): ImproveMove {
  return {
    code,
    gain,
    total: 586.3 - gain,
    parts,
    why: [],
    spot: spot({ placement: { col, row: 4, level: 1, rotated: false }, where: `cols ${col}–${col + 1}, rows 4–5, level 1` }),
    summary: `move ${code} to col ${col}`,
    steps: [`Lift ${code} out`, `Put it at col ${col}`],
    ...over,
  }
}

const MOVES = [
  move('X3', 30.25, 11, { why: ['nearer the front', 'no longer on top of X2'] }),
  move('N4', 5, 5, {
    why: ['next to other Networking bins'],
    spot: spot({
      placement: { col: 5, row: 3, level: 2, rotated: false },
      covers: ['N1'],
      where: 'col 5, row 3, level 2',
      how: 'on top of N1 Patch cables',
    }),
  }),
]

const improvement = (moves = MOVES, etag = SAMPLE.etag): Improvement => ({ etag, total: 586.3, parts, moves })

function server(moves = MOVES) {
  return serveApi((call) => {
    if (call.url === '/api/improve') return [200, improvement(moves)]
    if (call.method === 'POST') return [200, change({ code: 'N4', summary: 'moved N4 RJ45 plugs to col 5, row 3, level 2' })]
  })
}

describe('improving the layout', () => {
  it('lists the moves, biggest gain first, and shows the first on the map', async () => {
    server()
    open('/improve')
    const list = within(await screen.findByRole('list', { name: 'Moves' }))
    expect(screen.getByText('Drawer score').textContent).toBe('Drawer score 586.3 · lower is better')
    expect(screen.getByText(/would sit better somewhere else/).textContent).toMatch(/^2 bins would sit better/)
    const buttons = list.getAllByRole('button')
    expect(buttons.map((b) => b.textContent)).toEqual([
      'X3MagnetsNearer the front−30.3',
      'N4RJ45 plugsNext to other Networking bins−5.0',
    ])
    expect(buttons[0].getAttribute('aria-pressed')).toBe('true')

    const card = within(screen.getByRole('region', { name: 'Move X3' }))
    expect(card.getByText('To cols 11–12, rows 4–5, level 1')).toBeTruthy()
    expect(card.getByText('Better because it’s nearer the front and no longer on top of X2.')).toBeTruthy()
    expect(within(card.getByRole('list', { name: 'In the drawer' })).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'Lift X3 out',
      'Put it at col 11',
    ])
    // drawn on the map for the eye; the card says the same in words
    expect(document.querySelector('[data-kind="chosen"]')?.textContent).toBe('X3 goes here')
  })

  it('applies a move, says what it did to the score, and works the list out again', async () => {
    const api = server()
    const { router } = open('/improve')
    const list = within(await screen.findByRole('list', { name: 'Moves' }))
    fireEvent.click(list.getByRole('button', { name: /^N4/ }))
    expect(address(router)).toBe('/improve?bin=N4')
    const card = within(screen.getByRole('region', { name: 'Move N4' }))
    expect(card.getByText('Covers N1 (occasional).')).toBeTruthy()

    fireEvent.click(card.getByRole('button', { name: 'Apply this move' }))
    expect(await screen.findByText('Moved N4 RJ45 plugs to col 5, row 3, level 2. Score 586.3 → 581.3.')).toBeTruthy()
    expect(api.writes()).toMatchObject([
      {
        method: 'POST',
        url: '/api/bins/N4/move',
        body: { placement: { col: 5, row: 3, level: 2, rotated: false } },
        headers: { 'If-Match': `"${SAMPLE.etag}"` },
      },
    ])
    expect(address(router)).toBe('/improve')
    await waitFor(() => expect(api.calls.filter((c) => c.url === '/api/improve')).toHaveLength(2))
  })

  it('sends a move with the ETag of the drawer its list was worked out for, and fetches the list again if that has changed', async () => {
    let lists = 0
    const api = serveApi((call) => {
      if (call.url === '/api/improve') return [200, improvement(MOVES, ++lists === 1 ? 'for-an-older-drawer' : SAMPLE.etag)]
      if (call.method === 'POST') return [409, { error: 'stale', detail: 'The drawer has changed', etag: SAMPLE.etag }]
    })
    open('/improve')
    const card = within(await screen.findByRole('region', { name: 'Move X3' }))
    fireEvent.click(card.getByRole('button', { name: 'Apply this move' }))
    expect((await screen.findByRole('alert')).textContent).toMatch(/^The drawer was changed somewhere else\./)
    expect(api.writes()[0].headers['If-Match']).toBe('"for-an-older-drawer"')
    await waitFor(() => expect(lists).toBe(2))
  })

  it('waits for the new list after a move before offering the next one', async () => {
    let release = () => {}
    const held = new Promise<void>((resolve) => (release = resolve))
    let lists = 0
    serveApi(async (call) => {
      if (call.url === '/api/improve') {
        if (++lists === 1) return [200, improvement()]
        await held
        return [200, improvement([MOVES[1]])]
      }
      if (call.method === 'POST') return [200, change({ code: 'X3', summary: 'moved X3 Magnets to col 11, row 4, level 1' })]
    })
    open('/improve')
    const first = within(await screen.findByRole('region', { name: 'Move X3' }))
    fireEvent.click(first.getByRole('button', { name: 'Apply this move' }))

    // the old list is still on screen, but its moves were for the drawer before the change
    const waiting = (await screen.findByRole('button', { name: 'Updating the list…' })) as HTMLButtonElement
    expect(waiting.disabled).toBe(true)
    release()
    const next = within(await screen.findByRole('region', { name: 'Move N4' }))
    expect((next.getByRole('button', { name: 'Apply this move' }) as HTMLButtonElement).disabled).toBe(false)
  })

  it('says when there is nothing to improve', async () => {
    server([])
    open('/improve')
    expect(await screen.findByText(/^Nothing to improve: each bin with nothing on top/)).toBeTruthy()
    expect(screen.queryByRole('list', { name: 'Moves' })).toBeNull()
  })

  it('puts the chosen move above the list on the iPhone, with the way back to the bins', async () => {
    layout(true)
    server()
    open('/improve')
    const list = await screen.findByRole('list', { name: 'Moves' })
    expect(screen.getByText('Drawer score 586.3 · lower is better')).toBeTruthy()
    const card = screen.getByRole('region', { name: 'Move X3' })
    expect(card.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Back to the bins' }).getAttribute('href')).toBe('/bins')
  })
})
