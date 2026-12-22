// Contact sheet of every surface, safe to share: captured from the e2e server, whose prices, flows and forecasts are
// SYNTHETIC (the real price source is licensed for private/internal use only, see docs/data_sources.md).
// 1. npm run build   2. uv run python -m nordgrid.devtools.e2e_server --port 8020
// 3. node scripts-contact-sheet.mjs <shots dir> <out.png>
import { chromium } from '@playwright/test'
import { mkdir, readFile } from 'node:fs/promises'
import { join } from 'node:path'

const [shots, out, base = 'http://localhost:8020'] = process.argv.slice(2)
await mkdir(shots, { recursive: true })
const HOME = '/?day=2026-03-10', MARKET = '/?day=2026-04-02#market', TOMORROW = '/?day=2026-03-28#tomorrow'
const compare = async (p) => {
  await p.getByRole('button', { name: 'Compare options' }).click()
  await p.locator('.verdict-flag').first().waitFor({ timeout: 30000 })
}
const scenario = async (p) => {
  await p.getByRole('button', { name: 'Twice the wind' }).click()
  await p.locator('.impact dd').first().waitFor({ timeout: 30000 })
  await p.mouse.move(640, 60)
}
const desk = { width: 1280, height: 800 }, phone = { width: 390, height: 844 }
const VIEWS = [
  { id: 'overview', label: 'Overview', note: 'One question per scale, each with its current finding', url: '/?day=2026-03-10#overview', size: desk },
  { id: 'market', label: 'Market', note: 'Zone prices and interconnector flows on real terrain', url: MARKET, size: desk },
  { id: 'scenario', label: 'Market scenario', note: 'Twice the wind, followed through to one house’s bill', url: MARKET, size: desk, act: scenario },
  { id: 'home', label: 'Household', note: 'When to charge the battery, and what it saves', url: HOME, size: desk },
  { id: 'showroom', label: 'Investment', note: 'Which battery size pays for itself, if any', url: `${HOME}&sheet=invest`, size: desk, act: compare },
  { id: 'tomorrow', label: 'Forecast', note: 'Day-ahead demand and solar, with the track record', url: TOMORROW, size: desk },
  { id: 'home-table', label: 'Household, table view', url: HOME, size: desk, act: (p) => p.getByRole('button', { name: 'Table' }).click() },
  { id: 'phone-overview', label: 'Overview, phone', url: '/?day=2026-03-10#overview', size: phone },
  { id: 'phone-market', label: 'Market, phone', url: MARKET, size: phone },
  { id: 'phone-home', label: 'Household, phone', url: HOME, size: phone },
]

const browser = await chromium.launch({ channel: 'msedge' })
const shoot = async (v) => {
  const page = await browser.newPage({ viewport: v.size, deviceScaleFactor: 1.5 })
  page.on('pageerror', (e) => console.error(v.id, e.message))
  await page.goto(base + v.url)
  await page.locator('canvas:visible').first().waitFor({ timeout: 15000 }) // Home's canvas stays mounted but hidden elsewhere
  await page.locator('.insight h1, .overview h1').first().waitFor({ timeout: 15000 })
  if (v.act) await v.act(page)
  await page.waitForTimeout(6000) // let the models load and the camera settle
  await page.screenshot({ path: join(shots, `${v.id}.png`) })
  await page.close()
  console.log('captured', v.id)
}
// three at a time: quick, without starving the WebGL scenes of GPU time
const queue = [...VIEWS]
await Promise.all([0, 1, 2].map(async () => { while (queue.length) await shoot(queue.shift()) }))

const fig = async (id) => {
  const v = VIEWS.find((x) => x.id === id)
  const src = `data:image/png;base64,${(await readFile(join(shots, `${id}.png`))).toString('base64')}`
  return `<figure><img src="${src}"><figcaption><b>${v.label}</b>${v.note ? `<span>${v.note}</span>` : ''}</figcaption></figure>`
}
const figs = async (...ids) => (await Promise.all(ids.map(fig))).join('')
const font = async (f) => `data:font/woff2;base64,${(await readFile(`node_modules/@fontsource/schibsted-grotesk/files/schibsted-grotesk-latin-${f}-normal.woff2`)).toString('base64')}`
const html = `<style>
@font-face { font-family: SG; font-weight: 400; src: url(${await font(400)}) } @font-face { font-family: SG; font-weight: 700; src: url(${await font(700)}) }
* { box-sizing: border-box; margin: 0 } body { width: 1920px; padding: 72px; background: #070b10; color: #e8eef3; font: 400 20px/1.4 SG }
header { display: flex; justify-content: space-between; align-items: end; margin-bottom: 44px } h1 { font-size: 40px; letter-spacing: .24em; line-height: 1 }
header p, footer, span { color: #a3b4c3 } .main { display: grid; grid-template-columns: 1fr 1fr; gap: 40px 32px }
.more { display: grid; grid-template-columns: 1fr 1fr 1fr 2.85fr; gap: 32px; margin-top: 40px } .side { display: grid; gap: 28px; align-content: space-between }
.side { grid-template-columns: 1fr } img { display: block; width: 100%; border: 1px solid rgba(150,190,220,.28); border-radius: 8px }
figcaption { display: flex; gap: 14px; margin-top: 12px } footer { margin-top: 48px; padding-top: 20px; border-top: 1px solid rgba(150,190,220,.2); font-size: 17px }
</style><header><h1>NORDGRID</h1><p>Understand energy. Simulate decisions.</p></header>
<div class="main">${await figs('overview', 'market', 'scenario', 'home', 'showroom', 'tomorrow')}</div>
<div class="more">${await figs('phone-overview', 'phone-market', 'phone-home')}<div class="side">${await figs('home-table')}</div></div>
<footer>Work in progress. Prices, flows, forecasts and savings shown here are synthetic demo data. Terrain: NOAA ETOPO 2022. The locked-test line on Forecast is the forecast model’s actual record, scored on Fingrid data (CC BY 4.0).</footer>`
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1.5 })
await page.setContent(html)
await page.evaluate(() => document.fonts.ready)
await page.screenshot({ path: out, fullPage: true })
await browser.close()
console.log('wrote', out)
