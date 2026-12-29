import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import './sender';

const sent = vi.fn((_url: string, _init: RequestInit) => Promise.resolve(new Response('ok')));
beforeEach(() => vi.stubGlobal('fetch', sent));
afterEach(() => {
  vi.unstubAllGlobals();
  sent.mockClear();
  document.head.querySelectorAll('meta').forEach((policy) => policy.remove());
});

/** Like the page and the worker behind it: a port, then one request through it. */
async function send(url: string) {
  const port = { postMessage: vi.fn(), onmessage: undefined as unknown as (event: { data: unknown }) => Promise<void> };
  window.dispatchEvent(Object.assign(new Event('message'), { source: window, origin: location.origin, ports: [port] }));
  await port.onmessage({ data: { method: 'GET', url, headers: {}, content: new Uint8Array(), timeout: 5 } });
  expect(port.postMessage).toHaveBeenCalledWith(200);
  return { init: sent.mock.lastCall![1], policy: document.head.querySelector('meta')?.content };
}

it('sends the cookie of the login to the own origin, and stays bound to it', async () => {
  const { init, policy } = await send(`${location.origin}/ki/llm/v1/models`);
  expect(init).toMatchObject({ credentials: 'same-origin', redirect: 'manual', referrerPolicy: 'no-referrer' });
  expect(policy).toBe(`connect-src ${location.origin}`);
});

it.each(['https://api.example.org/v1/models', 'https://localhost.example.org/v1', 'http://localhost:11434/api/tags'])('sends no cookie to %s', async (url) => {
  expect((await send(url)).init).toMatchObject({ credentials: 'omit', redirect: 'manual', referrerPolicy: 'no-referrer' });
});
