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
    spot: spot({ placement: { col, row: 4, level: 1, rotated: false }, reason: `cols ${col}–${col + 1}, rows 4–5, level 1: on the drawer floor` }),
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
      reason: 'col 5, row 3, level 2: on top of N1 Patch cables; covers N1',
    }),
  }),
]

function server(moves = MOVES) {
  const improvement: Improvement = { etag: SAMPLE.etag, total: 586.3, parts, moves }
  return serveApi((call) => {
    if (call.url === '/api/improve') return [200, improvement]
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
