import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { address, layout, open, serve, setUp, view } from '../test/helpers'

// Every bin (F5): a table on desktop, a list on the iPhone, filtered from the address.

setUp()

async function openBins(path = '/bins') {
  serve(view())
  const opened = open(path)
  await screen.findByText(/^Showing /)
  return opened
}

const codesInTable = () =>
  within(screen.getByRole('table'))
    .getAllByRole('row')
    .slice(1)
    .map((row) => row.querySelector('td')!.textContent)

const choose = (label: string, value: string) =>
  fireEvent.change(screen.getByRole('combobox', { name: label }), { target: { value } })

describe('the bin list on desktop', () => {
  it('lists every bin, sorted by code', async () => {
    await openBins()
    expect(screen.getByText('Showing all 36 bins')).toBeTruthy()
    const codes = codesInTable()
    expect(codes).toHaveLength(36)
    expect(codes.slice(0, 4)).toEqual(['B1', 'B2', 'B3', 'B4'])
    const t1 = screen.getByRole('button', { name: 'Precision screwdrivers' }).closest('tr')!
    expect([...t1.querySelectorAll('td')].map((td) => td.textContent)).toEqual([
      'T1',
      'Precision screwdrivers',
      'Tools & fixings',
      'Most used',
      '1',
      'On top',
    ])
  })

  it('sorts by any column, either way', async () => {
    const { router } = await openBins()
    const reach = screen.getByRole('button', { name: 'How to reach it' })
    fireEvent.click(reach)
    expect(address(router)).toBe('/bins?sort=reach&dir=asc')
    expect(reach.closest('th')!.getAttribute('aria-sort')).toBe('ascending')
    let codes = codesInTable()
    expect(codes.indexOf('M2')).toBe(codes.length - 2) // two rounds to lift: hardest but X6
    expect(codes.at(-1)).toBe('X6') // no home sorts last
    fireEvent.click(reach)
    expect(reach.closest('th')!.getAttribute('aria-sort')).toBe('descending')
    codes = codesInTable()
    expect(codes[0]).toBe('X6')
  })

  it('filters by status, category, usage and level', async () => {
    const { router } = await openBins()
    fireEvent.click(screen.getByRole('button', { name: 'On top' }))
    expect(screen.getByText('Showing 22 of 36 bins')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Buried' }))
    expect(screen.getByText('Showing 13 of 36 bins')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'No home' }))
    expect(codesInTable()).toEqual(['X6'])
    fireEvent.click(screen.getByRole('button', { name: 'All' }))
    choose('Category', 'W')
    expect(codesInTable()).toEqual(['W1', 'W2'])
    choose('Category', '')
    choose('Usage', 'spare')
    expect(codesInTable()).toEqual(['Z1', 'Z2'])
    choose('Usage', '')
    // on level 3: the bins starting there and the taller ones reaching it
    choose('Level', '3')
    expect(codesInTable()).toEqual(['E5', 'M3', 'P2', 'T4'])
    expect(address(router)).toBe('/bins?level=3')
  })

  it('opens filtered from the address, and says when nothing matches', async () => {
    const { router } = await openBins('/bins?cat=W&show=none')
    expect(screen.getByText('No bins match these filters.')).toBeTruthy()
    fireEvent.click(screen.getByRole('link', { name: 'Clear the filters' }))
    expect(address(router)).toBe('/bins')
    expect(screen.getByText('Showing all 36 bins')).toBeTruthy()
  })

  it('shows a bin’s details beside the list, with a link to the map', async () => {
    const { router } = await openBins('/bins?cat=M')
    fireEvent.click(screen.getByRole('button', { name: 'Power bricks' }))
    expect(address(router)).toBe('/bins?cat=M&bin=M2')
    const aside = within(screen.getByRole('complementary', { name: 'Bin details' }))
    expect(aside.getByText('Lift M4, then M3')).toBeTruthy()
    expect(aside.getByRole('link', { name: 'Show on the map' }).getAttribute('href')).toBe('/map?bin=M2')
    // a code in the details chooses that bin and keeps the filters
    fireEvent.click(aside.getByRole('link', { name: 'M3' }))
    expect(address(router)).toBe('/bins?cat=M&bin=M3')
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(address(router)).toBe('/bins?cat=M')
  })
})

describe('the bin list on the iPhone', () => {
  it('is a compact list that opens each bin on the map', async () => {
    layout(true)
    const { router } = await openBins('/bins?usage=1')
    expect(screen.queryByRole('table')).toBeNull()
    const links = within(screen.getByRole('list', { name: 'Bins' })).getAllByRole('link')
    expect(links.map((a) => a.getAttribute('href'))).toEqual([
      '/map?bin=B1',
      '/map?bin=E3',
      '/map?bin=T1',
      '/map?bin=U3',
      '/map?bin=W1',
    ])
    choose('Sort by', 'name')
    expect(address(router)).toBe('/bins?usage=1&sort=name')
    expect(within(screen.getByRole('list', { name: 'Bins' })).getAllByRole('link')[0].textContent).toContain(
      'AA batteries',
    )
  })
})
