import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

// The guided tour and the scene-only view, on the SYNTHETIC test server. The tour drives the real pages, so its numbers are theirs.
const next = (page: Page) => page.getByRole('button', { name: 'Next', exact: true }).click()
const clean = async (page: Page) => expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze()).violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([])
test.setTimeout(90_000)

test('the tour goes from the Nordic map to one battery’s economics with the pages’ own numbers', async ({ page, request }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/')
  await page.getByRole('button', { name: 'Take the tour' }).click()
  const tour = page.getByRole('region', { name: 'Guided tour' })
  await expect(tour).toBeFocused()
  await expect(page).toHaveURL(/#simulate\/market$/)
  await expect(page.locator('.masthead').getByText('Demo data', { exact: true })).toBeVisible() // the label stays when the panels go
  await page.getByRole('button', { name: 'Pause the tour' }).click()
  await next(page)
  const s = (await (await request.post('/v1/market/simulate', { data: { day: '2026-04-02', wind_scale: 0.25 } })).json()).payload.summary
  await expect(tour).toContainText(`${Math.round(s.mean_net_import_change_mw).toLocaleString('en-GB')} MW`, { timeout: 20_000 })
  await next(page)
  await expect(page).toHaveURL(/#simulate\/community$/)
  await expect(page.locator('.village .insight h1')).toContainText('less', { timeout: 20_000 })
  await next(page)
  await expect(page).toHaveURL(/#simulate\/household$/)
  await next(page)
  await expect(tour.locator('tbody tr')).toHaveCount(3, { timeout: 60_000 })
  await clean(page)
  await page.getByRole('button', { name: 'Look around' }).click()
  await expect(tour).toHaveCount(0)
  await expect(page.locator('.receipt')).toBeVisible()
  await expect(page.locator('.experiment-bar')).toContainText('wind 25%') // what the tour set up is still there
  expect(errors).toEqual([])
})

test('the tour can be left with Escape or a link, and starts from an address', async ({ page }) => {
  await page.goto('/?tour')
  const tour = page.getByRole('region', { name: 'Guided tour' })
  await expect(tour).toBeVisible()
  await expect(page).not.toHaveURL(/tour/)
  await page.keyboard.press('Escape')
  await expect(tour).toHaveCount(0)
  await page.goto('/?tour')
  await expect(tour).toBeVisible()
  await page.locator('.wordmark').click()
  await expect(tour).toHaveCount(0)
  await expect(page.getByRole('heading', { level: 1, name: 'Understand energy. Simulate decisions.' })).toBeVisible()
})

test('with reduced motion the tour waits for the reader', async ({ browser }) => {
  const page = await (await browser.newContext({ reducedMotion: 'reduce' })).newPage()
  await page.goto(`${test.info().project.use.baseURL}/?tour`)
  await expect(page.getByRole('button', { name: 'Play the tour' })).toBeVisible()
  await page.close()
})

for (const [w, h] of [[1440, 900], [390, 844]]) {
  test(`scene only at ${w}px: the panels go, the finding, the clock and the data label stay`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: h })
    await page.goto('/#simulate/household')
    await expect(page.locator('.insight h1')).toContainText('saves', { timeout: 20_000 })
    await page.getByRole('button', { name: 'Only the scene' }).click()
    await expect(page.locator('.receipt')).toBeHidden()
    await expect(page.locator('.insight h1')).toBeVisible()
    await expect(page.locator('.masthead').getByText('Demo data', { exact: true })).toBeVisible()
    const clock = (await page.locator('.clock').filter({ visible: true }).boundingBox())!
    expect(Math.abs(clock.x + clock.width / 2 - w / 2)).toBeLessThan(12)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
    await clean(page)
    await page.keyboard.press('Escape')
    await expect(page.locator('.receipt')).toBeVisible()
  })
}
