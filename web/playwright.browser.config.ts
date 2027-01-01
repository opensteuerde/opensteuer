import { mkdtempSync } from 'node:fs';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { defineConfig } from '@playwright/test';
import { introSeen } from './e2e/intro-seen';

// The browser edition as a plain web host would serve it: `pnpm build:browser`, then `pnpm e2e:browser`.
if (!process.env.E2E_STATIC_PORT) {
  process.env.E2E_STATIC_PORT = await new Promise<string>((resolve) => {
    const server = createServer().listen(0, '127.0.0.1', () => {
      const address = server.address();
      server.close(() => resolve(String(typeof address === 'object' ? address?.port : address)));
    });
  });
}
const url = `http://127.0.0.1:${process.env.E2E_STATIC_PORT}`;

export default defineConfig({
  testDir: './e2e-browser',
  // Patience for a loaded machine; every page starts Python first.
  timeout: 900_000,
  expect: { timeout: 120_000 },
  workers: 1,
  reporter: process.env.PLAYWRIGHT_JSON_OUTPUT_NAME ? [['list'], ['json']] : [['list']],
  outputDir: mkdtempSync(join(tmpdir(), 'opensteuer-e2e-browser-')),
  use: { actionTimeout: 120_000, navigationTimeout: 240_000, baseURL: url, storageState: introSeen(url), locale: 'de-DE', acceptDownloads: true },
  // No test may reach the internet, least of all a real provider of language models.
  projects: [{ name: 'chromium', use: { browserName: 'chromium', launchOptions: { args: ['--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1'] } } }],
  webServer: { command: `node e2e-browser/static-server.mjs dist-browser ${process.env.E2E_STATIC_PORT}`, url, reuseExistingServer: false },
});
