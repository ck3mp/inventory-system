import { expect, test } from '@playwright/test'
import type { Improvement } from '../src/api-types.ts'
import { readDrawer, reset, validate } from './drawer.ts'

// The definition of done: Improve lists moves for the drawer, and applying one through the
// UI lowers the drawer's total and leaves a valid layout.

test.beforeEach(() => reset())

test('applies the biggest gain and lowers the total by exactly that much', async ({ page, request, isMobile }) => {
  const before = (await (await request.get('/api/improve')).json()) as Improvement
  expect(before.moves.length).toBeGreaterThan(0)
  const [best] = before.moves

  if (isMobile) {
    // no Improve tab on the iPhone: it's on the Bins screen
    await page.goto('/bins')
    await page.getByRole('link', { name: 'Improve the layout' }).tap()
  } else {
    await page.goto('/improve')
  }
  const score = (n: number) => n.toFixed(1)
  await expect(page.getByText(`Drawer score ${score(before.total)}`, { exact: false }).first()).toBeVisible()
  await expect(page.getByRole('list', { name: 'Moves' }).getByRole('button')).toHaveCount(before.moves.length)

  const card = page.getByRole('region', { name: `Move ${best.code}` })
  await card.getByRole('button', { name: 'Apply this move' }).click()
  await expect(page.getByRole('status').getByText(`Score ${score(before.total)} → ${score(best.total)}.`, { exact: false })).toBeVisible()
  await expect(page.getByText(`Drawer score ${score(best.total)}`, { exact: false }).first()).toBeVisible()

  const after = (await (await request.get('/api/improve')).json()) as Improvement
  expect(after.total).toBeCloseTo(best.total, 6)
  expect(after.total).toBeLessThan(before.total)
  expect(readDrawer().bins!.find((b) => b.code === best.code)!.placement).toMatchObject(best.spot.placement)
  validate()
})
