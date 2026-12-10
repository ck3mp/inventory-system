import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { address, change, drawerFetches, FakeEventSource, field, open, recoded, SAMPLE, serveApi, setUp, view } from '../test/helpers'

// Editing a bin (F3): fields save as you leave them, with the drawer's ETag, and the server
// checks each change. A new category asks first, since it gives the bin a new code.

setUp()

const details = () => within(screen.getByRole('complementary', { name: 'Bin details' }))
const shown = async () => within(await screen.findByRole('complementary', { name: 'Bin details' }))
const status = () => screen.getByText(/^(Saving…|Saved|Not saved|Changes save as you go)$/)

async function editing(code: string, server: ReturnType<typeof serveApi>) {
  const opened = open(`/map?bin=${code}`)
  fireEvent.click(await (await shown()).findByRole('button', { name: `Edit ${code}` }))
  expect(screen.getByRole('heading', { name: `Editing ${code}` })).toBeTruthy()
  return { ...opened, server }
}

describe('editing a bin', () => {
  it('saves a field when you leave it, with the ETag, and shows the saved drawer', async () => {
    let drawer = view()
    const server = serveApi(
      (call) => {
        if (call.method !== 'PATCH') return
        drawer = structuredClone(view({ etag: 'renamed' }))
        drawer.document.bins!.find((b) => b.code === 'W1')!.name = 'Solid-core wire'
        return [200, change({ etag: 'renamed', summary: 'renamed W1 to Solid-core wire' })]
      },
      () => drawer,
    )
    await editing('W1', server)
    expect(status().textContent).toBe('Changes save as you go')

    fireEvent.change(field('Name'), { target: { value: '  Solid-core wire ' } })
    expect(server.writes()).toEqual([]) // nothing until you leave the field
    fireEvent.blur(field('Name'))
    await waitFor(() => expect(status().textContent).toBe('Saved'))
    const [patch] = server.writes()
    expect(patch).toMatchObject({ method: 'PATCH', url: '/api/bins/W1', body: { name: 'Solid-core wire' } })
    expect(patch.headers['If-Match']).toBe(`"${SAMPLE.etag}"`)
    expect(field('Name').value).toBe('Solid-core wire')

    // leaving a field without changing it sends nothing
    fireEvent.focus(field('Notes'))
    fireEvent.blur(field('Notes'))
    fireEvent.click(screen.getAllByRole('button', { name: 'Done' })[0])
    expect(details().getByRole('heading', { name: 'Solid-core wire' })).toBeTruthy()
    expect(server.writes()).toHaveLength(1)
  })

  it('checks a field before sending it, and Escape puts it back', async () => {
    const server = serveApi(() => undefined)
    await editing('W1', server)
    fireEvent.change(field('Name'), { target: { value: ' ' } })
    fireEvent.blur(field('Name'))
    expect(screen.getByText('A bin needs a name.')).toBeTruthy()
    fireEvent.keyDown(field('Name'), { key: 'Escape' })
    expect(field('Name').value).toBe('Hook-up wire')
    expect(screen.queryByText('A bin needs a name.')).toBeNull()

    fireEvent.change(field('Compartments'), { target: { value: '2.5' } })
    fireEvent.blur(field('Compartments'))
    expect(screen.getByText('A whole number, or leave it empty.')).toBeTruthy()
    expect(server.writes()).toEqual([])
  })

  it('saves the usage at once, and splits keywords at commas', async () => {
    const server = serveApi((call) => (call.method === 'PATCH' ? [200, change()] : undefined))
    await editing('W1', server)
    fireEvent.click(screen.getByRole('radio', { name: 'Rarely' }))
    fireEvent.change(field('Keywords'), { target: { value: 'wire, , solid core ,' } })
    fireEvent.blur(field('Keywords'))
    await waitFor(() => expect(server.writes()).toHaveLength(2))
    expect(server.writes().map((c) => c.body)).toEqual([{ usage: 4 }, { keywords: ['wire', 'solid core'] }])
  })

  it('asks before a new category, then carries on editing the bin under its new code', async () => {
    let drawer = view()
    vi.stubGlobal('EventSource', FakeEventSource)
    const server = serveApi(
      (call) => {
        if (call.method !== 'PATCH') return
        if (call.url.endsWith('dry_run=1')) return [200, change({ dry_run: true, saved: false, renamed: { W1: 'U5' }, code: 'U5' })]
        drawer = recoded('W1', 'U5')
        return [200, change({ etag: drawer.etag, code: 'U5', renamed: { W1: 'U5' }, summary: 'moved W1 to Data, USB & AV as U5' })]
      },
      () => drawer,
    )
    const { router } = await editing('W1', server)

    fireEvent.change(screen.getByRole('combobox', { name: 'Category' }), { target: { value: 'U' } })
    const ask = await screen.findByRole('dialog', { name: 'Move W1 to Data, USB & AV?' })
    expect(within(ask).getByText(/Its code becomes/).textContent).toContain('U5, the next one in Data, USB & AV')
    expect(server.calls.find((c) => c.url === '/api/bins/W1?dry_run=1')?.body).toEqual({ category: 'U' })
    expect(server.writes()).toEqual([]) // a dry run saves nothing

    fireEvent.click(within(ask).getByRole('button', { name: 'Change to U5' }))
    expect(await screen.findByRole('heading', { name: 'Editing U5' })).toBeTruthy()
    expect(server.writes()).toMatchObject([{ method: 'PATCH', url: '/api/bins/W1', body: { category: 'U' } }])
    expect(address(router)).toBe('/map?bin=U5')
    expect(screen.getByText('Moved W1 to Data, USB & AV as U5. Relabel the bin U5.')).toBeTruthy()

    // the live update for this page's own change isn't announced again
    act(() => FakeEventSource.last!.send('changed', { etag: drawer.etag, state: 'ok', source: 'app', summary: 'moved W1', at: '' }))
    expect(screen.queryByText('Moved W1')).toBeNull()
  })

  it('cancelling a new category changes nothing', async () => {
    const server = serveApi((call) =>
      call.method === 'PATCH' ? [200, change({ dry_run: true, saved: false, renamed: { W1: 'U5' }, code: 'U5' })] : undefined,
    )
    await editing('W1', server)
    fireEvent.change(screen.getByRole('combobox', { name: 'Category' }), { target: { value: 'U' } })
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(server.writes()).toEqual([])
  })

  it('shows why the server refused a change, rule by rule', async () => {
    const server = serveApi((call) =>
      call.method === 'PATCH'
        ? [
            422,
            {
              error: 'invalid',
              detail: 'That would break the layout rules.',
              issues: [{ level: 'error', code: 'W1', message: 'outside the drawer (12 × 8 × 4)' }],
            },
          ]
        : undefined,
    )
    await editing('W1', server)
    const size = screen.getByRole('group', { name: 'Size in grid units' })
    const [width] = within(size).getAllByRole('textbox')
    fireEvent.change(width, { target: { value: '20' } })
    fireEvent.blur(width)
    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toBe('That would break the layout rules.W1: outside the drawer (12 × 8 × 4)')
    expect(status().textContent).toBe('Not saved')
    expect(server.writes()[0].body).toEqual({ size: { width: 20, depth: 2, height: 2 } })
  })

  it('checks the size is whole grid units before sending it', async () => {
    const server = serveApi(() => undefined)
    await editing('W1', server)
    const [width] = within(screen.getByRole('group', { name: 'Size in grid units' })).getAllByRole('textbox')
    fireEvent.change(width, { target: { value: '0' } })
    fireEvent.blur(width)
    expect(screen.getByText('Each one a whole number of grid units, 1 or more.')).toBeTruthy()
    expect(server.writes()).toEqual([])
  })

  it('says when the drawer was changed somewhere else, and shows the latest', async () => {
    const server = serveApi((call) =>
      call.method === 'PATCH' ? [409, { error: 'stale', detail: 'The drawer has changed since', etag: 'newer' }] : undefined,
    )
    await editing('W1', server)
    expect(drawerFetches(server.fetch)).toBe(1)
    fireEvent.change(field('Name'), { target: { value: 'Solid-core wire' } })
    fireEvent.blur(field('Name'))
    expect((await screen.findByRole('alert')).textContent).toBe(
      'The drawer was changed somewhere else. This page now shows the latest version: check it and try again.',
    )
    await waitFor(() => expect(drawerFetches(server.fetch)).toBe(2))
  })
})

describe('removing and deleting a bin', () => {
  it('takes a bin out of the drawer, keeping it on the list', async () => {
    const server = serveApi((call) =>
      call.url === '/api/bins/X3/unplace' ? [200, change({ summary: 'took X3 Magnets out of the drawer' })] : undefined,
    )
    open('/map?bin=X3')
    fireEvent.click(await (await shown()).findByRole('button', { name: 'Remove from drawer' }))
    const ask = screen.getByRole('dialog', { name: 'Take X3 out of the drawer?' })
    expect(within(ask).getByText(/It stays on the list with no home/)).toBeTruthy()
    fireEvent.click(within(ask).getByRole('button', { name: 'Remove from drawer' }))
    expect(await screen.findByText('Took X3 Magnets out of the drawer')).toBeTruthy()
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(server.writes()).toMatchObject([{ method: 'POST', url: '/api/bins/X3/unplace', headers: { 'If-Match': `"${SAMPLE.etag}"` } }])
  })

  it('deletes a bin and closes its details', async () => {
    const server = serveApi((call) =>
      call.method === 'DELETE' ? [200, change({ summary: 'deleted W1 Hook-up wire' })] : undefined,
    )
    const { router } = open('/map?bin=W1')
    fireEvent.click(await (await shown()).findByRole('button', { name: 'Delete' }))
    const ask = screen.getByRole('dialog', { name: 'Delete W1 Hook-up wire?' })
    fireEvent.click(within(ask).getByRole('button', { name: 'Delete' }))
    expect(await screen.findByText('Deleted W1 Hook-up wire')).toBeTruthy()
    expect(address(router)).toBe('/map')
    expect(server.writes()).toMatchObject([{ method: 'DELETE', url: '/api/bins/W1' }])
  })

  it('says what to lift first for a bin with others on top, rather than offering it', async () => {
    const server = serveApi(() => undefined)
    open('/map?bin=M2')
    fireEvent.click(await (await shown()).findByRole('button', { name: 'Delete' }))
    const ask = screen.getByRole('dialog', { name: 'Delete M2 Power bricks?' })
    expect(within(ask).getByText(/^Bins are on top of it/).textContent).toBe(
      'Bins are on top of it: lift M4, then M3 first, or move them somewhere else.',
    )
    expect((within(ask).getByRole('button', { name: 'Delete' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.keyDown(ask, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(server.writes()).toEqual([])
  })

  it('offers a home for a bin that has none, and nothing to remove', async () => {
    serveApi(() => undefined)
    open('/map?bin=X6')
    expect((await (await shown()).findByRole('link', { name: 'Find it a home' })).getAttribute('href')).toBe('/move/X6')
    expect(details().queryByRole('button', { name: 'Remove from drawer' })).toBeNull()
  })
})
