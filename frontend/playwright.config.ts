import { defineConfig } from '@playwright/test';

const origin = 'http://127.0.0.1:3100';

export default defineConfig({
  testDir: './e2e',
  use: {
    baseURL: origin,
    launchOptions: {
      executablePath: process.env.JOBSLEUTH_CHROMIUM || undefined,
    },
  },
  webServer: {
    command: 'npm run dev -- --hostname 127.0.0.1 --port 3100',
    url: origin,
    env: {
      NEXT_PUBLIC_BACKEND_URL: 'http://127.0.0.1:3101',
      NEXT_PUBLIC_SUPABASE_URL: 'http://127.0.0.1:3102',
      NEXT_PUBLIC_SUPABASE_KEY: 'synthetic-browser-test-key',
      NEXT_TELEMETRY_DISABLED: '1',
    },
    timeout: 90_000,
  },
});
