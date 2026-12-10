import { expect, test, type Page } from '@playwright/test'
import type { Improvement } from '../src/api-types.ts'
import { readDrawer, reset, validate } from './drawer.ts'

// The definition of done: Improve lists moves for the drawer, and applying one through the
// UI lowers the drawer's total and leaves a valid layout.

test.beforeEach(() => reset())

const score = (n: number) => n.toFixed(1)

/** Improve is a sidebar screen on desktop; the iPhone reaches it from the Bins screen. */
async function openImprove(page: Page, isMobile: boolean) {
  if (isMobile) {
    await page.goto('/bins')
    await page.getByRole('link', { name: 'Improve the layout' }).tap()
  } else {
    await page.goto('/improve')
  }
}

test('applies the biggest gain and lowers the total by exactly that much', async ({ page, request, isMobile }) => {
  const before = (await (await request.get('/api/improve')).json()) as Improvement
  expect(before.moves.length).toBeGreaterThan(0)
  const [best] = before.moves

  await openImprove(page, isMobile)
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

test('offers the next move only once the list has been worked out again', async ({ page, request, isMobile }) => {
  const before = (await (await request.get('/api/improve')).json()) as Improvement
  const [best] = before.moves

  // keep the page waiting for the list it asks for after the first move
  let lists = 0
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  await page.route('**/api/improve', async (route) => {
    if (++lists > 1) await held
    await route.continue()
  })
  await openImprove(page, isMobile)
  await page.getByRole('region', { name: `Move ${best.code}` }).getByRole('button', { name: 'Apply this move' }).click()
  await expect(page.getByRole('status').getByText(`Score ${score(before.total)} → ${score(best.total)}.`, { exact: false })).toBeVisible()

  // the old list is still on screen, but its moves were for the drawer before the change
  await expect(page.getByRole('button', { name: 'Updating the list…' })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Apply this move' })).toHaveCount(0)
  release()

  const after = (await (await request.get('/api/improve')).json()) as Improvement
  const [next] = after.moves
  expect(next, 'the sample has more than one move to make').toBeTruthy()
  await page.getByRole('region', { name: `Move ${next.code}` }).getByRole('button', { name: 'Apply this move' }).click()
  await expect(page.getByRole('status').getByText(`Score ${score(after.total)} → ${score(next.total)}.`, { exact: false })).toBeVisible()
  expect(readDrawer().bins!.find((b) => b.code === next.code)!.placement).toMatchObject(next.spot.placement)
  validate()
})
