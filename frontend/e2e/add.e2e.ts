import { expect, test } from '@playwright/test'
import type { Spot } from '../src/api-types.ts'
import { readDrawer, reset, validate } from './drawer.ts'

// The definition of done: adding the example bin "USB-C cables, 2×2×1, usage 2,
// category U" through the UI offers valid suggestions, saves to drawer.json, and
// `inventory validate` still passes.

test.beforeEach(() => reset())

const BIN = {
  name: 'USB-C cables',
  short_name: null,
  category: 'U',
  usage: 2,
  size: { width: 2, depth: 2, height: 1 },
  compartments: null,
  contents: '',
  keywords: [],
  notes: '',
}

test('adds the example bin at the best spot offered', async ({ page, request }) => {
  await page.goto('/add')
  await page.getByRole('textbox', { name: 'Name', exact: true }).fill(BIN.name)
  await page.getByRole('combobox', { name: 'Category' }).selectOption('U')
  await expect(page.getByRole('radio', { name: 'Regular' })).toHaveAttribute('aria-checked', 'true') // usage 2
  const size = page.getByRole('group', { name: 'Size in grid units' })
  await size.getByRole('textbox', { name: 'Width' }).fill('2')
  await size.getByRole('textbox', { name: 'Depth' }).fill('2')
  await size.getByRole('textbox', { name: 'Height' }).fill('1')
  await page.getByRole('button', { name: 'Find a spot' }).click()

  // five suggestions, the server's best, each one valid
  const options = page.getByRole('list', { name: 'Best spots' }).getByRole('button')
  await expect(options).toHaveCount(5)
  const { spots } = (await (
    await request.post('/api/suggest', { data: { size: BIN.size, usage: 2, category: 'U', top: 5 } })
  ).json()) as { spots: Spot[] }
  for (const [i, spot] of spots.entries()) {
    const place = spot.reason.split(': ')[0]
    await expect(options.nth(i)).toContainText(place.charAt(0).toUpperCase() + place.slice(1))
    const where = spot.kind === 'slide_under' ? { slide_under: spot.lifts } : { placement: spot.placement }
    const dry = await request.post('/api/bins?dry_run=1', { data: { ...BIN, ...where } })
    expect(dry.status(), spot.reason).toBe(200)
  }

  // the best is chosen, with the steps for the real drawer
  await expect(options.first()).toHaveAttribute('aria-pressed', 'true')
  const card = page.getByRole('region', { name: 'In the drawer' })
  await expect(card.getByRole('listitem').first()).toBeVisible()
  await card.getByRole('button', { name: 'Put it here' }).click()

  await expect(page.getByRole('heading', { name: 'U5 is saved' })).toBeVisible()
  const saved = readDrawer().bins!.find((b) => b.code === 'U5')!
  expect(saved).toMatchObject({ name: BIN.name, category: 'U', usage: 2, size: BIN.size })
  expect(saved.placement).toMatchObject(spots[0].placement)
  validate()

  await page.getByRole('link', { name: 'Show on the map' }).click()
  await expect(page).toHaveURL(/\/map\?bin=U5$/)
  await expect(page.getByRole('heading', { name: 'USB-C cables' })).toBeVisible()
})

test('adds a bin with no home', async ({ page }) => {
  await page.goto('/add')
  await page.getByRole('textbox', { name: 'Name', exact: true }).fill('Spare fuses')
  await page.getByRole('combobox', { name: 'Category' }).selectOption('M')
  const size = page.getByRole('group', { name: 'Size in grid units' })
  for (const [name, value] of [['Width', '1'], ['Depth', '1'], ['Height', '1']]) {
    await size.getByRole('textbox', { name }).fill(value)
  }
  await page.getByRole('button', { name: 'Save with no home' }).click()
  await expect(page.getByRole('heading', { name: 'M5 is saved' })).toBeVisible()
  expect(readDrawer().bins!.find((b) => b.code === 'M5')?.placement ?? null).toBeNull()
  validate()
})
