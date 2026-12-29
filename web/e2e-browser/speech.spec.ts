import { createServer, type IncomingHttpHeaders } from 'node:http';
import type { AddressInfo } from 'node:net';
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { createCase } from './steps';

const KEY = 'test-speech-key-0123456789';
const FISH = 'https://api.fish.audio';

// A microphone that beeps, and still no way to the internet (playwright.browser.config.ts).
test.use({
  permissions: ['microphone'],
  launchOptions: { args: ['--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required'] },
});

/** A tenth of a second of silence. */
function sound(): Buffer {
  const samples = 800;
  const wave = Buffer.alloc(44 + samples * 2);
  wave.write('RIFF', 0);
  wave.writeUInt32LE(36 + samples * 2, 4);
  wave.write('WAVEfmt ', 8);
  wave.writeUInt32LE(16, 16);
  wave.writeUInt16LE(1, 20);
  wave.writeUInt16LE(1, 22);
  wave.writeUInt32LE(8000, 24);
  wave.writeUInt32LE(16000, 28);
  wave.writeUInt16LE(2, 32);
  wave.writeUInt16LE(16, 34);
  wave.write('data', 36);
  wave.writeUInt32LE(samples * 2, 40);
  return wave;
}

interface Asked {
  method: string;
  path: string;
  headers: IncomingHttpHeaders;
  body: Buffer;
}

/** A speech service of this test alone, in both formats. */
async function start() {
  const fake = { url: '', asked: [] as Asked[], heard: 'Homeoffice', hold: false, cors: true, gone: 0, close: () => undefined as void };
  const server = createServer((request, response) => {
    if (fake.cors) response.setHeader('Access-Control-Allow-Origin', '*').setHeader('Access-Control-Allow-Headers', 'authorization, content-type, model');
    if (request.method === 'OPTIONS') return void response.writeHead(204).end();
    const parts: Buffer[] = [];
    request.on('data', (part: Buffer) => parts.push(part));
    request.on('end', () => {
      const path = request.url ?? '';
      fake.asked.push({ method: request.method ?? '', path, headers: request.headers, body: Buffer.concat(parts) });
      response.on('close', () => (fake.gone += response.writableEnded ? 0 : 1));
      if (request.method === 'GET') return void response.end(JSON.stringify({ data: [{ id: 'whisper-test' }, { id: 'tts-test' }] }));
      if (/asr|transcriptions/.test(path)) return void response.end(JSON.stringify({ text: fake.heard }));
      if (!fake.hold) response.end(sound());
    });
  });
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  fake.url = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  fake.close = () => {
    server.closeAllConnections();
    server.close();
  };
  return fake;
}

let fake: Awaited<ReturnType<typeof start>>;
let said: string[];
test.beforeEach(async ({ page, context }) => {
  fake = await start();
  said = [];
  page.on('console', (message) => said.push(message.text()));
  page.on('pageerror', (error) => said.push(String(error)));
  context.on('request', (request) => said.push(request.url()));
  // Asking it closes the page in the headless shell of Chromium (docs/app/e5h-voice.md).
  await page.addInitScript(() => Object.assign(window, { SpeechRecognition: undefined, webkitSpeechRecognition: undefined }));
  // The real address, answered by the server of this test.
  await context.route(`${FISH}/**`, async (route) => {
    const request = route.request();
    const answer = await fetch(request.url().replace(FISH, fake.url), { method: request.method(), headers: { ...(await request.allHeaders()) }, body: request.postDataBuffer() as BodyInit | null });
    await route.fulfill({ status: answer.status, headers: { 'Access-Control-Allow-Origin': '*' }, body: Buffer.from(await answer.arrayBuffer()) });
  });
});
test.afterEach(() => fake.close());

const dialog = (page: Page) => page.getByRole('dialog', { name: 'Sprechen statt tippen' });
const spoken = () => fake.asked.filter(({ path }) => /tts|audio\/speech/.test(path)).map(({ body }) => body.toString());
const recorded = () => fake.asked.filter(({ path }) => /asr|transcriptions/.test(path));

async function choose(page: Page, name: RegExp) {
  await page.goto(`/fall/1/los?s=${encodeURIComponent('g:job:p1')}`);
  await page.getByRole('button', { name: 'Lieber sprechen' }).click();
  await dialog(page).getByRole('button', { name: 'Andere Stimme oder anderer Dienst' }).click();
  for (const role of ['Wer hört dir zu?', 'Wer liest dir vor?']) await dialog(page).getByRole('group', { name: role }).getByRole('button', { name }).click();
}

const begin = (page: Page) => dialog(page).getByRole('button', { name: 'Loslegen' }).click();
const answered = (page: Page) => page.getByRole('button', { name: 'Fertig gesprochen' }).click();

/** Everything the device keeps, unpacked: whether the key is in it. */
async function kept(page: Page): Promise<boolean> {
  const packed = await page.evaluate(
    () =>
      new Promise<number[]>((resolve) => {
        const opening = indexedDB.open('opensteuer');
        opening.onsuccess = () => {
          const reading = opening.result.transaction('data').objectStore('data').get('state');
          reading.onsuccess = () => {
            opening.result.close();
            resolve([...((reading.result as { rules: Uint8Array | null }).rules ?? [])]);
          };
        };
      }),
  );
  return packed.length > 0 && holdsKey(Buffer.from(packed), 'kept.zip');
}

function holdsKey(content: Buffer, name: string): boolean {
  const file = test.info().outputPath(name);
  writeFileSync(file, content);
  const found = execFileSync('python3', ['-Ic', 'import sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); print(any(sys.argv[2].encode() in z.read(n) for n in z.namelist()))', file, KEY], { encoding: 'utf8' });
  return found.trim() === 'True';
}

test('an own key of Fish Audio listens and reads aloud, and stays on the device', async ({ page }) => {
  await page.goto('/start');
  await createCase(page);
  await choose(page, /^Fish Audio/);
  await dialog(page).getByLabel('Dein Schlüssel von Fish Audio').fill(KEY);
  await begin(page);
  await expect(dialog(page).getByRole('alert')).toContainText('Setz bitte zuerst das Häkchen.');
  expect(fake.asked).toEqual([]);
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      expect((await new AxeBuilder({ page }).analyze()).violations.map((v) => [v.id, v.nodes[0]?.target])).toEqual([]);
      if (process.env.LOOK) await page.screenshot({ path: `${process.env.LOOK}/fish-${width}-${colorScheme}.png` });
    }
  }
  await dialog(page).getByRole('checkbox', { name: /dürfen an Fish Audio gehen/ }).check();
  await begin(page);

  // One of the tiles names the trade union, so without the second yes this page is left to the hands.
  await expect(page.getByText('Das hier geht schneller mit der Hand.')).toBeVisible();
  await page.getByRole('button', { name: /^Homeoffice/ }).click();
  await page.locator('form .actions button[type=submit]').click();
  await expect(page.locator('h1')).toHaveText('Hattest du 2025 einen Firmenwagen?');
  fake.heard = 'Nein.';
  await answered(page);
  await expect(page.locator('h1')).toHaveText('An wie vielen Tagen im Jahr hast du zu Hause gearbeitet?');
  fake.heard = 'sechzig Tage';
  await answered(page);
  // The page of the year has asked for the family already, so the tips come next.
  await expect(page.locator('h1')).toHaveText('Holen wir noch mehr raus?');
  expect(recorded()).toHaveLength(2);
  const [check] = fake.asked;
  expect([check!.method, check!.path]).toEqual(['GET', '/apikey/self']);
  for (const { headers } of fake.asked) {
    expect(headers.authorization).toBe(`Bearer ${KEY}`);
    expect(headers.referer).toBeUndefined();
  }
  // The recording arrives as it is: WebM begins with these bytes.
  expect(recorded()[0]!.body.includes(Buffer.from([0x1a, 0x45, 0xdf, 0xa3]))).toBe(true);
  expect(spoken().length).toBeGreaterThan(1);
  for (const secret of ['Mara', 'Muster GmbH', '51.266']) expect(spoken().join()).not.toContain(secret);
  // It was heard, so nobody had to step in.
  await expect(page.getByText('Meine Stimme ist gerade weg')).toHaveCount(0);

  // Only in the vault.
  expect(await kept(page)).toBe(true);
  const open = await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }, document.documentElement.outerHTML, location.href, document.cookie]));
  expect(open).not.toContain(KEY);
  await page.goto('/geraet');
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Datei speichern' }).click()]);
  const content = readFileSync(await file.path());
  expect(holdsKey(content.subarray(content.indexOf('PK\x03\x04')), 'backup.zip')).toBe(false);

  // After a new start it goes on without a question; taking the yes back deletes the key.
  await page.goto(`/fall/1/los?s=${encodeURIComponent('g:job:p1')}`);
  await page.getByRole('button', { name: 'Lieber sprechen' }).click();
  await expect(page.getByText('Das hier geht schneller mit der Hand.')).toBeVisible();
  await expect(dialog(page)).toHaveCount(0);
  await page.goto('/assistent');
  await page.locator('.voice-open').click();
  await page.getByRole('button', { name: 'Einwilligung zurücknehmen' }).click();
  await expect(page.getByText('Zurückgenommen. Es geht nichts mehr nach außen.')).toBeVisible();
  expect(await kept(page)).toBe(false);
  expect(said.filter((line) => line.includes(KEY))).toEqual([]);
});

test('a compatible server is asked by the frame alone, stops when told, and a refusal of pages is explained', async ({ page }) => {
  await page.goto('/start');
  await createCase(page);
  await choose(page, /^Eigener Sprachserver/);
  await dialog(page).getByLabel('Adresse deines Sprachservers').fill(fake.url);
  await dialog(page).getByLabel('Schlüssel für deinen Sprachserver').fill(KEY);
  fake.cors = false;
  await begin(page);
  await expect(dialog(page).getByRole('alert')).toContainText('nur mit opensteuer auf deinem Computer');
  // In sight, and not behind the buttons at the bottom.
  await expect
    .poll(() =>
      dialog(page)
        .getByRole('alert')
        .evaluate((line) => {
          const { left, top, bottom } = line.getBoundingClientRect();
          return [top + 2, bottom - 2].every((y) => document.elementFromPoint(left + 2, y) === line);
        }),
    )
    .toBe(true);
  if (process.env.LOOK) await page.screenshot({ path: `${process.env.LOOK}/refused.png` });
  expect(await kept(page)).toBe(false);

  fake.cors = true;
  fake.hold = true;
  await begin(page);
  await expect.poll(() => spoken().length).toBe(1);
  await expect(page.locator('iframe[data-sender]')).toHaveCount(1);
  await page.getByRole('button', { name: 'Lieber tippen' }).click();
  await expect.poll(() => fake.gone).toBe(1);
  await expect(page.locator('iframe')).toHaveCount(0);

  fake.hold = false;
  await page.getByRole('button', { name: 'Lieber sprechen' }).click();
  await answered(page);
  await expect(page.locator('h1')).toHaveText('Hattest du 2025 einen Firmenwagen?');
  expect(recorded()[0]!.path).toBe('/v1/audio/transcriptions');
  expect(said.filter((line) => line.includes(KEY))).toEqual([]);
});
