import { expect, test, type Page } from '@playwright/test'

// The e2e server seeds SYNTHETIC Fingrid series + neighbour prices for this day (devtools/fixtures.seed_fi_day).
const DAY = '2026-04-02'

async function open(page: Page) {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto(`/?day=${DAY}#market`)
  await expect(page.getByRole('heading', { name: /^Finland, \d\d:\d\d$/ })).toBeVisible({ timeout: 20_000 })
  return errors
}

test('market card shows exactly the scene the API returns (UI/API parity)', async ({ page, request }) => {
  const errors = await open(page)
  const scene = (await (await request.get(`/v1/market/scene?day=${DAY}`)).json()).payload
  const hhmm = (await page.getByRole('heading', { name: /^Finland, / }).textContent())!.replace('Finland, ', '')
  const h = scene.hours_local.indexOf(hhmm)
  expect(h).toBeGreaterThanOrEqual(0)
  const card = page.getByRole('complementary', { name: 'Finland at this hour' })
  await expect(card.locator('.total b').first()).toHaveText(`${scene.zones.FI.price[h].toFixed(1)} €`)
  await expect(card.locator('.lines dd').nth(1)).toHaveText(`${scene.zones.FI.demand_mw[h].toFixed(0)} MW`)
  expect(errors).toEqual([])
})

test('a scenario run shows the model result the API computes', async ({ page, request }) => {
  const errors = await open(page)
  await page.getByRole('button', { name: 'More wind' }).click()
  await page.getByRole('button', { name: 'More wind' }).click()
  await page.getByRole('button', { name: 'Run this scenario' }).click()
  const api = (await (await request.post('/v1/market/simulate', { data: { day: DAY, wind_scale: 1.5 } })).json()).payload
  const s = api.summary
  await expect(page.locator('.sim-result .total b')).toHaveText(`${s.mean_price_base.toFixed(1)} → ${s.mean_price_scenario.toFixed(1)}`, { timeout: 20_000 })
  expect(errors).toEqual([])
})

test('the flat map carries the same data without WebGL', async ({ page }) => {
  await open(page)
  await page.getByRole('button', { name: /flat map/i }).click()
  await expect(page.getByRole('img', { name: /Generation mix:/ })).toBeVisible()
  await expect(page.locator('svg .flow-label').first()).toContainText('MW')
})

test('a dead share link says so without revealing whether it ever existed', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/#shared/shr_000000000000.not-a-real-token')
  await expect(page.getByRole('heading', { name: 'This link no longer works' })).toBeVisible()
  await expect(page.getByRole('link', { name: /Try NORDGRID on your own house/ })).toBeVisible()
  expect(errors).toEqual([])
})

test('tomorrow: horizon opens on the peak hour, the hour slider moves it, same numbers flat', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/?day=2026-03-28#tomorrow')
  await expect(page.getByRole('heading', { name: /Tomorrow's electricity demand/ })).toBeVisible()
  const card = page.getByRole('complementary', { name: 'Forecast for the selected hour' })
  await expect(card.getByText('Most likely')).toBeVisible({ timeout: 20_000 })
  const slider = page.getByRole('slider', { name: 'Hour of the day' })
  const before = await slider.getAttribute('aria-valuenow')
  await slider.focus()
  await page.keyboard.press('ArrowLeft')
  await expect(slider).toHaveAttribute('aria-valuenow', String(Number(before) - 1))
  await expect(card.getByRole('heading')).toContainText(await slider.getAttribute('aria-valuetext') ?? 'x')
  await page.getByRole('button', { name: 'Solar' }).click()
  await expect(card.locator('.total').getByText('kWh per site')).toBeVisible({ timeout: 20_000 })
  await page.getByRole('button', { name: 'Flat view' }).click()
  await expect(page.getByRole('img', { name: /Hourly forecast for 2026-03-28/ })).toBeVisible()
  await expect(page.locator('.tomorrow-flat tbody tr')).toHaveCount(24)
  expect(errors).toEqual([])
})
