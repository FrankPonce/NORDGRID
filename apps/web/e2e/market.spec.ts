import { expect, test, type Page } from '@playwright/test'

// The e2e server seeds SYNTHETIC Fingrid series + neighbour prices for this day (devtools/fixtures.seed_fi_day).
const DAY = '2026-04-02'

async function open(page: Page) {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto(`/?day=${DAY}#simulate/market`)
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
  await expect(card.locator('.lines dd').nth(1)).toHaveText(`${Math.round(scene.zones.FI.demand_mw[h]).toLocaleString('en-GB')} MW`)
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
  await page.goto('/?day=2026-03-28#explore/forecast')
  await expect(page.getByRole('heading', { level: 1, name: /demand peaks at|demand forecast/ })).toBeVisible({ timeout: 20_000 })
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
  await expect(page.getByRole('img', { name: /Hourly forecast for 28 Mar 2026/ })).toBeVisible()
  await expect(page.locator('.tomorrow-flat tbody tr')).toHaveCount(24)
  expect(errors).toEqual([])
})

test('a scenario carries through to the household, with the numbers the API returns', async ({ page, request }) => {
  await open(page)
  await page.getByRole('button', { name: 'Twice the wind' }).click()
  const impact = page.locator('.impact dd')
  await expect(impact).toHaveCount(2, { timeout: 20_000 })
  const profile = { consumption: { annual_kwh: 6000, heating: 'none', source: 'synthetic' }, solar: { capacity_kwp: 6, tilt_deg: 35, azimuth_deg: 180 },
    battery: { capacity_kwh: 10, max_charge_kw: 5, max_discharge_kw: 5, reserve_kwh: 1, eta_charge: 0.95, eta_discharge: 0.95, wear_eur_per_kwh: 0.03, allow_grid_charging: true, allow_export_from_battery: false } }
  const h = (await (await request.post('/v1/market/household-impact', { data: { day: DAY, wind_scale: 2, profile } })).json()).payload.household
  await expect(impact.nth(0)).toHaveText(`€${h.base_cost_eur.no_battery.toFixed(2)} → €${h.scenario_cost_eur.no_battery.toFixed(2)}`)
  await expect(page.locator('.masthead .modes .on')).toHaveText('Simulation')
  await page.getByRole('button', { name: 'Reset', exact: true }).click()
  await expect(page.locator('.masthead .modes .on')).toHaveText('Replay')
})

test('one experiment, three scales: the same scenario, day and baseline from the market to the home', async ({ page, request }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto(`/?day=${DAY}&wind=25#simulate/market`)
  const id = page.locator('.basis summary')
  await expect(id).toBeVisible({ timeout: 20_000 })
  const shown = await id.textContent()
  const sim = (await (await request.post('/v1/market/simulate', { data: { day: DAY, wind_scale: 0.25 } })).json()).payload
  expect(shown).toContain(sim.scenario_id.slice(4, 10))
  // set the clock here, find it unchanged on the other scales
  await page.getByRole('slider', { name: 'Hour of the day' }).focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.locator('.clock-time')).toHaveText('18:00')

  const shared = page.waitForResponse((r) => r.url().endsWith('/v1/community/simulate') && r.ok())
  await page.getByRole('link', { name: 'Follow it to the community' }).click()
  const c = (await (await shared).json()).payload
  expect(c.market_scenario.scenario_id).toBe(sim.scenario_id)
  expect(c.simulation_id).not.toBe(sim.scenario_id)
  const eur = (x: number) => `€${x.toFixed(2)}`
  await expect(page.locator('.against tbody tr').first().locator('td').nth(0)).toHaveText(eur(c.market_scenario.baseline.cost_alone_eur))
  await expect(page.locator('.against tbody tr').first().locator('td').nth(1)).toHaveText(eur(c.cost_alone_eur))
  await expect(page.locator('.clock-time')).toHaveText('18:00')

  const solved = page.waitForResponse((r) => /\/v1\/scenes(\/|$)/.test(new URL(r.url()).pathname) && r.ok())
  await page.getByRole('link', { name: 'Follow it home' }).click()
  const h = (await (await solved).json()).payload
  expect(h.market_scenario.scenario_id).toBe(sim.scenario_id)
  const row = page.locator('.receipt .against tbody tr').first().locator('td')
  await expect(row.nth(0)).toHaveText(eur(h.market_scenario.baseline.baseline_cost_eur))
  await expect(row.nth(1)).toHaveText(eur(h.policies.no_battery.cost_eur))
  await expect(page.locator('.clock-time')).toHaveText('18:00')
  await expect(id).toHaveText(shown!)
  await expect(page.locator('.handover, [data-arriving]')).toHaveCount(0, { timeout: 15_000 }) // the zoom between scales cleans up

  // back to the day as it was: the baseline becomes the result
  await page.getByRole('button', { name: 'The day as it was' }).click()
  await expect(page.locator('.receipt .lines dd').first()).toHaveText(eur(h.market_scenario.baseline.baseline_cost_eur), { timeout: 20_000 })
  await expect(page).not.toHaveURL(/wind=/)
  expect(errors).toEqual([])
})

test('a scenario that runs short of power gives no bill on any scale', async ({ page }) => {
  await page.goto(`/?day=${DAY}&nuclear=4400&demand=120&borders=0#simulate/market`)
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Finland runs short of power', { timeout: 20_000 })
  await expect(page.locator('.impact dd')).toHaveCount(0)
  for (const scale of ['community', 'household', 'household/appliances']) {
    await page.goto(`/?day=${DAY}&nuclear=4400&demand=120&borders=0#simulate/${scale}`)
    await expect(page.getByRole('heading', { level: 1, name: /No result here/ })).toBeVisible({ timeout: 20_000 })
    await expect(page.locator('main, .app').first()).not.toContainText('€')
  }
})

for (const [old, now] of [['#overview', 'explore'], ['#market', 'simulate/market'], ['#compare', 'simulate/market/compare'], ['#home', 'simulate/household'], ['#everyday', 'simulate/household/appliances'],
  ['#community', 'simulate/community'], ['#tomorrow', 'explore/forecast'], ['#lab', 'research'], ['?sheet=lab', 'research'], ['?sheet=invest', 'simulate/household/investment'], [`?day=${DAY}`, 'simulate/household'], ['?sheet=brief', 'explore/day']]) {
  test(`old address ${old} opens ${now}`, async ({ page }) => {
    await page.goto(`/${old}`)
    await expect(page).toHaveURL(new RegExp(`#${now}$`))
    await expect(page.getByRole(now.endsWith('investment') || old.includes('brief') ? 'dialog' : 'heading').first()).toBeVisible({ timeout: 20_000 })
  })
}

test('hours without measured data say so instead of showing zero, and scenarios are held back', async ({ page }) => {
  await page.route('**/v1/market/scene?*', async (route) => {
    const r = await route.fetch(); const body = await r.json(); const s = body.payload
    const gap = (o: Record<string, (number | null)[]>) => { for (const k in o) o[k] = o[k].map((v, i) => (i > 5 ? null : v)) }
    gap(s.flows_mw); gap(s.zones.FI.mix_mw); s.zones.FI.model_price = s.zones.FI.model_price.map(() => null)
    await route.fulfill({ response: r, json: body })
  })
  await open(page)
  const card = page.getByRole('complementary', { name: 'Finland at this hour' })
  await expect(card.getByText('Flow with SE1')).toBeVisible()
  await expect(card.getByText('Import from', { exact: false })).toHaveCount(0)
  await expect(page.locator('.insight .detail')).toContainText('generation data incomplete')
  await expect(page.getByRole('button', { name: 'Calm day' })).toBeDisabled()
})

test('a click on a zone label selects that zone, and not the ground behind the label', async ({ page }) => {
  await open(page)
  const note = page.locator('.zone-note', { hasText: 'Estonia' })
  await expect(note).toBeVisible({ timeout: 15_000 })
  await note.click()
  await expect(note).toHaveClass(/is-selected/)
})
