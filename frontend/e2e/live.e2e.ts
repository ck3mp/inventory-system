import { expect, test } from '@playwright/test'
import { writeFileSync } from 'node:fs'
import { DRAWER, listening, reset, sample, validate, watchLive } from './drawer.ts'

// Live updates: a page is told what changed elsewhere, on another page or in the file
// itself, and isn't told about the changes it makes.

test.beforeEach(() => reset())

test('a page is told about changes made elsewhere, and not about its own', async ({ page, context, request }) => {
  const other = await context.newPage()
  await watchLive(page)
  await watchLive(other)
  await other.goto('/map')
  await page.goto('/map?bin=W1')
  await listening(other)
  await listening(page)

  let fetched = 0
  page.on('request', (sent) => {
    if (new URL(sent.url()).pathname === '/api/drawer') fetched++
  })
  await page.getByRole('button', { name: 'Edit W1' }).click()
  for (const [field, text, change] of [
    ['Notes', 'Top shelf', 'Updated W1: notes'],
    ['Contents', 'Red, black and green', 'Updated W1: contents'],
  ]) {
    const box = page.getByRole('textbox', { name: field })
    await box.fill(text)
    await box.blur()
    // the other page says what changed, so the update has gone out to both
    await expect(other.getByRole('status').getByText(change)).toBeVisible()
  }
  await expect(page.getByText('Saved', { exact: true })).toBeVisible()
  // the page that made the changes has nothing to announce, and fetched the drawer once for each
  await expect(page.getByRole('button', { name: 'Dismiss' })).toHaveCount(0)
  expect(fetched).toBe(2)

  // a change from somewhere else is announced here as well
  const { etag } = (await (await request.get('/api/drawer')).json()) as { etag: string }
  const saved = await request.patch('/api/bins/X3', { data: { notes: 'In the tin' }, headers: { 'If-Match': `"${etag}"` } })
  expect(saved.status()).toBe(200)
  await expect(page.getByRole('status').getByText('Updated X3: notes')).toBeVisible()
  await expect.poll(() => fetched).toBe(3)
  validate()
})

test('says when the file was changed outside the app, and shows the new one', async ({ page, request }) => {
  await watchLive(page)
  await page.goto('/map?bin=W1')
  await listening(page)
  await expect(page.getByRole('heading', { name: 'Hook-up wire' })).toBeVisible()

  // A backup put back, say. The file isn't watched: the next request that reads the drawer notices.
  writeFileSync(DRAWER, sample().replace('"name": "Hook-up wire"', '"name": "Bell wire"'))
  expect((await request.get('/api/drawer')).status()).toBe(200)
  await expect(page.getByRole('status').getByText('The drawer file was changed outside the app.')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Bell wire' })).toBeVisible()
  validate()
})
