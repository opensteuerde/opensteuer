import { createServer } from 'node:net';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { defineConfig } from '@playwright/test';
import { introSeen } from './e2e/intro-seen';

/** Asks the OS for a free port; the value is kept in the environment so test workers see the same one. */
async function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const address = server.address();
      server.close(() => (address && typeof address === 'object' ? resolve(address.port) : reject(new Error('no port'))));
    });
  });
}

// The config is loaded again in every worker; only the first load (the runner) sets things up.
if (!process.env.E2E_PORT) {
  process.env.E2E_PORT = String(await freePort());
  process.env.E2E_MAP_PORT = String(await freePort());
  process.env.E2E_DATABASE_DIR ??= mkdtempSync(join(tmpdir(), 'opensteuer-e2e-'));
  // Never reuse the database of an earlier run, even when the directory is given from outside.
  for (const part of ['', '-wal', '-shm']) rmSync(join(process.env.E2E_DATABASE_DIR, `e2e.db${part}`), { force: true });
}
const port = process.env.E2E_PORT;
const map = `http://127.0.0.1:${process.env.E2E_MAP_PORT}`;

export default defineConfig({
  testDir: './e2e',
  // Patience for a loaded machine.
  timeout: 1_500_000,
  expect: { timeout: 30_000 },
  workers: 1,
  // The parts of the CI (--shard) split single tests, not whole files.
  fullyParallel: true,
  globalSetup: './e2e/setup.ts',
  globalTeardown: './e2e/teardown.ts',
  reporter: process.env.PLAYWRIGHT_JSON_OUTPUT_NAME ? [['list'], ['json']] : [['list']],
  outputDir: join(process.env.E2E_DATABASE_DIR ?? tmpdir(), 'results'),
  // Without a limit a wrong name of a button only shows after the whole test time.
  use: { actionTimeout: 60_000, navigationTimeout: 120_000, baseURL: `http://127.0.0.1:${port}`, storageState: introSeen(`http://127.0.0.1:${port}`), locale: 'de-DE', acceptDownloads: true },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
  webServer: [
    // No test asks the real map services.
    { command: `node e2e/fake-map.mjs ${process.env.E2E_MAP_PORT}`, url: map, reuseExistingServer: false },
    {
      // Backend with a temporary SQLite file serving the built SPA and the API on one port.
      command: `uv run --locked opensteuer-app serve --web web/dist --database sqlite:///${process.env.E2E_DATABASE_DIR}/e2e.db --host 127.0.0.1 --port ${port}`,
      cwd: '..',
      env: { OPENSTEUER_GEOCODER_URL: map, OPENSTEUER_ROUTER_URL: map },
      url: `http://127.0.0.1:${port}/api/catalogue`,
      reuseExistingServer: false,
      timeout: 300_000,
    },
  ],
});
