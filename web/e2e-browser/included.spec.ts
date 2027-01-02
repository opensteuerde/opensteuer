import { createServer, request as forward, type IncomingHttpHeaders, type ServerResponse } from 'node:http';
import type { AddressInfo } from 'node:net';
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { createCase } from './steps';

// The page behind a login, as on the real host: the files of the build, and on the same origin a gateway that only knows the
// cookie of the login. Nothing here is a real service.

const INCLUDED = { model: { path: '/ki/llm', name: 'EXAMPLE-1', operator: 'Beispiel' }, speech: { path: '/ki/speech', operator: 'Fish Audio' } };
const SILENCE = Buffer.from('UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=', 'base64');

test.use({
  permissions: ['microphone'],
  launchOptions: { args: ['--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required'] },
});

interface Asked {
  path: string;
  headers: IncomingHttpHeaders;
  body: string;
}

async function start(files: string) {
  const host = { url: '', asked: [] as Asked[], entry: { included: INCLUDED } as object, status: 200, heard: 'Homeoffice', close: () => undefined as void };
  const json = (response: ServerResponse, status: number, content: object) => void response.writeHead(status, { 'Content-Type': 'application/json' }).end(JSON.stringify(content));
  const server = createServer((request, response) => {
    const path = request.url ?? '/';
    if (path === '/host.json') return json(response, 200, host.entry);
    if (path === '/ki/host.json') return host.status === 401 ? json(response, 401, {}) : json(response, 200, { included: INCLUDED });
    // Behind a login there is no start without a network.
    if (path === '/sw.js') return void response.writeHead(404).end();
    if (!path.startsWith('/ki/')) {
      return void request.pipe(
        forward(files + path, { method: request.method, headers: request.headers }, (found) => {
          response.writeHead(found.statusCode ?? 500, { ...found.headers, 'Set-Cookie': 'login=yes; HttpOnly; SameSite=Lax; Path=/' });
          found.pipe(response);
        }),
      );
    }
    const parts: Buffer[] = [];
    request.on('data', (part: Buffer) => parts.push(part));
    request.on('end', () => {
      host.asked.push({ path, headers: request.headers, body: Buffer.concat(parts).toString() });
      if (!request.headers.cookie?.includes('login=yes') || host.status === 401) return json(response, 401, { error: 'login' });
      if (host.status !== 200) return json(response, host.status, { error: 'daily_limit' });
      if (path === '/ki/llm/v1/models') return json(response, 200, { data: [{ id: 'c1-made-up' }] });
      if (path === '/ki/llm/v1/chat/completions') {
        response.writeHead(200, { 'Content-Type': 'text/event-stream' });
        for (const content of ['Das weiß ich ', 'aus der Hilfe [1].']) response.write(`data: ${JSON.stringify({ choices: [{ delta: { content }, finish_reason: null }] })}\n\n`);
        return void response.end('data: [DONE]\n\n');
      }
      if (path === '/ki/speech/apikey/self') return json(response, 200, {});
      if (path === '/ki/speech/v1/asr') return json(response, 200, { text: host.heard });
      if (path === '/ki/speech/v1/tts') return void response.writeHead(200, { 'Content-Type': 'audio/mpeg' }).end(SILENCE);
      json(response, 404, {});
    });
  });
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  host.url = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  host.close = () => {
    server.closeAllConnections();
    server.close();
  };
  return host;
}

let host: Awaited<ReturnType<typeof start>>;
test.beforeEach(async ({ page, baseURL }) => {
  host = await start(baseURL!);
  await page.addInitScript(() => Object.assign(window, { SpeechRecognition: undefined, webkitSpeechRecognition: undefined }));
  await page.goto(`${host.url}/start`);
  await createCase(page);
});
test.afterEach(() => host.close());

const to = (page: Page, path: string) => page.goto(host.url + path);
const JOB = `/fall/1/los?s=${encodeURIComponent('g:job:p1')}`;
const panel = (page: Page) => page.getByRole('dialog', { name: /Batzi/ });
const dialog = (page: Page) => page.getByRole('dialog', { name: 'Sprechen statt tippen' });
const asked = (path: string) => host.asked.filter((one) => one.path.endsWith(path));
const answered = (page: Page) => page.getByRole('button', { name: 'Fertig gesprochen' }).click();
async function ask(page: Page, question: string) {
  await panel(page).getByLabel('Deine Frage').fill(question);
  await panel(page).getByRole('button', { name: 'Fragen' }).click();
}

async function expectGood(page: Page, name: string) {
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${name} ${width}`).toBeLessThanOrEqual(0);
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      expect((await new AxeBuilder({ page }).analyze()).violations.map((v) => [v.id, v.nodes[0]?.target]), `${name} ${width} ${colorScheme}`).toEqual([]);
      if (process.env.LOOK) await page.screenshot({ path: `${process.env.LOOK}/${name}-${width}-${colorScheme}.png` });
    }
  }
}

test('two taps lead to an answer of the included model, and its refusals are explained', async ({ page }) => {
  // `createCase` ends at the address of the other host.
  await to(page, '/uebersicht?fall=1');
  await page.getByRole('button', { name: 'Frag Batzi' }).click();
  await expect(panel(page).getByText('Beispiel beantwortet deine Fragen.')).toBeVisible();
  await expectGood(page, 'chat');
  expect(host.asked).toEqual([]);
  await panel(page).getByRole('button', { name: 'Einverstanden', exact: true }).click();
  await expect(panel(page)).toContainText('Antwortet mit KI von Beispiel');
  await ask(page, 'Kontoführungsgebühren');
  await expect(panel(page)).toContainText('Das weiß ich aus der Hilfe');
  const [question] = asked('/chat/completions');
  expect(JSON.parse(question!.body)).toMatchObject({ model: 'c1-made-up', stream: true });
  for (const secret of ['Mara', '51.266', 'Muster GmbH']) expect(question!.body).not.toContain(secret);
  for (const { headers } of host.asked) {
    expect(headers.cookie).toContain('login=yes');
    expect([headers.authorization, headers.referer]).toEqual([undefined, undefined]);
  }

  for (const [status, words] of [
    [401, 'Deine Anmeldung ist abgelaufen. Lade die Seite neu'],
    [429, 'Das Tageslimit für das Sprachmodell ist erreicht.'],
    [502, 'Die KI der Beta antwortet gerade nicht.'],
  ] as const) {
    host.status = status;
    await ask(page, 'Homeoffice');
    await expect(panel(page)).toContainText(words);
  }
  host.status = 200;
  await to(page, '/assistent');
  await expect(page.getByText('Die KI von Beispiel', { exact: true })).toBeVisible();
  await expectGood(page, 'ready');

  // The host takes it back: the help goes on with one sentence, and nothing is sent any more.
  host.entry = {};
  const before = host.asked.length;
  await to(page, '/uebersicht?fall=1');
  await page.getByRole('button', { name: 'Frag Batzi' }).click();
  await ask(page, 'Homeoffice');
  await expect(panel(page)).toContainText('Die KI der Beta ist hier gerade nicht dabei.');
  await to(page, '/assistent');
  await expect(page.getByRole('heading', { level: 1, name: 'Womit soll Batzi antworten?' })).toBeVisible();
  await expectGood(page, 'gone');
  expect(host.asked).toHaveLength(before);
});

test('two taps lead to a conversation in which a spoken question goes to the included model', async ({ page }) => {
  await to(page, JOB);
  await page.getByRole('button', { name: 'Lieber sprechen' }).click();
  await expect(dialog(page).getByText('Fish Audio hört dir zu und liest vor.')).toBeVisible();
  await expectGood(page, 'voice');
  expect(host.asked).toEqual([]);
  await dialog(page).getByRole('button', { name: 'Einverstanden, loslegen' }).click();

  // One of the tiles names the trade union, so without the second yes this page is left to the hands.
  await expect(page.getByText('Das hier geht schneller mit der Hand.')).toBeVisible();
  await page.getByRole('button', { name: /^Homeoffice/ }).click();
  await page.locator('form .actions button[type=submit]').click();
  await expect(page.locator('h1')).toHaveText('Hattest du 2025 einen Firmenwagen?');
  await expect(page.getByRole('button', { name: 'Fertig gesprochen' })).toBeVisible();
  await expectGood(page, 'stage');
  host.heard = 'Zählt auch ein Fahrrad von der Firma dazu?';
  await answered(page);
  await expect.poll(() => asked('/chat/completions').length).toBe(1);
  expect(asked('/chat/completions')[0]!.body).toContain('Fahrrad von der Firma');
  await expect.poll(() => asked('/tts').some(({ body }) => body.includes('Das weiß ich aus der Hilfe'))).toBe(true);
  host.heard = 'Nein.';
  await answered(page);
  await expect(page.locator('h1')).toHaveText('An wie vielen Tagen im Jahr hast du zu Hause gearbeitet?');
  for (const secret of ['Mara', 'Muster GmbH', '51.266']) expect(host.asked.map(({ body }) => body).join()).not.toContain(secret);

  host.status = 429;
  await answered(page);
  await expect(page.getByRole('alert')).toContainText('Für heute ist dein Anteil am Sprechen aufgebraucht.');
  if (process.env.LOOK) await page.screenshot({ path: `${process.env.LOOK}/limit.png` });

  // Without the entry the dialog says so, and typing is there.
  host.entry = {};
  await to(page, JOB);
  await page.getByRole('button', { name: 'Lieber sprechen' }).click();
  await expect(dialog(page)).toContainText('Die Stimme der Beta ist hier gerade nicht dabei.');
  await expect(dialog(page)).toContainText('Tippen geht immer.');
});

test('in the settings it comes first, and without the entry nothing is there', async ({ page }) => {
  await to(page, '/assistent');
  await expect(page.getByText('Du brauchst keinen Schlüssel.')).toBeVisible();
  await expectGood(page, 'settings');
  host.status = 401;
  await page.getByRole('button', { name: 'Einverstanden', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Deine Anmeldung ist abgelaufen.');
  host.entry = {};
  const before = host.asked.length;
  await to(page, '/assistent');
  await expect(page.getByRole('button', { name: /^OpenAI/ })).toBeVisible();
  await expect(page.getByText('In der Beta dabei')).toHaveCount(0);
  await to(page, JOB);
  await page.getByRole('button', { name: 'Lieber sprechen' }).click();
  await expect(dialog(page)).toContainText('Tippen geht immer.');
  await expect(dialog(page).getByText('In der Beta dabei')).toHaveCount(0);
  expect(host.asked).toHaveLength(before);
});

test('a tick on the card lets it see the answers', async ({ page }) => {
  await to(page, '/assistent');
  const tick = page.getByRole('switch', { name: /Batzi darf auch meine Angaben sehen/ });
  await expect(tick).not.toBeChecked();
  await tick.check();
  if (process.env.LOOK) await page.screenshot({ path: `${process.env.LOOK}/tick.png` });
  await page.getByRole('button', { name: 'Einverstanden', exact: true }).click();
  await expect(page.getByRole('group', { name: 'Darf Batzi deine Angaben an Beispiel schicken?' }).getByRole('button', { name: 'Ja' })).toHaveAttribute('aria-pressed', 'true');
});

test('on a page open to everybody only invited people see a login', async ({ page }) => {
  host.entry = { members: '/ki/host.json', signIn: '/oauth2/start' };
  host.status = 401;
  await to(page, '/assistent');
  await expect(page.getByRole('button', { name: /^OpenAI/ })).toBeVisible();
  await expect(page.getByText('In der Beta dabei')).toHaveCount(0);
  await to(page, '/geraet');
  await expect(page.getByRole('link', { name: 'Anmelden' })).toHaveAttribute('href', '/oauth2/start?rd=%2Fgeraet');
  await expectGood(page, 'login');
  host.status = 200;
  await to(page, '/assistent');
  await expect(page.getByText('In der Beta dabei')).toBeVisible();
  // Signed in once, this device goes to the login by itself when it has ended and the assistant is needed.
  host.status = 401;
  const login = page.waitForRequest((request) => request.url().includes('/oauth2/start'));
  await to(page, '/assistent');
  expect((await login).url()).toContain('rd=%2Fassistent');
});
