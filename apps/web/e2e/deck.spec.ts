import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

// The slides are a plain page beside the app: /deck
test('the slides step with the keyboard, keep their place in the address and pass an accessibility scan', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/deck')
  await expect(page.getByRole('heading', { name: 'Understand energy. Simulate decisions.' })).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/#2$/)
  await page.keyboard.press('ArrowRight')
  await expect(page).toHaveURL(/#2\.1$/)
  await page.keyboard.press('ArrowLeft')
  await expect(page).toHaveURL(/#2$/)
  for (let n = 1; n <= 11; n++) {
    await page.goto(`/deck#${n}.9`)
    await expect(page.locator('section.on')).toHaveCount(1)
    await expect(page.locator('#count')).toHaveText(`${n} / 11`)
    const box = await page.locator('section.on').evaluate((s) => [s.scrollHeight - s.clientHeight, s.scrollWidth - s.clientWidth])
    expect(Math.max(...box), `slide ${n} fits`).toBeLessThanOrEqual(1)
    const scan = await new AxeBuilder({ page }).analyze()
    expect(scan.violations.map((v) => `${n}: ${v.id} ${v.nodes[0].target}`)).toEqual([])
  }
  expect(errors).toEqual([])
})

test('the film opens over the slides and closes again', async ({ page }) => {
  await page.goto('/deck')
  await page.getByRole('link', { name: 'Watch the one-minute film' }).click()
  await expect(page.getByRole('dialog', { name: 'The film' })).toBeVisible()
  await page.getByRole('button', { name: 'Close the film' }).click()
  await expect(page.getByRole('dialog', { name: 'The film' })).toBeHidden()
})
