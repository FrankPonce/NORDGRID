// Contact sheet of every surface, safe to share: captured from the e2e server, whose prices, flows and forecasts are
// SYNTHETIC (the real price source is licensed for private/internal use only, see docs/data_sources.md).
// 1. npm run build   2. uv run python -m nordgrid.devtools.e2e_server --port 8020
// 3. node scripts-contact-sheet.mjs <shots dir> <out.png>
import { chromium } from '@playwright/test'
import { mkdir, readFile } from 'node:fs/promises'
import { join } from 'node:path'

const [shots, out, base = 'http://localhost:8020'] = process.argv.slice(2)
await mkdir(shots, { recursive: true })
const HOME = '/?day=2026-03-10#simulate/household', MARKET = '/?day=2026-04-02#simulate/market', TOMORROW = '/?day=2026-03-28#explore/forecast'
const compare = async (p) => {
  await p.getByRole('button', { name: 'Compare options' }).click()
  await p.locator('.verdict-flag').first().waitFor({ timeout: 30000 })
}
const scenario = async (p) => {
  await p.getByRole('button', { name: 'Twice the wind' }).click()
  await p.locator('.impact dd').first().waitFor({ timeout: 30000 })
  await p.mouse.move(640, 60)
}
const village = async (p) => {
  await p.locator('summary', { hasText: 'Add a home' }).click()
  await p.locator('.adders').getByRole('button', { name: 'Apartment building, 12 flats' }).click()
  await p.locator('.adders').getByRole('button', { name: 'House with an electric car' }).click()
  for (const x of ['Shared battery', 'Shared battery', 'Shared battery', 'Shared solar', 'Shared solar', 'Shared solar', 'Car chargers', 'Car chargers', 'Car chargers']) await p.getByRole('button', { name: `More: ${x}` }).click()
  await p.waitForTimeout(1000)
  await p.locator('.community[aria-busy=false] .village .detail').waitFor({ timeout: 40000 })
}
const closeup = async (p) => {
  await p.waitForTimeout(3000)
  await p.locator('.zone-note', { hasText: 'Finland' }).click()
}
const tour = async (p) => { // the stop after the wind has dropped
  await p.getByRole('button', { name: 'Pause the tour' }).click()
  await p.getByRole('button', { name: 'Next', exact: true }).click()
  await p.locator('.tour').getByText('MW').waitFor({ timeout: 30000 })
}
const alone = async (p) => { await p.waitForTimeout(3000); await p.getByRole('button', { name: 'Only the scene' }).click() }
const VILLAGE = (t) => `/?day=2026-04-02&t=${t}#simulate/community`
const desk = { width: 1280, height: 800 }, phone = { width: 390, height: 844 }
const VIEWS = [
  { id: 'closeup', label: 'Finland at night', note: 'Power stations sized by output, towns and roads lit as from space, and the village the next scale zooms into', url: '/?day=2026-04-02&t=21:00#simulate/market', size: { width: 1600, height: 900 }, act: closeup },
  { id: 'overview', label: 'Explore', note: 'The Nordic power system at night, and two ways in', url: '/?day=2026-04-02#explore', size: desk },
  { id: 'market', label: 'Market', note: 'Zone prices and interconnector flows on real terrain', url: MARKET, size: desk },
  { id: 'scenario', label: 'Market scenario', note: 'Twice the wind, followed through to one house’s bill', url: MARKET, size: desk, act: scenario },
  { id: 'home', label: 'Household', note: 'When to charge the battery, and what it saves', url: HOME, size: desk },
  { id: 'showroom', label: 'Investment', note: 'Which battery size pays for itself, if any', url: '/?day=2026-03-10#simulate/household/investment', size: desk, act: compare },
  { id: 'tomorrow', label: 'Forecast', note: 'Day-ahead demand and solar, with the track record', url: TOMORROW, size: desk },
  { id: 'village', label: 'Community, noon', note: 'Homes sharing solar, a battery and car chargers', url: VILLAGE('12:00'), size: desk, act: village },
  { id: 'village-evening', label: 'Community, evening', note: 'Windows follow use, beads follow power', url: VILLAGE('21:00'), size: desk, act: village },
  { id: 'everyday', label: 'Appliances', note: 'When to run appliances, for homes without equipment', url: '/?day=2026-04-02#simulate/household/appliances', size: desk },
  { id: 'lab', label: 'Research', note: 'What was tested, and how far to trust it', url: '/#research', size: desk },
  { id: 'tour', label: 'Guided tour', note: 'Five stops from the Nordic grid to one battery’s economics', url: '/?day=2026-04-02&tour', size: desk, act: tour },
  { id: 'home-alone', label: 'Household, only the scene', note: 'One button hides the panels', url: '/?day=2026-03-10&t=21:00#simulate/household', size: desk, act: alone },
  { id: 'phone-overview', label: 'Explore', url: '/?day=2026-04-02#explore', size: phone },
  { id: 'phone-market', label: 'Market', url: MARKET, size: phone },
  { id: 'phone-home', label: 'Household', url: HOME, size: phone },
  { id: 'phone-village', label: 'Community, Finnish', url: '/?day=2026-04-02&lang=fi#simulate/community', size: phone },
  { id: 'phone-everyday', label: 'Appliances, Finnish', url: '/?day=2026-04-02&lang=fi#simulate/household/appliances', size: phone },
]

const browser = await chromium.launch({ channel: 'msedge', args: process.platform === 'win32' ? ['--use-angle=d3d11', '--ignore-gpu-blocklist'] : [] }) // a real GPU: without one the village drops its blur
const shoot = async (v) => {
  const page = await browser.newPage({ viewport: v.size, deviceScaleFactor: 1.5 })
  page.on('pageerror', (e) => console.error(v.id, e.message))
  await page.goto(base + v.url)
  if (!/#(simulate\/market\/compare|simulate\/household\/appliances|research)$/.test(v.url)) await page.locator('canvas:visible').first().waitFor({ timeout: 25000 }) // Home's canvas stays mounted but hidden elsewhere
  if (v.id !== 'tour') await page.locator('.insight h1:visible, .explore h1:visible, .page h1:visible').first().waitFor({ timeout: 25000 })
  if (v.act) await v.act(page)
  await page.waitForTimeout(6000) // let the models load and the camera settle
  await page.screenshot({ path: join(shots, `${v.id}.png`) })
  await page.close()
  console.log('captured', v.id)
}
// two at a time: more would starve the WebGL scenes of GPU time
const heavy = (v) => v.id.startsWith('village'), queue = VIEWS.filter((v) => !heavy(v))
await Promise.all([0, 1].map(async () => { while (queue.length) await shoot(queue.shift()) }))
for (const v of VIEWS.filter(heavy)) await shoot(v)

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
.hero { margin-bottom: 40px } .more { display: grid; grid-template-columns: repeat(5, 1fr); gap: 32px } h2 { margin: 56px 0 24px; font-size: 26px }
 img { display: block; width: 100%; border: 1px solid rgba(150,190,220,.28); border-radius: 8px }
figcaption { display: flex; gap: 14px; margin-top: 12px } footer { margin-top: 48px; padding-top: 20px; border-top: 1px solid rgba(150,190,220,.2); font-size: 17px }
</style><header><h1>NORDGRID</h1><p>Understand energy. Simulate decisions.</p></header>
<div class="hero">${await figs('closeup')}</div>
<div class="main">${await figs('overview', 'tour', 'market', 'scenario', 'village', 'village-evening', 'home', 'home-alone', 'showroom', 'tomorrow', 'everyday', 'lab')}</div>
<h2>On a phone</h2>
<div class="more">${await figs('phone-overview', 'phone-market', 'phone-home', 'phone-village', 'phone-everyday')}</div>
<footer>Live at nord-grid.vercel.app. Prices, flows, forecasts and savings shown here are synthetic demo data. Terrain: NOAA ETOPO 2022. Real results: the locked-test line on Forecast and everything in Research, scored on Fingrid data (CC BY 4.0) and published prices.</footer>`
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1.5 })
await page.setContent(html)
await page.evaluate(() => document.fonts.ready)
await page.screenshot({ path: out, fullPage: true })
await browser.close()
console.log('wrote', out)
