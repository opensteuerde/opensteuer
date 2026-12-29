// What every way to listen and to speak has to keep to. A new adapter is tested here as soon as it is in the registry.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { request } from '../transport';
import { record } from './recorder';
import { VoiceError, type Role, type SpeechStatus } from './provider';
import { ADAPTERS, DEVICE } from './providers';

vi.mock('../transport', () => ({ request: vi.fn() }));
vi.mock('./recorder', () => ({ record: vi.fn() }));

const ROLES: Role[] = ['listen', 'speak'];
const asked = vi.mocked(request);
const recorded = vi.mocked(record);
const status: SpeechStatus = {
  offered: true,
  providers: Object.fromEntries(ADAPTERS.map(({ id }) => [id, { host: 'speech.example.org', local: false, listens: true, speaks: true, has_key: true, url: 'https://speech.example.org', voice: '', operator: 'https://speech.example.org' }])),
};
const options = (over = {}) => ({ signal: new AbortController().signal, done: new AbortController().signal, onPartial: vi.fn(), onLevel: vi.fn(), ...over });

/** The sentence a stubbed browser spoke or a stubbed player played. */
let act: (ear: { onresult?: (event: unknown) => void; onerror?: (event: unknown) => void; onend?: () => void }) => void;

beforeEach(() => {
  act = (ear) => {
    ear.onresult?.({ results: [[{ transcript: '18 Kilometer' }]] });
    ear.onend?.();
  };
  class Recognition {
    static available = () => Promise.resolve('available');
    onend?: () => void;
    start() {
      queueMicrotask(() => act(this));
    }
    stop() {}
    abort() {
      this.onend?.();
    }
  }
  class Words {
    onend?: () => void;
    constructor(readonly text: string) {}
  }
  vi.stubGlobal('SpeechRecognition', Recognition);
  vi.stubGlobal('SpeechSynthesisUtterance', Words);
  vi.stubGlobal('speechSynthesis', {
    getVoices: () => [{ lang: 'de-DE', localService: true }, { lang: 'de-DE', localService: false }],
    cancel: () => undefined,
    speak: (words: Words) => queueMicrotask(() => words.onend?.()),
  });
  vi.stubGlobal('Audio', class {
    onended?: () => void;
    pause() {}
    play() {
      queueMicrotask(() => this.onended?.());
      return Promise.resolve();
    }
  });
  vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('nobody may ask past the transport'))));
  URL.createObjectURL = () => 'blob:sound';
  URL.revokeObjectURL = () => undefined;
  recorded.mockResolvedValue(new Blob(['sound'], { type: 'audio/webm' }));
  asked.mockImplementation((path: string) => Promise.resolve(path.endsWith('/listen') ? Response.json({ text: '18 Kilometer' }) : new Response('mp3')));
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

it('has every id once, and the device first', () => {
  expect(new Set(ADAPTERS.map(({ id }) => id)).size).toBe(ADAPTERS.length);
  expect(ADAPTERS[0]).toBe(DEVICE);
  expect(DEVICE).toMatchObject({ needs: 'nothing', consent: null });
});

it('names a provider only in its own file and in the registry', () => {
  const files = import.meta.glob<string>(['./**/*.{ts,tsx}', '../assistant/SettingsPage.tsx', '../texts.ts', '!./**/*.test.{ts,tsx}'], { query: '?raw', import: 'default', eager: true });
  const named = Object.keys(files).filter((name) => /fish|openai/i.test(files[name] as string));
  expect(named.sort()).toEqual(['./providers/compatible.ts', './providers/fish.ts', './providers/index.ts']);
});

it.each(ADAPTERS.filter(({ needs }) => needs !== 'nothing').map((adapter) => [adapter.id, adapter] as const))('%s says when the credit is used up', async (_, adapter) => {
  asked.mockImplementation(() => Promise.resolve(Response.json({ detail: 'no_credit' }, { status: 502 })));
  await expect((await adapter.listener(status))?.listen(options())).rejects.toMatchObject({ code: 'no_credit' });
  await expect((await adapter.speaker(status))?.speak('Wie weit?', new AbortController().signal)).rejects.toMatchObject({ code: 'no_credit' });
});

describe.each(ADAPTERS.map((adapter) => [adapter.id, adapter] as const))('%s', (_, adapter) => {
  const receiver = adapter.receiver('https://speech.example.org');

  it('describes itself', () => {
    expect(adapter.name).not.toBe('');
    expect(adapter.can.german).toBe(true);
    for (const role of ROLES.filter((r) => adapter.can[r])) {
      const hint = adapter.hint[role];
      expect(typeof hint === 'string' ? hint : hint()).toMatch(/\.$/);
    }
    // What the host includes is entered nowhere.
    if (adapter.needs === 'key' || adapter.needs === 'address') expect(adapter.fields?.[adapter.needs]?.label).toBeTruthy();
    else expect([adapter.fields?.key, adapter.fields?.address]).toEqual([undefined, undefined]);
  });

  it('asks for a yes exactly when something leaves the device', () => {
    expect(receiver.local).toBe(adapter.can.onDevice);
    expect(adapter.consent === null).toBe(adapter.can.onDevice);
    if (!receiver.local) expect(receiver.name).not.toBe('');
  });

  it('says where a price comes from and when it was read', () => {
    if (!adapter.price) return expect(adapter.needs).not.toBe('key');
    expect(adapter.price.source).toMatch(/^https:/);
    expect(adapter.price.read).toMatch(/^20\d\d-\d\d-\d\d$/);
    for (const role of ROLES.filter((r) => adapter.can[r])) expect(adapter.price[role]).toMatch(/\d/);
  });

  it('is offered only where it works', async () => {
    expect(await adapter.state(status)).toEqual({ listen: 'ready', speak: 'ready' });
    // Nobody asks a service but the program, which runs in the page itself in the browser edition.
    const service = adapter.needs !== 'nothing';
    expect((await adapter.state(null)).listen === 'none').toBe(service);
    const missing = adapter.needs === 'host' ? 'none' : 'setup';
    if (service) expect(await adapter.state({ offered: true, providers: {} })).toEqual({ listen: missing, speak: missing });
  });

  it('hears an answer and says a sentence, and only a service is asked', async () => {
    const listener = await adapter.listener(status);
    const speaker = await adapter.speaker(status);
    expect([listener?.receiver, speaker?.receiver]).toEqual([receiver, receiver]);
    expect(await listener?.listen(options())).toBe('18 Kilometer');
    await speaker?.speak('Wie weit?', new AbortController().signal);
    const paths = asked.mock.calls.map(([path]) => path);
    expect(paths).toEqual(adapter.needs === 'nothing' ? [] : [`/assistant/speech/${adapter.id}/listen`, `/assistant/speech/${adapter.id}/speak`]);
    expect(fetch).not.toHaveBeenCalled();
  });

  it('leaves the app to the device, as the app promises', async () => {
    vi.stubGlobal('webkit', { messageHandlers: { opensteuer: { postMessage: () => Promise.resolve({ error: 'unknown' }) } } });
    if (!adapter.can.onDevice) expect(await adapter.state(status)).toEqual({ listen: 'none', speak: 'none' });
  });

  it('hands its signal to every request, so that stopping ends it at the service', async () => {
    const { signal } = new AbortController();
    await (await adapter.listener(status))?.listen(options({ signal }));
    await (await adapter.speaker(status))?.speak('Wie weit?', signal);
    for (const [, init] of asked.mock.calls) expect(init?.signal).toBe(signal);
  });

  it('ends without an answer when it is stopped', async () => {
    const over = new AbortController();
    act = () => undefined;
    recorded.mockImplementation(({ signal }) => new Promise((resolve) => signal.addEventListener('abort', () => resolve(null))));
    const heard = (await adapter.listener(status))?.listen(options({ signal: over.signal }));
    await Promise.resolve();
    over.abort();
    expect(await heard).toBe('');
    await expect((await adapter.speaker(status))?.speak('Wie weit?', AbortSignal.abort())).resolves.toBeUndefined();
  });

  it('fails with a problem the conversation knows', async () => {
    act = (ear) => {
      ear.onerror?.({ error: 'network' });
      ear.onend?.();
    };
    asked.mockResolvedValue(new Response('{}', { status: 502 }));
    await expect((await adapter.listener(status))?.listen(options())).rejects.toBeInstanceOf(VoiceError);
    if (adapter.needs !== 'nothing') await expect((await adapter.speaker(status))?.speak('Wie weit?', new AbortController().signal)).rejects.toBeInstanceOf(VoiceError);
  });
});
