import { expect, test, type Page } from '@playwright/test';
import { confirm } from './steps';

interface Found {
  status: number;
  body: { citation: string; text: string; url: string; same_year: boolean };
  ms: number;
}

/** Asks the worker of the page, the way the page does. */
const ask = (page: Page, path: string) =>
  page.evaluate(
    (path) =>
      new Promise<Found>((resolve, reject) => {
        const worker = (window as unknown as { programs: Worker[] }).programs[0]!;
        const id = 1_000_000 + Math.floor(performance.now());
        const began = performance.now();
        worker.addEventListener('message', ({ data }) => {
          if (data.is === 'dead') reject(new Error(data.detail));
          if (data.is === 'answer' && data.id === id) resolve({ status: data.answer.status, body: JSON.parse(new TextDecoder().decode(data.answer.body)), ms: Math.round(performance.now() - began) });
        });
        worker.postMessage({ id, do: 'request', method: 'GET', path, type: '', body: new Uint8Array() });
      }),
    path,
  );

test('the texts of the law are loaded with the first question and then work without a network', async ({ page, context }) => {
  const asked: string[] = [];
  page.on('request', (request) => asked.push(request.url()));
  await page.addInitScript(() => {
    const programs: Worker[] = [];
    Object.assign(window, { programs });
    window.Worker = class extends Worker {
      constructor(url: string | URL, options?: WorkerOptions) {
        super(url, options);
        programs.push(this);
      }
    };
  });
  const loaded = () => asked.filter((url) => url.endsWith('/law.zip')).length;

  await page.goto('/start');
  await confirm(page);
  expect(loaded()).toBe(0);

  await context.setOffline(true);
  expect((await ask(page, '/law/section?citation=%C2%A7%2035a%20Abs.%203%20EStG&year=2025')).status).toBe(503);
  await context.setOffline(false);

  const first = await ask(page, '/law/section?citation=%C2%A7%2035a%20Abs.%203%20EStG&year=2025');
  expect(first.status).toBe(200);
  expect(first.body.citation).toBe('§ 35a Abs. 3 EStG');
  expect(first.body.text).toContain('Handwerkerleistungen');
  expect(first.body.url).toMatch(/^https:\/\/esth\.bundesfinanzministerium\.de\//);
  const before = loaded();

  await context.setOffline(true);
  const second = await ask(page, '/law/search?q=Putzfrau&year=2025');
  expect(second.status).toBe(200);
  expect(JSON.stringify(second.body)).toContain('§ 35a');
  expect(loaded()).toBe(before);
  test.info().annotations.push({ type: 'times', description: `first ${first.ms} ms, then ${second.ms} ms` });
});
