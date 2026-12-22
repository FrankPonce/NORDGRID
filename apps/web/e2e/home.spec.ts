import { expect, test, type Page } from '@playwright/test'

const DAY = '2026-03-10' // inside the synthetic fixture prices
// the UI's default house (App.tsx DEFAULT, Household.tsx toProfile)
const PROFILE = {
  consumption: { annual_kwh: 6000, heating: 'none', source: 'synthetic' },
  solar: { capacity_kwp: 6, tilt_deg: 35, azimuth_deg: 180 },
  battery: { capacity_kwh: 10, max_charge_kw: 5, max_discharge_kw: 5, reserve_kwh: 1, eta_charge: 0.95, eta_discharge: 0.95,
    wear_eur_per_kwh: 0.03, allow_grid_charging: true, allow_export_from_battery: false },
}
const eur = (x: number) => `€${x.toFixed(2)}`

async function open(page: Page) {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto(`/?day=${DAY}`)
  await expect(page.locator('.receipt h2')).toContainText('10 Mar 2026', { timeout: 15_000 })
  return errors
}

test('receipt shows exactly the numbers the API returns (UI/API parity)', async ({ page, request }) => {
  const errors = await open(page)
  const api = await (await request.post('/v1/home/optimise', { data: { profile: PROFILE, day: DAY } })).json()
  const base = api.payload.policies.no_battery.cost_eur
  const best = api.payload.policies.optimised.cost_eur
  const lines = page.locator('.receipt .lines dd')
  await expect(lines.nth(0)).toHaveText(eur(base))
  await expect(lines.nth(1)).toHaveText(eur(best))
  await expect(page.locator('.receipt .total b')).toHaveText(eur(api.payload.savings_eur))
  expect(errors).toEqual([])
})

test('the clock is a keyboard slider and never re-solves', async ({ page }) => {
  await open(page)
  let solves = 0
  page.on('request', (r) => { if (r.url().includes('/run') || r.url().includes('/optimise')) solves++ })
  const face = page.getByRole('slider', { name: 'Quarter-hour of the day' })
  await face.focus()
  await expect(page.locator('.clock-time')).toHaveText('17:00')
  await page.keyboard.press('ArrowRight')
  await expect(page.locator('.clock-time')).toHaveText('17:15')
  await page.keyboard.press('Home')
  await expect(page.locator('.clock-time')).toHaveText('00:00')
  await expect(face).toHaveAttribute('aria-valuenow', '0')
  expect(solves).toBe(0)
})

test('2D table view lists every interval and moves the clock', async ({ page }) => {
  await open(page)
  await page.getByRole('button', { name: 'Table' }).click()
  const rows = page.locator('.table2d tbody tr')
  await expect(rows).toHaveCount(96)
  await rows.nth(52).getByRole('button').click()
  await expect(page.locator('.clock-time')).toHaveText('13:00')
  await expect(rows.nth(52)).toHaveAttribute('aria-selected', 'true')
})

test('changing a part marks results stale until re-solved', async ({ page }) => {
  await open(page)
  await expect(page.locator('.solve')).toHaveCount(0)
  await page.getByRole('button', { name: 'More battery' }).click()
  await expect(page.locator('.receipt')).toHaveClass(/is-stale/)
  await page.getByRole('button', { name: 'Solve with these parts' }).click()
  await expect(page.locator('.receipt')).not.toHaveClass(/is-stale/)
  await expect(page.locator('.solve')).toHaveCount(0)
})

test('investment showroom compares options, flags payback and keeps a table view', async ({ page, request }) => {
  await open(page)
  await page.getByRole('button', { name: 'Is it worth it for this house?' }).click()
  const dialog = page.getByRole('dialog', { name: 'Is a battery worth it for this house?' })
  await dialog.getByRole('button', { name: 'Less installed price of option 1' }).click()  // 4000 -> 3750 €
  await dialog.getByRole('button', { name: 'Compare options' }).click()
  await expect(dialog.locator('.verdict-flag')).toHaveCount(3, { timeout: 30_000 })
  await expect(dialog.getByText(/^Only \d+ days of prices, scaled up to a year\.$/)).toBeVisible()
  await expect(dialog.getByText('If it knew the future')).toBeVisible()
  await expect(dialog.getByText('Grid balancing', { exact: true })).toBeVisible()
  // the flag states the API's payback figure for that option
  const api = (await (await request.post('/v1/home/investments', { data: { profile: { ...PROFILE, battery: null }, options: [
    { label: '5 kWh', capex_eur: 3750, battery: { capacity_kwh: 5, max_charge_kw: 5, max_discharge_kw: 5, reserve_kwh: 1 } }] } })).json()).payload
  const best = api.options[0].by_policy.optimised
  expect(best.balancing_income_eur).toBeGreaterThan(0)
  expect(best.bill_savings_eur + best.balancing_income_eur).toBeCloseTo(best.annual_savings_eur, 1)
  const pb = api.options[0].by_policy.optimised.simple_payback_years
  await expect(dialog.locator('.verdict-flag').first()).toContainText(pb == null ? "Doesn't pay back" : `Pays for itself in ${pb.toFixed(1)} years`)
  // accessible equivalent: the same results as a table
  await dialog.getByRole('button', { name: 'Table view' }).click()
  await expect(dialog.locator('.verdict tbody tr')).toHaveCount(3)
  // changing an option marks the result stale
  await dialog.getByRole('spinbutton', { name: 'Option 2 capacity' }).fill('12.5')
  await expect(dialog.getByRole('button', { name: 'Compare again' })).toBeVisible()
})

test('every control has an accessible name', async ({ page }) => {
  await open(page)
  const unnamed = await page.evaluate(() =>
    [...document.querySelectorAll('button, [role=slider], input, [role=button]')]
      .filter((el) => !(el as HTMLElement).hidden && el.getAttribute('aria-hidden') !== 'true' && !el.closest('[aria-hidden=true]'))
      .filter((el) => !(el.getAttribute('aria-label') || el.textContent?.trim() || el.getAttribute('title')))
      .map((el) => el.outerHTML.slice(0, 80)))
  expect(unnamed).toEqual([])
})

test.describe('reduced motion', () => {
  test.use({ reducedMotion: 'reduce' })
  test('loads and plays without errors', async ({ page }) => {
    const errors = await open(page)
    await page.getByRole('button', { name: 'Play the day' }).click()
    await page.waitForTimeout(2000)
    await page.getByRole('button', { name: 'Pause the day' }).click()
    expect(errors).toEqual([])
  })
})

test.describe('phone', () => {
  test.use({ viewport: { width: 390, height: 844 } })
  test('the verdict action is in the first viewport', async ({ page }) => {
    await open(page)
    const box = await page.getByRole('button', { name: 'Is it worth it for this house?' }).boundingBox()
    expect(box && box.y + box.height).toBeLessThanOrEqual(844)
  })
})

test('market brief shows fact-checked text and its facts', async ({ page }) => {
  await page.goto(`/?day=${DAY}#explore/day`)
  await page.getByRole('button', { name: 'Market brief' }).click()
  const dialog = page.getByRole('dialog', { name: /Market brief/ })
  await dialog.getByRole('button', { name: 'Previous day' }).click()
  await expect(dialog.getByText(/structured facts behind this text/)).toBeVisible({ timeout: 15_000 })
})

test('the way in: three experiments with computed findings, each number labelled, one click from its scenario', async ({ page, request }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1, name: 'Understand energy. Simulate decisions.' })).toBeVisible()
  await expect(page.locator('.masthead nav a')).toHaveText(['Explore', 'Simulate', 'Research'])
  await expect(page.locator('.experiments li')).toHaveCount(3)
  await expect(page.locator('.experiments .kind')).toHaveText(['Simulated', 'Simulated', 'Simulated'])
  await expect(page.locator('.looks .kind').first()).toHaveText('Synthetic')
  await expect(page.locator('.masthead').getByText('Demo data', { exact: true })).toBeVisible() // this server's data is synthetic, and says so
  const s = (await (await request.post('/v1/market/simulate', { data: { day: '2026-04-02', wind_scale: 0.25 } })).json()).payload.summary
  const wind = page.getByRole('link', { name: /What if the wind stopped blowing/ })
  await expect(wind).toContainText(`from ${s.mean_price_base.toFixed(0)} to ${s.mean_price_scenario.toFixed(0)} €/MWh`, { timeout: 20_000 })
  await wind.click()
  await expect(page.locator('.experiment-bar b')).toHaveText('Calm day')
  await expect(page).toHaveURL(/wind=25.*#simulate\/market$/)
  expect(errors).toEqual([])
})

test('a sheet takes the keyboard, keeps it, and gives it back', async ({ page }) => {
  await open(page)
  const opener = page.getByRole('button', { name: 'Is it worth it for this house?' })
  await opener.press('Enter')
  const sheet = page.getByRole('dialog')
  await expect(sheet).toBeFocused()
  for (let i = 0; i < 3; i++) await page.keyboard.press('Tab')
  expect(await sheet.evaluate((d) => d.contains(document.activeElement))).toBe(true)
  await page.keyboard.press('Escape')
  await expect(sheet).toHaveCount(0)
  await expect(opener).toBeFocused()
})

test.describe('phone, labels', () => {
  test.use({ viewport: { width: 390, height: 844 } })
  test('the data mode and the demo flag are on the first screen', async ({ page }) => {
    await open(page)
    await expect(page.locator('.mode-strip').getByText('Simulation')).toBeInViewport()
    await expect(page.locator('.mode-strip').getByText('Demo data')).toBeInViewport()
  })
})

test('the investment page compares solar panels with the same house without them', async ({ page, request }) => {
  await page.goto('/?day=2026-03-10#simulate/household/investment')
  await page.getByRole('button', { name: 'Solar panels' }).click()
  const dialog = page.getByRole('dialog', { name: 'Is solar worth it for this house?' })
  await dialog.getByRole('button', { name: 'Compare options' }).click()
  await expect(dialog.locator('.verdict-flag')).toHaveCount(3, { timeout: 30_000 })
  await expect(dialog.getByText('Used at home')).toBeVisible()
  const api = (await (await request.post('/v1/home/investments', { data: { profile: { ...PROFILE, battery: null, solar: { ...PROFILE.solar, capacity_kwp: 0 } }, lifetime_years: 25, annual_savings_degradation: 0.005,
    options: [{ label: '4 kWp', capex_eur: 5500, battery: null, solar_kwp_added: 4, upkeep_eur_per_year: 60 }] } })).json()).payload
  const pb = api.options[0].by_policy.no_battery.simple_payback_years
  await expect(dialog.locator('.verdict-flag').first()).toContainText(pb == null ? "Doesn't pay back" : `Pays for itself in ${pb.toFixed(1)} years`)
  await dialog.getByRole('button', { name: 'Batteries' }).click() // the other question starts afresh
  await expect(dialog.locator('.verdict-flag')).toHaveCount(0)
})
