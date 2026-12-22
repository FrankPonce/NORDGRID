import { defineConfig } from '@playwright/test'

// Browser tests run against the production build served by a throwaway API with SYNTHETIC fixture prices.
// Uses the Microsoft Edge already installed on Windows (no browser download).
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  retries: 0,
  fullyParallel: true,
  workers: process.env.CI ? 2 : 4,
  reporter: [['list']],
  use: {
    baseURL: 'http://127.0.0.1:8020',
    channel: process.env.PW_CHANNEL ?? 'msedge',
    viewport: { width: 1440, height: 900 },
  },
  webServer: {
    command: 'npm run build && uv run --project ../.. --no-sync python -m nordgrid.devtools.e2e_server --port 8020',
    url: 'http://127.0.0.1:8020/v1/health',
    timeout: 120_000,
    reuseExistingServer: false,
  },
})
