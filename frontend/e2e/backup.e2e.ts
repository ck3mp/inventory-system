import { expect, test } from '@playwright/test'
import { copyFileSync } from 'node:fs'
import { DRAWER, newestBackup, readDrawer, reset, validate } from './drawer.ts'

// The definition of done: a backup copied over drawer.json shows up on the next page
// load, without a restart.

test.beforeEach(() => reset())

test('a restored backup shows on the next page load', async ({ page, isMobile }) => {
  await page.goto('/map?bin=X6')
  const details = isMobile ? page.getByRole('region', { name: 'X6 Label maker tape' }) : page.getByRole('complementary', { name: 'Bin details' })
  await details.getByRole('button', { name: 'Delete' }).click()
  await page.getByRole('dialog', { name: 'Delete X6 Label maker tape?' }).getByRole('button', { name: 'Delete' }).click()
  await expect(page.getByRole('status').getByText('Deleted X6', { exact: false })).toBeVisible()
  expect(readDrawer().bins!.some((b) => b.code === 'X6')).toBe(false)

  // the backup taken before the change, put back by hand
  copyFileSync(newestBackup(), DRAWER)
  expect(readDrawer().bins!.some((b) => b.code === 'X6')).toBe(true)

  await page.goto('/map?bin=X6')
  await expect(page.getByRole('heading', { name: 'Label maker tape' })).toBeVisible()
  validate()
})
