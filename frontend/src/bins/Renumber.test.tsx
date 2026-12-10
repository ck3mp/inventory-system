import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { change, open, SAMPLE, serveApi, setUp } from '../test/helpers'

// Renumbering codes (F8): previewed with a dry run, then the bins to relabel.

setUp()

const items = (dialog: HTMLElement) =>
  within(within(dialog).getByRole('list', { name: 'Old code to new code' }))
    .getAllByRole('listitem')
    .map((li) => li.textContent)

describe('renumbering codes', () => {
  it('shows the new codes first, then the bins to relabel', async () => {
    const renamed = { U2: 'U3', U3: 'U2' }
    const api = serveApi((call) => {
      if (call.url === '/api/renumber?dry_run=1') return [200, change({ dry_run: true, saved: false, renamed })]
      if (call.url === '/api/renumber') return [200, change({ renamed, summary: 'renumbered 2 bins: U2 → U3, U3 → U2' })]
    })
    open('/bins')
    fireEvent.click(await screen.findByRole('button', { name: 'Renumber codes' }))
    const ask = screen.getByRole('dialog', { name: 'Renumber codes' })
    await waitFor(() => expect(items(ask)).toEqual(['U2→U3Memory cards', 'U3→U2USB sticks']))
    // U2's label would now find the other bin: old codes are no way to tell them apart
    expect(within(ask).getByText(/Every bin whose code changes needs a new label/)).toBeTruthy()
    expect(api.writes()).toEqual([])

    fireEvent.click(within(ask).getByRole('button', { name: 'Renumber 2 bins' }))
    const done = await screen.findByRole('dialog', { name: 'Relabel these bins' })
    expect(items(done).map((t) => t!.slice(0, 5))).toEqual(['U2→U3', 'U3→U2'])
    expect(within(done).getByText(/an old label may show a code that another bin has since been given/)).toBeTruthy()
    expect(api.writes()).toMatchObject([{ method: 'POST', url: '/api/renumber', headers: { 'If-Match': `"${SAMPLE.etag}"` } }])
    expect(screen.getByText('Renumbered 2 bins')).toBeTruthy()
    fireEvent.click(within(done).getByRole('button', { name: 'Done' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('says when every code is already in order', async () => {
    serveApi((call) => (call.url === '/api/renumber?dry_run=1' ? [200, change({ dry_run: true, saved: false })] : undefined))
    open('/bins')
    fireEvent.click(await screen.findByRole('button', { name: 'Renumber codes' }))
    const ask = screen.getByRole('dialog', { name: 'Renumber codes' })
    expect(await within(ask).findByText('Every code is already in order.')).toBeTruthy()
    expect((within(ask).getByRole('button', { name: 'Renumber' }) as HTMLButtonElement).disabled).toBe(true)
  })
})
