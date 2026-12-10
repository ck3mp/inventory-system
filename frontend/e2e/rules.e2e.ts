import { expect, test, type Page } from '@playwright/test'
import type { Spot } from '../src/api-types.ts'
import { rawDrawer, readDrawer, reset, sample, validate } from './drawer.ts'

// The definition of done: no sequence of UI actions can save an invalid layout. Placing by
// hand only ever offers spots where the bin fits. A page that sends something else anyway
// (tampered with here) is refused by the server, and the file is left as it was.

test.beforeEach(() => reset())

/** The drawer's grid, from the file: its size is never assumed. */
function grid() {
  return readDrawer().drawers[0].grid
}

/** Taps or clicks the middle of a square of the map while placing. */
async function point(page: Page, col: number, row: number) {
  const { cols, rows } = grid()
  const area = page.getByRole('application', { name: /^Place / })
  const box = (await area.boundingBox())!
  await area.click({ position: { x: ((col - 0.5) / cols) * box.width, y: ((rows - row + 0.5) / rows) * box.height } })
}

/** The footprint chosen by hand, from what the panel says: [col, row, width, depth, level]. */
async function chosen(page: Page): Promise<number[]> {
  const text = await page.getByText(/^Cols \d+–\d+, rows \d+–\d+, level \d+$/).textContent()
  const [c1, c2, r1, r2, level] = text!.match(/\d+/g)!.map(Number)
  return [c1, r1, c2 - c1 + 1, r2 - r1 + 1, level]
}

test('placing by hand only offers spots where the bin fits', async ({ page, request }) => {
  const { spots } = (await (await request.post('/api/suggest', { data: { move: 'X3', all: true } })).json()) as { spots: Spot[] }
  const valid = new Set(spots.map((s) => `${s.placement.col},${s.placement.row},${s.placement.level}`))
  await page.goto('/move/X3')
  await page.getByRole('radio', { name: 'Place it myself' }).click()
  const card = page.getByRole('region', { name: 'In the drawer' })

  // Aimed at a full stack (M2, M3 and M4 fill all four levels), across the edge of P2 (a
  // bin on part of it could tip), at the drawer's back corner and at open floor.
  for (const [col, row] of [
    [1, 7],
    [2, 8],
    [4, 4],
    [5, 5],
    [grid().cols, grid().rows],
    [1, 5],
    [10, 2],
  ]) {
    await point(page, col, row)
    const [c, r, w, d, level] = await chosen(page)
    expect(valid.has(`${c},${r},${level}`), `aimed at col ${col}, row ${row}`).toBe(true)
    if (col <= 2 && row >= 6) expect(c > 2 || r + d - 1 < 6, 'not on the full stack').toBe(true)
    expect(w * d).toBe(4)
    await expect(card.getByRole('listitem').first()).toBeVisible()
    await expect(card.getByRole('alert')).toHaveCount(0)
  }

  await card.getByRole('button', { name: 'Move X3 here' }).click()
  await expect(page.getByRole('heading', { name: 'X3 is saved' })).toBeVisible()
  validate()
})

/** Sends `body` (and `url`, if given) instead of the move the page asks for. */
async function tamper(page: Page, body: unknown, url?: string) {
  await page.route('**/api/bins/X3/move', (route) => {
    if (route.request().url().includes('dry_run')) return route.continue()
    return route.continue({ postData: JSON.stringify(body), url: url && new URL(url, route.request().url()).href })
  })
}

for (const [rule, placement, message] of [
  ['an overlapping', { col: 1, row: 1, level: 1, rotated: false }, 'X3: overlaps W1 at col 1, row 1, level 1'],
  ['a floating', { col: 11, row: 4, level: 3, rotated: false }, 'X3: not supported at col 11, row 5 (nothing directly below)'],
  ['a tipping', { col: 3, row: 3, level: 4, rotated: false }, 'X3: sits on part of P2 without spanning it edge to edge'],
] as const) {
  test(`the server refuses ${rule} placement and keeps the file as it was`, async ({ page }) => {
    await tamper(page, { placement })
    await page.goto('/move/X3')
    const card = page.getByRole('region', { name: 'In the drawer' })
    await expect(card.getByRole('listitem').first()).toBeVisible()
    await card.getByRole('button', { name: 'Move X3 here' }).click()
    await expect(card.getByRole('alert')).toContainText('That would break the drawer rules')
    await expect(card.getByRole('alert')).toContainText(message)
    await expect(page.getByRole('heading', { name: 'X3 is saved' })).toHaveCount(0)
    expect(rawDrawer()).toBe(sample())
    validate()
  })
}

test('a bin with others on top can’t be moved or taken out', async ({ page, isMobile }) => {
  await page.goto('/move/M2')
  await expect(page.getByRole('heading', { name: 'Bins are on top of M2' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Move M4 first' })).toHaveAttribute('href', '/move/M4?then=M2')
  await expect(page.getByRole('button', { name: 'Move M2 here' })).toHaveCount(0)

  await page.goto('/map?bin=M2')
  const details = isMobile ? page.getByRole('region', { name: 'M2 Power bricks' }) : page.getByRole('complementary', { name: 'Bin details' })
  await details.getByRole('button', { name: 'Remove from drawer' }).click()
  const ask = page.getByRole('dialog', { name: 'Take M2 out of the drawer?' })
  await expect(ask).toContainText('lift M4, then M3 first')
  await expect(ask.getByRole('button', { name: 'Remove from drawer' })).toBeDisabled()
  await ask.getByRole('button', { name: 'Cancel' }).click()

  // a page that tries anyway is refused
  await tamper(page, { placement: { col: 11, row: 4, level: 2, rotated: false } }, '/api/bins/M2/move')
  await page.goto('/move/X3')
  const card = page.getByRole('region', { name: 'In the drawer' })
  await expect(card.getByRole('listitem').first()).toBeVisible()
  await card.getByRole('button', { name: 'Move X3 here' }).click()
  await expect(card.getByRole('alert')).toContainText("Can't move M2 while bins are on top: lift M4, then M3 first.")
  expect(rawDrawer()).toBe(sample())
})
