import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readdirSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, relative } from 'node:path';
import { expect, test, type BrowserContext, type Page } from '@playwright/test';
import { confirm, createCase, heading } from './steps';

const PASSWORD = 'Sonnenblume 7';
const result = (page: Page) => page.getByTestId('result');

/** Fails on every request that is not a file of the build on our own origin. */
function onlyFiles(context: BrowserContext, base: string) {
  const files = new Set(readdirSync('dist-browser', { recursive: true, withFileTypes: true }).filter((f) => f.isFile()).map((f) => `/${relative('dist-browser', join(f.parentPath, f.name))}`));
  const pages = /^\/(|start|uebersicht|geraet|personen|begriffe|fall\/\d+\/[a-z/0-9-]+)$/;
  const seen: string[] = [];
  const foreign: string[] = [];
  context.on('request', (request) => {
    const url = new URL(request.url());
    // Made by the page itself in memory: the start of the worker, files to save.
    if (url.protocol === 'blob:' || url.protocol === 'data:') return;
    seen.push(url.pathname);
    const known = files.has(url.pathname) || (request.isNavigationRequest() && pages.test(url.pathname)) || url.pathname === '/';
    if (url.origin !== base || !known || request.method() !== 'GET' || request.postData()) foreign.push(`${request.method()} ${request.url()}`);
  });
  return { seen, foreign };
}

async function saveBackup(page: Page, password: string): Promise<string> {
  await page.goto('/geraet');
  await page.getByLabel('Mit Passwort schützen').check();
  await page.getByLabel('Passwort', { exact: true }).fill(password);
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Datei speichern' }).click()]);
  expect(file.suggestedFilename()).toMatch(/^opensteuer-\d{4}-\d\d-\d\d\.opensteuer$/);
  await expect(page.getByText('Die Datei liegt jetzt bei deinen Downloads.')).toBeVisible();
  return file.path();
}

test('a case stays on the device, moves with a backup and never leaves it', async ({ page, context, baseURL, browser }) => {
  const { seen, foreign } = onlyFiles(context, baseURL as string);
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(String(error)));

  // The landing page does not wait for the program.
  await page.goto('/');
  await page.getByRole('link', { name: 'Jetzt starten' }).first().click();
  await createCase(page);
  await expect(result(page)).toContainText('€');
  const amount = await result(page).innerText();
  await expect(page.getByText('Deine Angaben liegen nur auf diesem Gerät.')).toBeVisible();

  await page.reload();
  await expect(result(page)).toHaveText(amount);

  const file = await saveBackup(page, PASSWORD);
  expect(readFileSync(file).includes('Mara')).toBe(false);
  await expect(page.getByText(/^Zuletzt gesichert: /)).toBeVisible();
  await page.goto('/uebersicht');
  await expect(result(page)).toHaveText(amount);
  await expect(page.getByRole('complementary', { name: 'Sicherung' })).toHaveCount(0);

  // Everything away, also after a reload.
  await page.goto('/geraet');
  await page.getByRole('button', { name: 'Alles auf diesem Gerät löschen' }).click();
  await page.getByRole('button', { name: 'Alles löschen', exact: true }).click();
  await expect(heading(page)).toContainText('Mach deine Steuererklärung kostenlos selbst');
  await page.goto('/uebersicht');
  await confirm(page);
  // Confirmed before the program was there; it is kept as soon as the pages appear.
  await expect(heading(page)).toContainText('Für welches Jahr?');
  await expect(page.getByText('Mara')).toHaveCount(0);

  // On this device and on another one: the same amount.
  const other = await browser.newContext({ baseURL, locale: 'de-DE' });
  const watched = onlyFiles(other, baseURL as string);
  for (const place of [page, await other.newPage()]) {
    // Loaded on the overview it opens on the page about the device.
    await place.goto(place === page ? '/uebersicht' : '/geraet');
    if (place !== page) await confirm(place);
    await place.locator('input[type=file]').setInputFiles(file);
    await place.getByLabel('Passwort', { exact: true }).fill('falsch');
    await place.getByRole('button', { name: 'Öffnen' }).click();
    await expect(place.getByText('Damit lässt sich die Datei nicht öffnen.', { exact: false })).toBeVisible();
    await place.getByLabel('Passwort', { exact: true }).fill(PASSWORD);
    await place.getByRole('button', { name: 'Öffnen' }).click();
    await expect(result(place)).toHaveText(amount);
  }
  await other.close();

  expect(errors).toEqual([]);
  expect(seen.length).toBeGreaterThan(5);
  expect([...foreign, ...watched.foreign]).toEqual([]);
});

test('a download that breaks off begins again by itself', async ({ page, context }) => {
  let broken = 0;
  await context.route('**/memory.bin.gz', (route) => (broken++ === 0 ? route.abort('connectionreset') : route.continue()));
  await page.goto('/start');
  await createCase(page);
  await expect(result(page)).toContainText('€');
  expect(broken).toBe(2);
});

test('two tabs keep the changes of both, and it starts without a network', async ({ page, context }) => {
  await page.goto('/start');
  await createCase(page);
  await expect(result(page)).toContainText('€');
  const other = await context.newPage();
  await other.goto('/personen');
  await expect(other.getByText('Mara').first()).toBeVisible();

  // Both tabs have their own copy of the program; each loads the case file of the other's person once more.
  const [exported] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Als Datei sichern' }).click()]);
  const text = readFileSync(await exported.path(), 'utf8');
  for (const [tab, name] of [[page, 'Berta'], [other, 'Carl'], [page, 'Dora']] as const) {
    await tab.goto('/uebersicht?fall=1');
    await tab.getByLabel('Gesicherte Datei laden').setInputFiles({ name: 'fall.json', mimeType: 'application/json', buffer: Buffer.from(text.replaceAll('Mara', name)) });
    await expect(tab.getByRole('heading', { level: 1, name })).toBeVisible();
  }
  await other.close();

  await page.waitForFunction(async () => (await navigator.serviceWorker.getRegistration())?.active?.state === 'activated');
  await context.setOffline(true);
  await page.goto('/personen');
  for (const name of ['Mara', 'Berta', 'Carl', 'Dora']) await expect(page.getByText(name).first()).toBeVisible();
  await page.goto('/uebersicht?fall=1');
  await expect(result(page)).toContainText('€');
  await context.setOffline(false);
});

function sample(script: string, ...options: string[]) {
  const path = join(mkdtempSync(join(tmpdir(), 'opensteuer-certificate-')), 'certificate.pdf');
  execFileSync('uv', ['run', '--locked', 'python', `scripts/${script}.py`, path, ...options], { cwd: '..' });
  return { name: 'certificate.pdf', mimeType: 'application/pdf', buffer: readFileSync(path) };
}

test('certificates are read on the device, the values come as a PDF, and the pages are accessible', async ({ page }) => {
  await page.goto('/start');
  await createCase(page);
  await page.goto(`/fall/1/los?s=${encodeURIComponent('f:cert_a:s1')}`);
  const upload = page.getByRole('region', { name: 'Bescheinigung hochladen' });
  await upload.locator('input[type=file]').setInputFiles(sample('sample-certificate'));
  const dialog = page.getByRole('dialog', { name: 'Stimmt das so?' });
  await expect(dialog).toContainText('51.266,00 €');
  await dialog.getByRole('button', { name: 'Abbrechen' }).click();

  // The same case with interest and dividends ticked.
  await page.goto('/uebersicht');
  const [exported] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Als Datei sichern' }).click()]);
  const text = readFileSync(await exported.path(), 'utf8');
  const ticked = text.replace(/"capital":\s*false/, '"capital": true').replaceAll('Mara', 'Berta');
  await page.getByLabel('Gesicherte Datei laden').setInputFiles({ name: 'fall.json', mimeType: 'application/json', buffer: Buffer.from(ticked) });
  await expect(page.getByRole('heading', { level: 1, name: 'Berta' })).toBeVisible();
  await page.goto(`/fall/2/los?s=${encodeURIComponent('f:capital:p1')}`);
  const bank = page.getByRole('region', { name: 'Steuerbescheinigung der Bank' });
  await bank.locator('input[type=file]').setInputFiles(sample('sample-bank-certificate', '--layout', 'table'));
  await expect(dialog).toContainText('1.422,26 €');
  await dialog.getByRole('button', { name: 'Übernehmen' }).click();
  await expect(bank.getByText('Musterbank AG')).toBeVisible();

  // The same look at the values as on the server, kept on the device.
  await page.goto('/fall/1/abgeben');
  await page.getByRole('link', { name: 'Zahlen ansehen' }).click();
  await expect(page.getByText(/^Zahl 1 von/)).toBeVisible();
  const first = await heading(page).innerText();
  await page.getByRole('button', { name: 'Stimmt' }).click();
  await expect(heading(page)).not.toHaveText(first);
  // The backup is written after the confirmation: it is in there, and still known after a reload.
  await page.getByRole('link', { name: 'Übersicht', exact: true }).first().click();
  await page.getByRole('link', { name: /^2025 / }).first().click();
  await expect(page.getByRole('heading', { level: 1, name: 'Mara' })).toBeVisible();
  const [kept] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Als Datei sichern' }).click()]);
  expect(readFileSync(await kept.path(), 'utf8')).toMatch(/"checked":\s*\{\s*"src\.s1\.gross_wage"/);
  await page.goto('/fall/1/abgeben');
  await expect(page.getByRole('link', { name: 'Weiter ansehen' })).toBeVisible();
  await page.getByRole('button', { name: 'Ohne Vergleich weiter' }).click();
  const [pdf] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: /Alle Werte als PDF/ }).click()]);
  expect(pdf.suggestedFilename()).toBe('Steuererklaerung-2025.pdf');
  expect(readFileSync(await pdf.path()).subarray(0, 5).toString()).toBe('%PDF-');

  for (const address of ['/geraet', '/uebersicht']) {
    await page.goto(address);
    // The waiting screen has a heading too.
    await expect(page.getByRole('link', { name: 'Dieses Gerät' }).first()).toBeVisible();
    await expect(heading(page)).toBeVisible();
    for (const width of [360, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      for (const colorScheme of ['light', 'dark'] as const) {
        await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
        expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${address} ${width}`).toBeLessThanOrEqual(0);
        const { violations } = await new AxeBuilder({ page }).analyze();
        expect(violations.map((v) => [v.id, v.nodes[0]?.target]), `${address} ${width} ${colorScheme}`).toEqual([]);
      }
    }
  }
});
