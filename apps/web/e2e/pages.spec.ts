import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

// Reading pages on the SYNTHETIC test server: numbers on screen equal the API's, and each page passes an accessibility scan.
const DAY = '2026-04-02'

test('compare: one column per scenario, with the API’s own numbers', async ({ page, request }) => {
  await page.goto(`/?day=${DAY}#simulate/market/compare`)
  const table = page.getByRole('region', { name: 'Scenario comparison table' })
  await expect(table.getByRole('columnheader', { name: /Calm day/ })).toBeVisible({ timeout: 20_000 })
  const api = (await (await request.post('/v1/market/compare', { data: { day: DAY, scenarios: [{ label: 'Twice the wind', wind_scale: 2 }] } })).json()).payload
  const row = table.getByRole('row', { name: /Average price/ })
  await expect(row.getByRole('cell').nth(0).locator('b')).toHaveText(api.columns[0].price_mean.toFixed(1))
  await expect(row.getByRole('cell').nth(3).locator('b')).toHaveText(api.columns[1].price_mean.toFixed(1))
  await page.getByRole('button', { name: 'Remove Calm day' }).click()
  await expect(table.getByRole('columnheader', { name: /Calm day/ })).toHaveCount(0)
})

test('lab: every experiment has an answer, a method and its limits', async ({ page, request }) => {
  await page.goto('/#research')
  const lab = (await (await request.get('/v1/lab')).json()).payload
  await expect(page.locator('.experiment')).toHaveCount(lab.experiments.length, { timeout: 20_000 })
  await expect(page.locator('.coupling tbody tr')).toHaveCount(lab.coupling.length)
  for (const s of await page.locator('.experiment').all()) {
    await expect(s.locator('.exp-text > p')).not.toBeEmpty()
    await expect(s.getByText('Limits', { exact: true })).toBeVisible()
  }
  const said = await page.locator('.lab-index, .exp-text > p, .bars-label, .ci').allInnerTexts()
  expect(said.join(' ')).not.toMatch(/undefined|NaN|_/)
})

test('lab: real results are not labelled as demo data', async ({ page }) => {
  await page.goto('/#research')
  await expect(page.getByText('The results on this page are real')).toBeVisible()
  await expect(page.locator('.modes .demo')).toHaveCount(0)
})

test('everyday: the saving on screen is the API’s, and leaving an appliance out changes it', async ({ page }) => {
  await page.goto(`/?day=${DAY}#simulate/household/appliances`)
  const res = await page.waitForResponse((r) => r.url().endsWith('/v1/everyday/plan') && r.ok())
  const plan = (await res.json()).payload
  await expect(page.getByRole('heading', { level: 1 })).toContainText(`€${plan.saving_eur.toFixed(2)}`)
  await page.getByRole('checkbox', { name: 'Electric sauna' }).uncheck()
  await expect(page.locator('.ds-row')).toHaveCount(plan.loads.length - 1)
})

test('community: homes can be added, and every split adds up to the same gain', async ({ page }) => {
  await page.goto(`/?day=${DAY}#simulate/community`)
  await page.locator('summary', { hasText: 'Add a home' }).click()
  await page.getByRole('group', { name: 'Add a home' }).getByRole('button', { name: 'House with solar', exact: true }).click()
  const res = await page.waitForResponse((r) => r.url().endsWith('/v1/community/simulate') && r.ok() && r.request().postDataJSON().members.length === 5)
  const p = (await res.json()).payload
  for (const m of Object.values(p.methods) as { saving_eur: number[] }[]) expect(m.saving_eur.reduce((a, b) => a + b, 0)).toBeCloseTo(p.saving_eur, 2)
  await expect(page.locator('.split tbody tr')).toHaveCount(6)
})

test('community: a home and the square can be changed in the village, alone and together', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto(`/?day=${DAY}#simulate/community`)
  await expect(page.locator('.village canvas')).toBeVisible({ timeout: 20_000 })
  await expect(page.locator('.village-tag')).toHaveCount(5) // four homes and the grid
  const panel = page.getByRole('complementary', { name: 'Build the community' })
  await panel.getByRole('button', { name: 'Your house', exact: true }).click()
  const changed = page.waitForResponse((r) => r.url().endsWith('/v1/community/simulate') && r.ok() && r.request().postDataJSON().members[3].profile?.battery?.capacity_kwh === 12.5)
  await panel.getByRole('button', { name: 'More: Own battery' }).click()
  await changed
  const shared = page.waitForResponse((r) => r.url().endsWith('/v1/community/simulate') && r.ok() && r.request().postDataJSON().shared_chargers === 1)
  await panel.getByRole('button', { name: 'More: Car chargers' }).click()
  const p = (await (await shared).json()).payload
  // energy is conserved in every quarter-hour: what all homes and the square take, net, is what crosses the grid connection
  const c = p.series.together
  c.import_kw.forEach((x: number, i: number) => expect(c.homes.reduce((s: number, h: { net_kw: number[] }) => s + h.net_kw[i], 0) + c.common.net_kw[i]).toBeCloseTo(x - c.export_kw[i], 1))
  await page.getByRole('button', { name: 'Each alone' }).click()
  await expect(page.locator('.village .detail')).toContainText('by itself')
  await page.getByRole('button', { name: 'Table', exact: true }).click()
  await expect(page.locator('.village-table tbody tr')).toHaveCount(5) // four homes and the square
  await expect(page.locator('.village canvas')).toHaveCount(0)
  expect(errors).toEqual([])
})

test('alerts: a wrong key is refused in words', async ({ page }) => {
  await page.goto(`/?day=${DAY}#simulate/household/appliances`)
  await page.getByLabel('Access key').fill('not-a-key')
  await page.getByRole('button', { name: 'Open my alerts' }).click()
  await expect(page.getByRole('alert')).toBeVisible()
  // the refused key must not be sent with the page's other requests
  const plan = page.waitForResponse((r) => r.url().endsWith('/v1/everyday/plan'))
  await page.getByRole('checkbox', { name: 'Electric sauna' }).uncheck()
  expect((await plan).status()).toBe(200)
})

test('Finnish: the pages switch language and the choice survives a reload', async ({ page }) => {
  await page.goto('/#simulate/household/appliances')
  await page.getByRole('button', { name: 'FI, suomi' }).click()
  await expect(page.getByText('Mitä haluat käyttää?')).toBeVisible()
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('lang', 'fi')
  await page.getByRole('link', { name: 'Markkinat' }).click()
  await expect(page.getByText('Tämä sivu on toistaiseksi vain englanniksi.')).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
})

for (const [hash, width] of [['explore', 1440], ['explore', 768], ['explore', 390], ['explore/day', 1440], ['explore/forecast', 1440], ['simulate/market', 1440], ['simulate/market', 390], ['simulate/market/compare', 1440],
  ['simulate/community', 1440], ['simulate/community', 768], ['simulate/community', 390], ['simulate/household', 1440], ['simulate/household', 768], ['simulate/household', 390], ['simulate/household/appliances', 1000], ['simulate/household/appliances', 390],
  ['simulate/household/investment', 1440], ['research', 1440]] as const) {
  test(`accessibility: ${hash} at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    // with a scenario set, so that the scale bar, the ids and the comparison tables are scanned as well
    await page.goto(`/?day=${DAY}${hash.startsWith('simulate') ? '&wind=25' : ''}#${hash}`)
    await expect(page.getByRole('heading', { level: 1 }).last()).toBeVisible({ timeout: 20_000 })
    await page.waitForLoadState('networkidle')
    const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
    expect(r.violations.map((v) => `${v.id}: ${v.nodes.slice(0, 4).map((n) => `${n.target} ${n.any[0]?.message ?? ''}`).join(' | ')}`)).toEqual([])
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
  })
}
