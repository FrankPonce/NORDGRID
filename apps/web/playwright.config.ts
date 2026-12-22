import { mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig } from '@playwright/test'

// Browser profiles go to the repo's drive: the Windows system drive may be full.
if (process.platform === 'win32') {
  const scratch = fileURLToPath(new URL('../../data/tmp', import.meta.url))
  mkdirSync(scratch, { recursive: true })
  process.env.TEMP = process.env.TMP = scratch
}

// Browser tests run against the production build served by a throwaway API with SYNTHETIC fixture prices.
// PW_BASE_URL=https://... runs them against a deployed demo instead (its compute limit applies: use --workers=1).
// Uses the Microsoft Edge already installed on Windows (no browser download).
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  expect: { timeout: process.env.CI ? 15_000 : 5_000 }, // CI draws the 3D scenes without a graphics card and can stall for seconds
  retries: 0,
  fullyParallel: true,
  workers: process.env.CI ? 2 : 4,
  reporter: [['list']],
  use: {
    baseURL: process.env.PW_BASE_URL ?? 'http://127.0.0.1:8020',
    channel: process.env.PW_CHANNEL ?? 'msedge',
    // PW_SOFTWARE=1 draws WebGL without a graphics card, as the CI machines do
    launchOptions: { args: process.env.PW_SOFTWARE ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : [] },
    viewport: { width: 1440, height: 900 },
  },
  webServer: process.env.PW_BASE_URL ? undefined : {
    command: 'npm run build && uv run --project ../.. --no-sync python -m nordgrid.devtools.e2e_server --port 8020',
    url: 'http://127.0.0.1:8020/v1/health',
    timeout: 120_000,
    reuseExistingServer: false,
  },
})
