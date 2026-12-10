import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { address, layout, open, serve, setUp, view } from '../test/helpers'

// Find (F4): the iPhone's home screen, and the search box in the desktop's top bar.

setUp()

describe('Find on the iPhone', () => {
  async function openFind(path = '/find') {
    layout(true)
    serve(view())
    const opened = open(path)
    const box = screen.getByRole('searchbox', { name: 'Search the drawer' })
    await waitFor(() => expect((box as HTMLInputElement).disabled).toBe(false))
    return opened
  }

  it('starts with the most used bins and the categories', async () => {
    await openFind()
    const most = within(screen.getByRole('list', { name: 'Most used' }))
    expect(most.getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual([
      '/map?bin=W1',
      '/map?bin=B1',
      '/map?bin=U3',
      '/map?bin=E3',
      '/map?bin=T1',
    ])
    expect(screen.getByRole('link', { name: /Wires & cable/ }).getAttribute('href')).toBe('/bins?cat=W')
  })

  it('finds bins as you type, typos and all, and opens one on the map', async () => {
    const { router } = await openFind()
    fireEvent.change(screen.getByRole('searchbox', { name: 'Search the drawer' }), {
      target: { value: 'screwdrivr' },
    })
    expect(address(router)).toBe('/find?q=screwdrivr')
    const results = within(screen.getByRole('list', { name: 'Results' }))
    const first = results.getAllByRole('link')[0]
    expect(first.textContent).toContain('Precision screwdrivers')
    expect(first.textContent).toContain('On top · level 1')
    fireEvent.click(first)
    expect(address(router)).toBe('/map?bin=T1')
    expect(await screen.findByRole('region', { name: 'T1 Precision screwdrivers' })).toBeTruthy()
  })

  it('says how to reach a buried bin in its result', async () => {
    await openFind('/find?q=power%20bricks')
    const result = within(screen.getByRole('list', { name: 'Results' })).getAllByRole('link')[0]
    expect(result.textContent).toContain('Lift M4, then M3')
  })

  it('opens the first result from the keyboard', async () => {
    const { router } = await openFind('/find?q=m2')
    fireEvent.submit(screen.getByRole('search'))
    expect(address(router)).toBe('/map?bin=M2')
  })

  it('says when nothing matches, and clears', async () => {
    const { router } = await openFind('/find?q=zzzzqq')
    expect(screen.getByText('Nothing matches “zzzzqq”')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Clear the search' }))
    expect(address(router)).toBe('/find')
  })
})

describe('search on desktop', () => {
  async function openDesktop(path = '/map') {
    serve(view())
    const opened = open(path)
    const box = screen.getByRole('combobox', { name: 'Search the drawer' })
    await waitFor(() => expect((box as HTMLInputElement).disabled).toBe(false))
    return { ...opened, box }
  }
  const tile = (code: string) => screen.getByRole('button', { name: new RegExp(`^${code} `) })

  it('is focused with ⌘K or /', async () => {
    const { box } = await openDesktop()
    fireEvent.keyDown(window, { key: 'k', metaKey: true })
    expect(document.activeElement).toBe(box)
    box.blur()
    fireEvent.keyDown(document.body, { key: '/' })
    expect(document.activeElement).toBe(box)
  })

  it('fades the bins that don’t match, and shows the chosen one on the map', async () => {
    const { box, router } = await openDesktop()
    box.focus()
    fireEvent.change(box, { target: { value: 'screwdrivr' } })
    expect(box.getAttribute('aria-expanded')).toBe('true')
    const options = within(screen.getByRole('listbox', { name: 'Bins found' })).getAllByRole('option')
    expect(options[0].textContent).toContain('Precision screwdrivers')
    expect(box.getAttribute('aria-activedescendant')).toBe(options[0].id)
    expect(tile('T1').getAttribute('data-state')).toBeNull()
    expect(tile('W1').getAttribute('data-state')).toBe('faded')
    fireEvent.keyDown(box, { key: 'Enter' })
    expect(address(router)).toBe('/map?bin=T1')
    expect((box as HTMLInputElement).value).toBe('')
    expect(tile('T1').getAttribute('aria-pressed')).toBe('true')
  })

  it('moves through the results with the arrow keys', async () => {
    const { box, router } = await openDesktop('/bins')
    box.focus()
    fireEvent.change(box, { target: { value: 'batteries' } })
    const options = within(screen.getByRole('listbox')).getAllByRole('option')
    expect(options.length).toBeGreaterThan(1)
    fireEvent.keyDown(box, { key: 'ArrowDown' })
    expect(box.getAttribute('aria-activedescendant')).toBe(options[1].id)
    fireEvent.keyDown(box, { key: 'ArrowUp' })
    fireEvent.keyDown(box, { key: 'ArrowUp' })
    expect(box.getAttribute('aria-activedescendant')).toBe(options[0].id)
    fireEvent.click(options[1])
    expect(address(router)).toMatch(/^\/map\?bin=B\d$/)
  })

  it('stays on the level being looked at', async () => {
    const { box, router } = await openDesktop('/levels/3')
    fireEvent.change(box, { target: { value: 'M3' } })
    fireEvent.keyDown(box, { key: 'Enter' })
    expect(address(router)).toBe('/levels/3?bin=M3')
  })

  it('clears with Escape without putting down the chosen bin', async () => {
    const { box, router } = await openDesktop('/map?bin=W1')
    box.focus()
    fireEvent.change(box, { target: { value: 'glue' } })
    fireEvent.keyDown(box, { key: 'Escape' })
    expect((box as HTMLInputElement).value).toBe('')
    expect(address(router)).toBe('/map?bin=W1')
    expect(screen.queryByRole('listbox')).toBeNull()
  })
})
