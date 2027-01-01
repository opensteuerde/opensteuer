// The page inside the native app, with a stand-in for the app (native/App/Shell/Bridge.swift): the data go to the vault of the
// app and nowhere else, a photo becomes proposals, a file goes to the share sheet. The real app has its own tests in native/.

import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect, test, type BrowserContext } from '@playwright/test';
import { createCase, heading } from './steps';

/** What the text recognition of the app would hand over for a clean photo of the sample certificate, read twice. */
function words(): string {
  const path = join(mkdtempSync(join(tmpdir(), 'opensteuer-words-')), 'certificate.pdf');
  execFileSync('uv', ['run', '--locked', 'python', 'scripts/sample-certificate.py', path], { cwd: '..' });
  const code = `import json, sys
from opensteuer_app.document_worker import read_pdf
words = [[*word, 100] for word in read_pdf(open(sys.argv[1], "rb").read())[0]]
print(json.dumps({"readings": [words, words]}))`;
  return execFileSync('uv', ['run', '--locked', 'python', '-c', code, path], { cwd: '..', encoding: 'utf8' });
}

async function standIn(context: BrowserContext) {
  const vault = new Map<string, Buffer>();
  const saved: { name: string; content: Buffer }[] = [];
  const state = { full: false };
  await context.exposeFunction('askApp', (feature: string, encoded: string): string | { error: string } => {
    const request = Buffer.from(encoded, 'base64');
    const end = request.indexOf(10);
    const head = end < 0 ? {} : (JSON.parse(request.subarray(0, end).toString()) as Record<string, string>);
    const content = request.subarray(end + 1);
    const answer = (...bytes: (Buffer | number)[]) => Buffer.concat(bytes.map((part) => (typeof part === 'number' ? Buffer.of(part) : part))).toString('base64');
    if (feature === 'available') return answer(Buffer.from('{"ocr":true,"model":"none","speech":false,"scan":true}'));
    if (feature === 'ocr' || feature === 'scan') return answer(Buffer.from(words()));
    if (feature === 'save') return saved.push({ name: head.name!, content }), answer(1);
    // `list` first, then `events` with what the real app wrote in a simulator (native/Tests/CalendarTests.swift).
    if (feature === 'calendar') return answer(request.includes('"list"') ? Buffer.from('[{"id":"1","name":"Arbeit","account":"iCloud"},{"id":"2","name":"Familie","account":"iCloud"}]') : readFileSync('../pakete/app/tests/calendar-2025-device.ics'));
    if (feature !== 'vault') return { error: 'invalid' };
    if (head.do === 'read') return vault.has(head.key!) ? answer(1, vault.get(head.key!)!) : answer(0);
    if (head.do === 'write' && state.full) return { error: 'failed' };
    if (head.do === 'write') vault.set(head.key!, Buffer.from(content));
    if (head.do === 'clear') vault.clear();
    return answer(1);
  });
  await context.addInitScript(() => {
    if (window !== window.top) return;
    const ask = (window as unknown as { askApp(feature: string, request: string): Promise<string | { error: string }> }).askApp;
    const postMessage = async (message: { do: string; feature: string; request: string }) => {
      if (message.do !== 'start') return { piece: null };
      const piece = await ask(message.feature, message.request);
      return typeof piece === 'string' ? { piece } : piece;
    };
    Object.assign(window, { webkit: { messageHandlers: { opensteuer: { postMessage } } } });
  });
  return { vault, saved, state };
}

test('the page keeps its data in the app, reads photos and hands files to the share sheet', async ({ page, context }) => {
  const app = await standIn(context);
  // Whoever has the app sees no advertisement for it.
  await page.goto('/');
  await expect(page).toHaveURL(/\/uebersicht$/);
  await page.goto('/start');
  await createCase(page);
  await expect(page.getByTestId('result')).toContainText('€');
  expect(app.vault.get('state')!.subarray(0, 10).toString()).toBe('{"layout":');
  expect(await page.evaluate(async () => (await indexedDB.databases()).length)).toBe(0);
  expect(await page.evaluate(() => caches.keys())).toEqual([]);
  await page.reload();
  await expect(page.getByTestId('result')).toContainText('€');

  await page.goto(`/fall/1/los?s=${encodeURIComponent('f:cert_a:s1')}`);
  const upload = page.getByRole('region', { name: 'Bescheinigung hochladen' });
  const dialog = page.getByRole('dialog', { name: 'Stimmt das so?' });
  await upload.locator('input[type=file]').setInputFiles({ name: 'IMG_1.HEIC', mimeType: 'image/heic', buffer: Buffer.from('photo') });
  await expect(dialog).toContainText('51.266,00 €');
  await dialog.getByRole('button', { name: 'Abbrechen' }).click();
  await upload.getByRole('button', { name: 'Fotografieren' }).click();
  await expect(dialog).toContainText('51.266,00 €');
  await dialog.getByRole('button', { name: 'Abbrechen' }).click();

  // What the app could not keep is refused, not shown as saved.
  const kept = app.vault.get('state')!;
  app.state.full = true;
  await page.getByLabel('Lohnsteuer (Nr. 4)', { exact: true }).fill('9.600');
  await page.locator('form .actions button[type="submit"]').click();
  await expect(page.getByRole('alert').first()).toBeVisible();
  expect(app.vault.get('state')!.equals(kept)).toBe(true);
  app.state.full = false;

  // Days from a calendar of the device go the same way as those from a file.
  await page.goto(`/fall/1/los?s=${encodeURIComponent('g:job:p1')}`);
  await page.getByRole('button', { name: /^Weg zur Arbeit/ }).click();
  await page.locator('form .actions button[type="submit"]').click();
  await expect(heading(page)).not.toContainText('Was trifft 2025');
  await page.goto(`/fall/1/los?s=${encodeURIComponent('f:commute:s1')}`);
  await page.locator('form .actions button[type="submit"]').click();
  await page.getByRole('button', { name: 'Tage aus deinem Kalender holen' }).click();
  const calendar = page.getByRole('dialog', { name: 'Hol die Tage aus deinem Kalender' });
  await calendar.getByLabel('In welchem Bundesland arbeitest du?').selectOption({ label: 'Baden-Württemberg' });
  await calendar.getByRole('button', { name: 'Kalender auf diesem Gerät nehmen' }).click();
  await calendar.getByRole('button', { name: /^Arbeit/ }).click();
  if (process.env.APP_SHOTS) await page.screenshot({ path: `${process.env.APP_SHOTS}/calendar.png` });
  await calendar.getByRole('button', { name: 'Termine lesen' }).click();
  await expect(page.getByRole('heading', { name: 'Wo arbeitest du an einem normalen Tag?' })).toBeVisible();

  await page.goto('/geraet');
  await expect(page.getByText('Sie liegen nur hier in der App.', { exact: false })).toBeVisible();
  await expect(page.locator('main')).not.toContainText('Browser');
  await page.getByRole('button', { name: 'Sichern' }).click();
  await expect(page.getByText('Die Sicherung ist gespeichert.')).toBeVisible();
  expect(app.saved.map((file) => file.name)).toEqual([expect.stringMatching(/^opensteuer-\d{4}-\d\d-\d\d\.opensteuer$/)]);

  await page.getByRole('button', { name: 'Alles auf diesem Gerät löschen' }).click();
  await page.getByRole('button', { name: 'Alles löschen', exact: true }).click();
  await expect(heading(page).first()).toBeVisible();
  // The new start writes the empty database only; nothing of the person is left.
  await expect.poll(() => [...app.vault.values()].some((file) => file.includes('Mara'))).toBe(false);
});
