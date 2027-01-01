import { afterEach, beforeEach, expect, it, vi } from 'vitest';

const MODEL = { model: { path: '/ki/llm', name: 'EXAMPLE-1', operator: 'Beispiel' } };
let includedOf: () => Promise<string>;
let hostOf: typeof import('./host').hostOf;
const assign = vi.fn();
beforeEach(async () => {
  vi.resetModules();
  ({ includedOf, hostOf } = await import('./host'));
  localStorage.clear();
  sessionStorage.clear();
  assign.mockReset();
  vi.stubGlobal('location', { pathname: '/uebersicht', search: '?fall=1', assign });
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

const OPEN = async () => Response.json({ members: '/ki/host.json', signIn: '/oauth2/start' });
const out = async () => new Response('{}', { status: 401 });
const signedIn = async () => Response.json({ passkey: '/passkey', included: MODEL });

it('leaves somebody without an invitation alone', async () => {
  const asked = host(OPEN, out);
  expect(await hostOf()).toEqual({ signIn: '/oauth2/start' });
  expect(await includedOf()).toBe('null');
  expect(asked.mock.calls.map(([url]) => url)).toEqual(['/host.json', '/ki/host.json']);
  expect(assign).not.toHaveBeenCalled();
});

it('gives invited people what is included, and renews their login once per tab', async () => {
  host(OPEN, signedIn);
  expect(await hostOf()).toEqual({ included: MODEL, passkey: '/passkey' });
  for (const times of [1, 1]) {
    vi.resetModules();
    ({ hostOf } = await import('./host'));
    host(OPEN, out);
    expect(await hostOf()).toEqual({ signIn: '/oauth2/start' });
    expect(assign).toHaveBeenCalledTimes(times);
  }
  expect(assign).toHaveBeenCalledWith('/oauth2/start?rd=%2Fuebersicht%3Ffall%3D1');
});

it.each([
  ['//elsewhere.example', '/oauth2/start'],
  ['/ki/host.json', 'https://elsewhere.example/login'],
])('follows only addresses of its own host: %s, %s', async (members, signIn) => {
  host(async () => Response.json({ members, signIn }), out);
  expect((await hostOf()).signIn).toBeUndefined();
});
