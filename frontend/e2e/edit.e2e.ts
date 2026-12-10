import { expect, test } from '@playwright/test'
import type { Change } from '../src/api-types.ts'
import { readDrawer, reset, sample, validate } from './drawer.ts'

// Editing a bin and renumbering the codes (F3, F8): the file ends up with what was chosen
// on screen, and with nothing that wasn't.

test.beforeEach(() => reset())

const bin = (code: string) => readDrawer().bins!.find((b) => b.code === code)!

test('saves each field as it is left, a usage only once chosen, and keeps a refusal in view', async ({ page }) => {
  let saves = 0
  page.on('request', (sent) => {
    if (sent.method() === 'PATCH') saves++
  })
  await page.goto('/map?bin=W1')
  await page.getByRole('button', { name: 'Edit W1' }).click()
  const state = (text: string) => page.getByText(text, { exact: true })
  await expect(state('Changes save as you go')).toBeVisible()

  const notes = page.getByRole('textbox', { name: 'Notes' })
  await notes.fill('Top shelf')
  await notes.blur()
  await expect(state('Saved')).toBeVisible()
  expect(bin('W1').notes).toBe('Top shelf')
  expect(saves).toBe(1)

  // the arrow keys move between the usage choices, and Space chooses the one reached
  const usage = (name: string) => page.getByRole('radio', { name })
  await usage('Most used').focus()
  for (let i = 0; i < 3; i++) await page.keyboard.press('ArrowRight')
  await expect(usage('Rarely')).toBeFocused()
  await expect(usage('Most used')).toHaveAttribute('aria-checked', 'true')
  await page.keyboard.press('Space')
  await expect(usage('Rarely')).toHaveAttribute('aria-checked', 'true')
  expect(bin('W1').usage).toBe(4)
  expect(saves).toBe(2) // not one for each choice passed over

  // a size the drawer has no room for is refused, and the file keeps the old one
  const width = page.getByRole('group', { name: 'Size in grid units' }).getByRole('textbox', { name: 'Width' })
  await width.fill('20')
  await width.blur()
  const refusal = page.getByRole('alert')
  await expect(refusal).toContainText('W1: outside the drawer')
  await expect(state('Not saved')).toBeVisible()
  expect(bin('W1').size).toEqual({ width: 2, depth: 2, height: 2 })

  // it goes on saying so after another field is saved: the 20 is still in its box
  const contents = page.getByRole('textbox', { name: 'Contents' })
  await contents.fill('Red, black and green')
  await contents.blur()
  await expect.poll(() => bin('W1').contents).toBe('Red, black and green')
  await expect(state('Not saved')).toBeVisible()
  await expect(refusal).toBeVisible()
  await expect(width).toHaveValue('20')

  // Escape puts the size back, and doesn't close the panel
  await width.press('Escape')
  await expect(width).toHaveValue('2')
  await expect(refusal).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Editing W1' })).toBeVisible()
  expect(saves).toBe(4)
  validate()
})

test('renumbers the codes after showing what will change, and says to relabel those bins', async ({ page, request }) => {
  const { renamed } = (await (await request.post('/api/renumber?dry_run=1')).json()) as Change
  const changes = Object.entries(renamed)
  expect(changes.length).toBeGreaterThan(0)

  await page.goto('/bins')
  await page.getByRole('button', { name: 'Renumber codes' }).click()
  const ask = page.getByRole('dialog', { name: 'Renumber codes' })
  const rows = (dialog: typeof ask) => dialog.getByRole('list', { name: 'Old code to new code' }).getByRole('listitem')
  await expect(rows(ask)).toHaveCount(changes.length)
  for (const [i, [from, to]] of changes.entries()) await expect(rows(ask).nth(i)).toContainText(`${from}→${to}`)
  await expect(ask.getByText('Every bin whose code changes needs a new label', { exact: false })).toBeVisible()
  expect(readDrawer()).toEqual(JSON.parse(sample())) // looking saves nothing

  await ask.getByRole('button', { name: `Renumber ${changes.length} bins` }).click()
  const done = page.getByRole('dialog', { name: 'Relabel these bins' })
  await expect(rows(done)).toHaveCount(changes.length)
  await expect(page.getByRole('status').getByText(`Renumbered ${changes.length} bins`)).toBeVisible()

  // each bin has its new code and keeps its old one, though another bin may now have that
  const before = (JSON.parse(sample()) as ReturnType<typeof readDrawer>).bins!
  const after = readDrawer().bins!
  for (const [from, to] of changes) {
    const now = after.find((b) => b.code === to)!
    expect(now.name).toBe(before.find((b) => b.code === from)!.name)
    expect(now.previous_codes).toContain(from)
  }
  validate()
  await done.getByRole('button', { name: 'Done' }).click()
  await expect(done).toHaveCount(0)
})
