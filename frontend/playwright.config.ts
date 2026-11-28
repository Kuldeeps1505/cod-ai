import { defineConfig, devices } from '@playwright/test';

const external = process.env.CODAI_E2E_URL;
export default defineConfig({
  testDir: './tests',
  timeout: 90000,
  expect: { timeout: 15000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: 'list',
  use: { ...devices['Desktop Chrome'], baseURL: external || 'http://127.0.0.1:3100', trace: 'retain-on-failure' },
  webServer: external ? undefined : [
    {
      command: '${CODAI_TEST_PYTHON:-python3} ../scripts/e2e_backend.py',
      url: 'http://127.0.0.1:8180/health/ready', reuseExistingServer: false, timeout: 30000,
    },
    {
      command: 'API_UPSTREAM=http://127.0.0.1:8180 NEXT_TELEMETRY_DISABLED=1 npm run dev -- --webpack -H 127.0.0.1 -p 3100',
      url: 'http://127.0.0.1:3100', reuseExistingServer: false, timeout: 90000,
    },
  ],
});
