// Visual QA capture: waits for WebGL scenes to draw (the in-app pane throttles hidden pages), then screenshots.
// node scripts-capture.mjs <url> <outdir> [WxH,...]
import { chromium } from '@playwright/test'
const [url, out, sizes = '1280x800,749x730'] = process.argv.slice(2)
const browser = await chromium.launch({ channel: 'msedge' })
for (const s of sizes.split(',')) {
  const [w, h] = s.split('x').map(Number)
  const page = await browser.newPage({ viewport: { width: w, height: h } })
  await page.goto(url)
  await page.locator('canvas:visible').first().waitFor({ timeout: 15000 }).catch(() => {})
  await page.waitForTimeout(6000)
  await page.screenshot({ path: `${out}/${s}.png`, fullPage: w < 961 })
  await page.close()
}
await browser.close()
