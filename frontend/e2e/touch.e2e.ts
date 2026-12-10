import { expect, test, type Page } from '@playwright/test'
import { reset } from './drawer.ts'

// Touch screens (the spec's "iOS requirements"): everything that can be tapped is at
// least 44 px each way, and text fields are 16 px or more so Safari doesn't zoom in on
// them, in the iPhone's layout and, on an iPad, in the desktop one. Two things are left
// out of the 44 px. Bins and spots on the map are the size the drawer's grid makes them:
// the map zooms, and Find and the bin list reach any bin. And a link in a line of text is
// the size of its words.

test.beforeEach(() => reset())

const TOUCH = 44
const FIELD_TEXT = 16

/** What's too small on the page as it is now: "button "All": 40 × 32", or "select "Level": text 14px". */
async function tooSmall(page: Page): Promise<string[]> {
  return page.evaluate(
    ([touch, text]) => {
      const found: string[] = []
      for (const el of document.querySelectorAll<HTMLElement>('a[href], button, input, select, textarea, [role="option"]')) {
        if (!el.checkVisibility({ visibilityProperty: true })) continue
        const style = getComputedStyle(el)
        const name = `${el.tagName.toLowerCase()} "${(el.getAttribute('aria-label') ?? el.textContent?.trim() ?? '').slice(0, 40)}"`
        if (el.matches('input, select, textarea') && parseFloat(style.fontSize) < text) found.push(`${name}: text ${style.fontSize}`)
        if (el.closest('[role="group"][aria-label^="Drawer map"]')) continue
        if (el.tagName === 'A' && style.display === 'inline') continue
        // in the bins table the whole row is tapped; the name in it is for the keyboard
        const { width, height } = (el.closest('tbody tr') ?? el).getBoundingClientRect()
        if (width < touch - 0.5 || height < touch - 0.5) found.push(`${name}: ${Math.round(width)} × ${Math.round(height)}`)
      }
      return found
    },
    [TOUCH, FIELD_TEXT],
  )
}

test('what can be tapped is at least 44 px each way, and text fields are 16 px or more', async ({ page, hasTouch }) => {
  test.skip(!hasTouch, 'touch screens only')
  const phone = page.viewportSize()!.width < 768
  const small: Record<string, string[]> = {}
  const check = async (where: string) => {
    const found = await tooSmall(page)
    if (found.length) small[where] = found
  }
  const details = () =>
    phone ? page.getByRole('region', { name: /^[A-Z]\d+ / }) : page.getByRole('complementary', { name: 'Bin details' })

  // finding a bin
  if (phone) {
    await page.goto('/find')
    await page.getByRole('searchbox', { name: 'Search the drawer' }).fill('wire')
    await expect(page.getByRole('list', { name: 'Results' }).getByRole('link').first()).toBeVisible()
  } else {
    await page.goto('/map')
    await page.getByRole('combobox', { name: 'Search the drawer' }).fill('wire')
    await expect(page.getByRole('listbox', { name: 'Bins found' }).getByRole('option').first()).toBeVisible()
  }
  await check('searching')

  // the maps, a bin's details and its editor
  await page.goto('/map?bin=M2')
  await expect(details().getByRole('button', { name: 'Edit M2' })).toBeVisible()
  await check('the map, with a bin chosen')
  if (phone) {
    await page.getByRole('button', { name: 'Show more' }).tap()
    await expect(page.getByRole('button', { name: 'Show less' })).toBeVisible()
    await check('the sheet at full height')
  }
  await details().getByRole('button', { name: 'Delete' }).tap()
  await expect(page.getByRole('dialog')).toBeVisible()
  await check('a dialog')
  await page.getByRole('dialog').getByRole('button', { name: 'Cancel' }).tap()
  await details().getByRole('button', { name: 'Edit M2' }).tap()
  await expect(page.getByRole('heading', { name: 'Editing M2' })).toBeVisible()
  await check('editing a bin')
  await page.goto('/levels/1')
  await expect(page.getByRole('group', { name: 'Drawer map, level 1' })).toBeVisible()
  await check('the levels')

  // a notice, and the bins
  await page.goto('/map?bin=X3')
  await details().getByRole('button', { name: 'Remove from drawer' }).tap()
  await page.getByRole('dialog').getByRole('button', { name: 'Remove from drawer' }).tap()
  await expect(page.getByRole('button', { name: 'Dismiss' })).toBeVisible()
  await check('a notice')
  await page.goto('/bins')
  await expect(page.getByRole('button', { name: 'Renumber codes' })).toBeVisible()
  await check('the bins')
  await page.getByRole('button', { name: 'Renumber codes' }).tap()
  await expect(page.getByRole('dialog').getByRole('listitem').first()).toBeVisible()
  await check('renumbering')

  // adding and moving
  await page.goto('/add')
  await expect(page.getByRole('button', { name: 'Find a spot' })).toBeVisible()
  await check('the Add form')
  await page.goto('/move/W1')
  await expect(page.getByRole('list', { name: 'Best spots' })).toBeVisible()
  await check('the best spots')
  await page.getByRole('radio', { name: 'Place it myself' }).tap()
  await expect(page.getByRole('group', { name: 'Move it' })).toBeVisible()
  await check('placing by hand')
  await page.goto('/move/M2')
  await expect(page.getByRole('link', { name: 'Move M4 first' })).toBeVisible()
  await check('a bin with others on top')

  await page.goto('/improve')
  await expect(page.getByRole('list', { name: 'Moves' })).toBeVisible()
  await check('Improve')
  await page.goto('/nowhere')
  await expect(page.getByRole('link', { name: 'Go to the start' })).toBeVisible()
  await check('a page that isn’t there')

  expect(small).toEqual({})
})
