import AxeBuilder from '@axe-core/playwright';
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { createServer, type IncomingHttpHeaders, type Server, type ServerResponse } from 'node:http';
import type { AddressInfo } from 'node:net';
import { expect, test, type Page } from '@playwright/test';
import { confirm, createCase } from './steps';

const KEY = 'test-key-0123456789';

/** A model server of this test alone. It answers in two pieces and holds the second one back until `release`. */
interface Fake {
  url: string;
  server: Server;
  asked: { path: string; headers: IncomingHttpHeaders; body: string }[];
  looks: string[];
  status: number;
  /** Which pages may ask, as in OLLAMA_ORIGINS. */
  cors: boolean;
  hold: boolean;
  release: () => void;
  gone: number;
}

async function start(): Promise<Fake> {
  const fake: Fake = { url: '', asked: [], looks: [], status: 200, cors: true, hold: false, release: () => undefined, gone: 0, server: createServer() };
  fake.server.on('request', (request, response: ServerResponse) => {
    if (fake.cors) {
      response.setHeader('Access-Control-Allow-Origin', '*');
      response.setHeader('Access-Control-Allow-Headers', 'authorization, content-type');
    }
    if (request.method === 'OPTIONS') return void response.writeHead(204).end();
    if (request.method === 'GET') {
      fake.looks.push(request.url ?? '');
      // Like an Ollama that has not installed the model, so the case counts as leaving this computer.
      const answer = request.url === '/api/tags' ? { models: [] } : { data: [{ id: 'fake-small' }, { id: 'fake-large' }] };
      return void response.writeHead(fake.status, { 'Content-Type': 'application/json' }).end(JSON.stringify(answer));
    }
    let body = '';
    request.on('data', (piece: Buffer) => (body += piece.toString()));
    request.on('end', () => {
      fake.asked.push({ path: request.url ?? '', headers: request.headers, body });
      if (fake.status !== 200) return void response.writeHead(fake.status).end('secret detail');
      response.writeHead(200, { 'Content-Type': 'text/event-stream' });
      const chunk = (delta: object, finish_reason: string | null) => response.write(`data: ${JSON.stringify({ choices: [{ delta, finish_reason }] })}\n\n`);
      const rest = () => {
        chunk({ content: 'Du bekommst 98.765 € zurück.' }, null);
        chunk({}, 'stop');
        response.end('data: [DONE]\n\n');
      };
      chunk({ content: 'Das steht in der Hilfe [1]. Danach kommt mehr. ' }, null);
      response.on('close', () => (fake.gone += response.writableEnded ? 0 : 1));
      if (fake.hold) fake.release = rest;
      else rest();
    });
  });
  await new Promise<void>((resolve) => fake.server.listen(0, '127.0.0.1', resolve));
  fake.url = `http://127.0.0.1:${(fake.server.address() as AddressInfo).port}`;
  return fake;
}

let fake: Fake;
test.beforeEach(async () => (fake = await start()));
test.afterEach(() => {
  fake.server.closeAllConnections();
  fake.server.close();
});

/** Every word on the console and every address: the key belongs in neither. */
function watch(page: Page) {
  const said: string[] = [];
  page.on('console', (message) => said.push(message.text()));
  page.on('pageerror', (error) => said.push(String(error)));
  page.context().on('request', (request) => said.push(request.url()));
  return said;
}

async function setUp(page: Page) {
  await page.goto('/assistent');
  await page.getByRole('button', { name: /^Ein anderer Server/ }).click();
  await page.getByRole('button', { name: 'Weiter' }).click();
  await page.getByLabel('Adresse').fill(fake.url);
  await page.getByLabel(/^Schlüssel/).fill(KEY);
  expect([fake.looks, fake.asked]).toEqual([[], []]);
  await page.getByRole('button', { name: 'Weiter' }).click();
  await page.getByLabel('Modell').selectOption('fake-small');
  await page.getByRole('button', { name: 'Speichern' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Batzi ist eingerichtet' })).toBeVisible();
}

const panel = (page: Page) => page.getByRole('dialog', { name: /Batzi/ });
async function ask(page: Page, question: string) {
  if (!(await panel(page).isVisible())) await page.getByRole('button', { name: 'Frag Batzi' }).click();
  await panel(page).getByLabel('Deine Frage').fill(question);
  await panel(page).getByRole('button', { name: 'Fragen' }).click();
}

async function expectGood(page: Page, name: string) {
  for (const width of [360, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${name} ${width}`).toBeLessThanOrEqual(0);
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map((v) => [v.id, v.nodes[0]?.target]), `${name} ${width} ${colorScheme}`).toEqual([]);
    }
  }
}

test('a model with an own key answers from the device, sees the case only after a yes, and the key stays here', async ({ page }) => {
  const said = watch(page);
  await page.goto('/start');
  await createCase(page);
  await setUp(page);
  // Choosing a model asks it nothing.
  expect(fake.asked).toEqual([]);
  await expectGood(page, 'ready');

  // The answer is there while it is written, and the program goes on working meanwhile.
  fake.hold = true;
  await page.goto('/uebersicht?fall=1');
  await ask(page, 'Wie viel Bruttolohn hatte ich?');
  // Nothing goes before somebody has read who gets it.
  await expect(panel(page)).toContainText('gehen an Eigener Server');
  expect(fake.asked).toEqual([]);
  await panel(page).getByRole('button', { name: 'Verstanden, senden' }).click();
  await expect(panel(page)).toContainText('Das steht in der Hilfe');
  await expect(panel(page)).not.toContainText('zurück.');
  await panel(page).getByRole('button', { name: 'Schließen' }).click();
  await page.getByRole('link', { name: 'Personen' }).first().click();
  await expect(page.getByText('Mara').first()).toBeVisible();
  await page.goBack();
  await expect(page.getByTestId('result')).toContainText('€');
  fake.release();
  await page.getByRole('button', { name: 'Frag Batzi' }).click();
  await expect(panel(page)).toContainText('Du bekommst (Zahl entfernt) zurück.');
  expect(fake.asked).toHaveLength(1);
  expect(fake.asked[0]!.headers.authorization).toBe(`Bearer ${KEY}`);
  expect(fake.asked[0]!.headers.referer).toBeUndefined();
  for (const secret of ['Mara', '51.266', 'Muster GmbH']) expect(fake.asked[0]!.body).not.toContain(secret);

  // Stopping ends the request to the provider as well; no other answer takes its place.
  await ask(page, 'Kontoführungsgebühren');
  // The exchange before holds the same words.
  await expect(panel(page).locator('.assistant-exchange')).toHaveCount(2);
  await expect(panel(page).locator('.assistant-exchange').last()).toContainText('Das steht in der Hilfe');
  await panel(page).getByRole('button', { name: 'Anhalten' }).click();
  await expect(panel(page)).toContainText('Angehalten');
  await expect.poll(() => fake.gone).toBe(1);
  await expect(page.locator('iframe')).toHaveCount(0);
  fake.hold = false;

  await page.goto('/assistent');
  await page.getByRole('group', { name: /Darf Batzi deine Angaben/ }).getByRole('button', { name: 'Ja' }).click();
  await expect(page.getByRole('group', { name: /^Auch Angaben zu Religion/ })).toBeVisible();
  await page.goto('/uebersicht?fall=1');
  await ask(page, 'Wie viel bekomme ich zurück?');
  // More goes along now, so the notice comes again.
  await expect(panel(page)).toContainText('Deine Angaben gehen mit');
  await panel(page).getByRole('button', { name: 'Verstanden, senden' }).click();
  await expect(panel(page)).toContainText('(Zahl entfernt)');
  expect(fake.asked.at(-1)!.body).toContain('Stand der Steuererklärung');
  expect(fake.asked.at(-1)!.body).not.toContain('Mara');

  // Errors of the provider, and no connection at all.
  fake.status = 401;
  await ask(page, 'Homeoffice');
  await expect(panel(page)).toContainText('Der Anbieter hat den Schlüssel abgelehnt.');
  await expect(panel(page)).not.toContainText('secret detail');
  fake.status = 200;
  await page.context().setOffline(true);
  await ask(page, 'Sonderausgaben-Pauschbetrag');
  await expect(panel(page)).toContainText('Das Sprachmodell war nicht erreichbar.');
  await page.context().setOffline(false);

  // Not in the backup, unpacked and in plain sight.
  await page.goto('/geraet');
  const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Datei speichern' }).click()]);
  const content = readFileSync(await file.path());
  const packed = test.info().outputPath('backup.zip');
  writeFileSync(packed, content.subarray(content.indexOf('PK\x03\x04')));
  const names = execFileSync('python3', ['-Ic', 'import sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); print(z.namelist(), any(sys.argv[2].encode() in z.read(n) for n in z.namelist()))', packed, KEY], { encoding: 'utf8' });
  expect(names.trim()).toBe("['opensteuer.db'] False");

  // Deleting everything takes the key along.
  await page.getByRole('button', { name: 'Alles auf diesem Gerät löschen' }).click();
  await page.getByRole('button', { name: 'Alles löschen', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Mach deine Steuererklärung kostenlos selbst');
  await page.goto('/assistent');
  await confirm(page);
  await expect(page.getByRole('heading', { level: 1, name: 'Womit soll Batzi antworten?' })).toBeVisible();
  expect(said.filter((line) => line.includes(KEY))).toEqual([]);
});

test('only the frame for the model reaches another server, and says what to do when none lets it', async ({ page }) => {
  await page.goto('/assistent');
  await confirm(page);
  await expect(page.getByRole('heading', { level: 1, name: 'Womit soll Batzi antworten?' })).toBeVisible();

  // The page, a worker like the one for documents, and a worker that worker starts from any file of the build.
  const tried = await page.evaluate(async (url) => {
    const files = [...new Set([...document.querySelectorAll('script[src]')].map((s) => (s as HTMLScriptElement).src))];
    const frame = await (await fetch('/sender.html')).text();
    files.push(...[...frame.matchAll(/(?:src|href)="([^"]+\.js)"/g)].map((m) => new URL(m[1]!, location.href).href));
    const attempt = `const url = ${JSON.stringify(url)}, files = ${JSON.stringify(files)};
      const own = await fetch(url).then(() => 'reached', () => 'refused');
      for (const file of files) {
        const { port1, port2 } = new MessageChannel();
        const nested = new Worker(file, { type: 'module' });
        nested.postMessage(null, [port2]);
        port1.postMessage({ method: 'GET', url: url + '/nested', headers: {}, content: new Uint8Array(), timeout: 5 });
      }
      setTimeout(() => postMessage(own), 3000);`;
    const worker = new Worker(URL.createObjectURL(new Blob([attempt], { type: 'text/javascript' })), { type: 'module' });
    const inWorker = await new Promise((done) => (worker.onmessage = ({ data }) => done(data)));
    return { files: files.length, page: await fetch(url).then(() => 'reached', () => 'refused'), worker: inWorker };
  }, fake.url);
  expect([tried.page, tried.worker]).toEqual(['refused', 'refused']);
  expect(tried.files).toBeGreaterThan(1);
  expect([fake.looks, fake.asked]).toEqual([[], []]);

  // A server that does not let pages ask looks the same as none.
  fake.cors = false;
  await page.getByRole('button', { name: /^Ein Modell auf meinem Computer/ }).click();
  await page.getByRole('button', { name: 'Weiter' }).click();
  await page.getByText('Anderes Programm oder anderes Gerät').click();
  await page.getByLabel('Adresse').fill(fake.url);
  await page.getByRole('button', { name: 'Nach Ollama suchen' }).click();
  await expect(page.getByRole('alert')).toContainText(`OLLAMA_ORIGINS`);
  await expect(page.getByRole('alert')).toContainText(new URL(page.url()).origin);
  await expectGood(page, 'local help');
});

test('the presets go straight to their provider, and a refusal of pages is named', async ({ page, context }) => {
  // Never the real ones: the browser of this test knows no other host than 127.0.0.1 (playwright.browser.config.ts).
  const sent: { url: string; headers: Record<string, string> }[] = [];
  let offline = false;
  for (const host of ['api.openai.com', 'api.anthropic.com']) {
    await context.route(`https://${host}/**`, async (route) => {
      // A route answers even when the browser is offline.
      if (offline) return route.abort('internetdisconnected');
      sent.push({ url: route.request().url(), headers: await route.request().allHeaders() });
      const refused = host === 'api.anthropic.com';
      await route.fulfill({
        status: refused ? 401 : 200,
        headers: { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*, authorization' },
        json: refused ? { error: { message: 'CORS requests are not allowed for this Organization' } } : { data: [{ id: 'made-up' }] },
      });
    });
  }
  await page.goto('/assistent');
  await confirm(page);
  await page.getByRole('button', { name: /^Anthropic/ }).click();
  await page.getByRole('button', { name: 'Weiter' }).click();
  await page.getByLabel('Schlüssel', { exact: true }).fill(KEY);
  await page.getByRole('button', { name: 'Weiter' }).click();
  await expect(page.getByRole('alert')).toContainText('erlaubt das im Browser nicht');
  expect(sent[0]!.url).toBe('https://api.anthropic.com/v1/models?limit=1000');
  expect(sent[0]!.headers['anthropic-dangerous-direct-browser-access']).toBe('true');

  await page.getByRole('button', { name: 'Zurück' }).click();
  await page.getByRole('button', { name: /^OpenAI/ }).click();
  await page.getByRole('button', { name: 'Weiter' }).click();
  await page.getByLabel('Schlüssel', { exact: true }).fill(KEY);
  offline = true;
  await context.setOffline(true);
  await page.getByRole('button', { name: 'Weiter' }).click();
  await expect(page.getByRole('alert')).toContainText('Du bist gerade offline.');
  offline = false;
  await context.setOffline(false);
  await page.getByRole('button', { name: 'Weiter' }).click();
  await expect(page.getByLabel('Modell')).toContainText('made-up');
});
