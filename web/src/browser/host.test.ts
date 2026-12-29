import { afterEach, beforeEach, expect, it, vi } from 'vitest';

const MODEL = { model: { path: '/ki/llm', name: 'EXAMPLE-1', operator: 'Beispiel' } };
let includedOf: () => Promise<string>;
beforeEach(async () => {
  vi.resetModules();
  ({ includedOf } = await import('./host'));
});
afterEach(() => vi.unstubAllGlobals());

const host = (...answers: (() => Promise<Response>)[]) => {
  const asked = vi.fn((_url: string) => answers[Math.min(asked.mock.calls.length, answers.length) - 1]!());
  vi.stubGlobal('fetch', asked);
  return asked;
};

it('asks the host once for what it includes', async () => {
  const asked = host(async () => Response.json({ passkey: '/x', included: MODEL }));
  expect(JSON.parse(await includedOf())).toEqual(MODEL);
  await includedOf();
  expect(asked.mock.calls.map(([url]) => url)).toEqual(['/host.json']);
});

it.each([['no entry', async () => Response.json({})], ['a page instead of the file', async () => new Response('<!doctype html>')]])('offers nothing with %s', async (_, answer) => {
  host(answer);
  expect(await includedOf()).toBe('null');
});

it('asks again after there was no connection', async () => {
  host(
    () => Promise.reject(new TypeError('offline')),
    async () => Response.json({ included: MODEL }),
  );
  expect(await includedOf()).toBe('null');
  expect(JSON.parse(await includedOf())).toEqual(MODEL);
});
