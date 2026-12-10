import { expect, test } from '@playwright/test'
import { reset } from './drawer.ts'

// Find, the map and a bin's details (F1–F4), on the iPhone and on desktop.

test.beforeEach(() => reset())

test('finds a bin despite a typo and shows what to lift to reach it', async ({ page, isMobile }) => {
  await page.goto('/')
  if (isMobile) {
    // the iPhone opens on Find
    await expect(page.getByRole('heading', { level: 1, name: 'Find' })).toBeVisible()
    await page.getByRole('searchbox', { name: 'Search the drawer' }).fill('powr brick')
    const first = page.getByRole('list', { name: 'Results' }).getByRole('link').first()
    await expect(first).toContainText('Power bricks')
    await expect(first).toContainText('Lift M4, then M3')
    await first.tap()
  } else {
    await expect(page.getByRole('group', { name: 'Drawer map from above' })).toBeVisible()
    await page.keyboard.press('/')
    await page.keyboard.type('powr brick')
    await expect(page.getByRole('listbox', { name: 'Bins found' }).getByRole('option').first()).toContainText('Power bricks')
    await page.keyboard.press('Enter')
  }
  await expect(page).toHaveURL(/\/map\?bin=M2$/)
  const details = page.getByRole('region', { name: 'M2 Power bricks' }).or(page.getByRole('article', { name: 'Power bricks' }))
  await expect(details.getByText('Lift M4, then M3', { exact: true })).toBeVisible()
  // the bins to lift first are marked on the map
  await expect(page.getByRole('button', { name: /^M4 / })).toHaveAttribute('data-state', 'lift')
})

test('shows the drawer from above and level by level, and a bin’s details', async ({ page, isMobile }) => {
  await page.goto('/map')
  const map = page.getByRole('group', { name: 'Drawer map from above' })
  await expect(map).toBeVisible()
  // what you see looking down: M2 is under M3 and M4, so only they show there
  await expect(map.getByRole('button', { name: /^M4 / })).toBeVisible()
  await expect(map.getByRole('button', { name: /^M2 / })).toHaveCount(0)
  await map.getByRole('button', { name: /^W1 / }).click()
  const details = isMobile ? page.getByRole('region', { name: 'W1 Hook-up wire' }) : page.getByRole('complementary', { name: 'Bin details' })
  await expect(details.getByText('On top: just lift it out')).toBeVisible()
  await expect(details.getByText('Cols 1–2 · rows 1–2 · level 1–2')).toBeVisible()

  await page.getByRole('link', { name: 'Level 1' }).click()
  await expect(page.getByRole('group', { name: 'Drawer map, level 1' })).toBeVisible()
})

test('fits the iPhone screen and can be added to the home screen', async ({ page, isMobile, request }) => {
  test.skip(!isMobile, 'iPhone only')
  await page.goto('/map')
  await expect(page.getByRole('group', { name: 'Drawer map from above' })).toBeVisible()
  // nothing wider than the screen
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)
  // the tab bar
  const tabs = page.getByRole('navigation', { name: 'Main' }).getByRole('link')
  await expect(tabs).toHaveText(['Find', 'Map', 'Bins', 'Add'])
  // a manifest for the home screen
  const manifest = await (await request.get('/manifest.webmanifest')).json()
  expect(manifest.display).toBe('standalone')
  await expect(page.locator('link[rel="apple-touch-icon"]')).toHaveAttribute('href', '/apple-touch-icon.png')
  expect(await page.locator('meta[name="viewport"]').getAttribute('content')).toContain('viewport-fit=cover')
})
