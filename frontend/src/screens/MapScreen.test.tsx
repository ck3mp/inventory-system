import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { address, layout, open, serve, setUp, view } from '../test/helpers'

// The map (F1), the levels (F2) and a bin's details (F3), on the made-up sample drawer.

setUp()

const tile = (code: string) => screen.getByRole('button', { name: new RegExp(`^${code} `) })
const noTile = (code: string) => screen.queryByRole('button', { name: new RegExp(`^${code} `) })
const details = () => within(screen.getByRole('complementary', { name: 'Bin details' }))

async function openMap(path = '/map') {
  serve(view())
  const opened = open(path)
  await screen.findByRole('group', { name: /of the drawer$/ })
  return opened
}

describe('the top view', () => {
  it('draws what you see from above, with labels for screen readers', async () => {
    await openMap()
    expect(screen.getByRole('heading', { level: 1, name: 'Top view' })).toBeTruthy()
    expect(tile('W1').getAttribute('aria-label')).toBe('W1 Hook-up wire, on top, cols 1–2, rows 1–2, level 1')
    // M2 is under M3 and M4, so only M4 is seen there, with what's under it
    expect(noTile('M2')).toBeNull()
    expect(within(tile('M4')).getByText('under: M3, M2')).toBeTruthy()
    // a partly covered bin shows the part you can see
    expect(tile('M1').getAttribute('aria-label')).toBe('M1 Fuses & plug tops, lift U1 to reach it, cols 9–10, rows 1–4, level 1')
    expect(screen.getByText('Front of drawer')).toBeTruthy()
  })

  it('goes through the bins back row first, as the map reads', async () => {
    await openMap()
    const group = screen.getByRole('group', { name: 'Top view of the drawer' })
    const order = within(group)
      .getAllByRole('button')
      .map((b) => b.textContent!.match(/^[A-Z]\d+/)![0])
    expect(order[0]).toBe('M4') // cols 1–2, rows 6–8
    expect(order.indexOf('W1')).toBeGreaterThan(order.indexOf('T1')) // row 1 after row 3
  })

  it('lists the bins with no home under the map', async () => {
    const { router } = await openMap()
    const chip = screen.getByRole('link', { name: /X6/ })
    fireEvent.click(chip)
    expect(address(router)).toBe('/map?bin=X6')
    expect(details().getByRole('heading', { name: 'Label maker tape' })).toBeTruthy()
    expect(details().getAllByText('No home yet').length).toBeGreaterThan(0)
  })
})

describe('choosing a bin', () => {
  it('shows its details beside the map and puts it in the address', async () => {
    const { router } = await openMap()
    expect(details().getByText('Pick a bin on the map')).toBeTruthy()
    fireEvent.click(tile('W1'))
    expect(address(router)).toBe('/map?bin=W1')
    expect(tile('W1').getAttribute('aria-pressed')).toBe('true')
    expect(details().getByRole('heading', { name: 'Hook-up wire' })).toBeTruthy()
    expect(details().getByText('Wires & cable · Most used')).toBeTruthy()
    expect(details().getByText('On top: just lift it out')).toBeTruthy()
    // choosing it again puts it down
    fireEvent.click(tile('W1'))
    expect(address(router)).toBe('/map')
  })

  it('marks what to lift first, and outlines a bin that can’t be seen', async () => {
    await openMap('/map?bin=M2')
    expect(details().getByRole('heading', { name: 'Power bricks' })).toBeTruthy()
    expect(details().getByText('Lift M4, then M3')).toBeTruthy()
    const steps = details().getAllByRole('listitem').map((li) => li.textContent)
    expect(steps).toEqual(['Lift M4', 'Lift M3', 'Take out M2', 'Put back M3', 'Put back M4'])
    expect(tile('M4').getAttribute('data-state')).toBe('lift')
    expect(tile('W1').getAttribute('data-state')).toBe('faded')
    expect(screen.getByText('M2 is under here')).toBeTruthy()
  })

  it('closes with Escape or the close button, back to the bin on the map', async () => {
    const { router } = await openMap('/map?bin=W1')
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(address(router)).toBe('/map')
    fireEvent.click(tile('T1'))
    fireEvent.click(details().getByRole('button', { name: 'Close' }))
    expect(address(router)).toBe('/map')
    expect(document.activeElement).toBe(tile('T1'))
  })

  it('says what it sits on and what is above, with links to them', async () => {
    const { router } = await openMap('/levels/3?bin=M3')
    const facts = details()
    const term = (name: string) => facts.getByText(name).nextElementSibling!.textContent
    expect(term('Where')).toBe('Cols 1–2 · rows 6–8 · level 3')
    expect(term('Sits on')).toBe('M2 Power bricks')
    expect(term('Under it')).toBe('M2')
    expect(term('On top of it')).toBe('M4')
    expect(term('Size')).toBe('2 × 3 × 1 (width × depth × height)')
    expect(term('Compartments')).toBe('—')
    fireEvent.click(facts.getAllByRole('link', { name: 'M2' })[0])
    expect(address(router)).toBe('/levels/3?bin=M2')
  })

  it('shows contents, keywords and previous codes', async () => {
    await openMap('/map?bin=E3')
    expect(details().getByRole('list', { name: 'Keywords' }).textContent).toBe('Jumper wiresDupont leads')
    expect(details().getByText('Previously E5')).toBeTruthy()
  })

  it('ignores a code that is not in the drawer', async () => {
    await openMap('/map?bin=Q9')
    expect(details().getByText('Pick a bin on the map')).toBeTruthy()
  })
})

describe('the levels', () => {
  it('shows the bins starting on a level and the taller ones passing through', async () => {
    await openMap('/levels/2')
    expect(screen.getByRole('heading', { level: 1, name: 'Level 2 of 4' })).toBeTruthy()
    expect(screen.getByText('9 start here, 5 pass through')).toBeTruthy()
    expect(tile('W1').getAttribute('aria-label')).toMatch(/, coming up from level 1$/)
    expect(within(tile('W1')).getByText('from level 1')).toBeTruthy()
    expect(tile('W1').getAttribute('data-kind')).toBe('pass')
    expect(tile('E3').getAttribute('data-kind')).toBe('start')
    expect(noTile('M4')).toBeNull()
  })

  it('switches between the views, keeping the chosen bin', async () => {
    const { router } = await openMap('/levels?bin=M3')
    expect(screen.getByRole('heading', { level: 1, name: 'Level 1 of 4' })).toBeTruthy()
    expect(screen.getByText('M3 is on level 3')).toBeTruthy()
    const views = within(screen.getByRole('navigation', { name: 'Views' }))
    expect(views.getAllByRole('link').map((a) => a.textContent)).toEqual([
      'Top view',
      'Level 1',
      'Level 2',
      'Level 3',
      'Level 4',
    ])
    expect(views.getByRole('link', { name: 'Level 1' }).getAttribute('aria-current')).toBe('page')
    fireEvent.click(views.getByRole('link', { name: 'Level 3' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Level 3 of 4' })).toBeTruthy()
    expect(address(router)).toBe('/levels/3?bin=M3')
    expect(tile('M3').getAttribute('aria-pressed')).toBe('true')
  })

  it('says when a level does not exist', async () => {
    serve(view())
    open('/levels/9')
    expect(await screen.findByText("There's no level 9")).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Go to level 1' }).getAttribute('href')).toBe('/levels/1')
  })
})

describe('on the iPhone', () => {
  it('fits the map to the screen, with a hint', async () => {
    layout(true)
    await openMap()
    expect(screen.getByRole('heading', { level: 1, name: 'Map' })).toBeTruthy()
    expect(screen.getByText('Top view · 12 × 8 × 4')).toBeTruthy()
    expect(screen.getByText(/Tap a bin to see what's in it/)).toBeTruthy()
    const views = within(screen.getByRole('navigation', { name: 'Views' }))
    expect(views.getAllByRole('link').map((a) => a.textContent)).toEqual(['Top', '1', '2', '3', '4'])
    expect(views.getByRole('link', { name: 'Level 2' })).toBeTruthy()
    expect(screen.queryByRole('complementary')).toBeNull()
  })

  it('opens a bin in a bottom sheet, zoomed in on it', async () => {
    layout(true)
    const { router } = await openMap('/map?bin=M2')
    const sheet = screen.getByRole('region', { name: 'M2 Power bricks' })
    expect(within(sheet).getByText('Lift M4, then M3')).toBeTruthy()
    // the sheet pulls up to full height and back
    const handle = within(sheet).getByRole('button', { name: 'Show more' })
    fireEvent.click(handle)
    expect(handle.getAttribute('aria-expanded')).toBe('true')
    expect(sheet.getAttribute('data-full')).toBe('true')
    // zoomed in, with a way back to the whole drawer
    fireEvent.click(screen.getByRole('button', { name: 'Show the whole drawer' }))
    expect(screen.queryByRole('button', { name: 'Show the whole drawer' })).toBeNull()
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(address(router)).toBe('/map')
    expect(screen.queryByRole('region', { name: 'M2 Power bricks' })).toBeNull()
  })
})
