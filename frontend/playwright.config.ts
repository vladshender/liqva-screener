import { defineConfig } from '@playwright/test';
import { resolve } from 'node:path';

process.env.PLAYWRIGHT_BROWSERS_PATH ??= resolve('..', '.cache', 'ms-playwright');

export default defineConfig({
  testDir: './e2e',
  testMatch: process.env.LIQVA_SYNC_REAL ? '**/sync-real.spec.ts' : '**/*.spec.ts',
  testIgnore: process.env.LIQVA_SYNC_REAL ? [] : ['**/sync-real.spec.ts'],
  use: { baseURL: 'http://127.0.0.1:8765', viewport: { width: 1440, height: 900 } },
});
