import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Kept, Records } from './vault';

/** An app that answers with the pieces a feature gives it, like native/App/Shell/Bridge.swift. */
function appWith(features: Record<string, (request: Uint8Array<ArrayBuffer>) => (string | Uint8Array)[]>) {
  const running = new Map<string, (string | Uint8Array)[]>();
  const messages: Record<string, unknown>[] = [];
  const bytes = (text: string) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
  const postMessage = vi.fn(async (message: Record<string, string>) => {
    messages.push(message);
    if (message.do === 'start') running.set(message.id!, features[message.feature!]!(bytes(message.request!)));
    if (message.do === 'cancel') running.delete(message.id!);
    const next = running.get(message.id!)?.shift();
    // A text stands for the code of a refusal.
    if (typeof next === 'string') return { error: next };
    return { piece: next ? btoa(String.fromCharCode(...next)) : null };
  });
  vi.stubGlobal('webkit', { messageHandlers: { opensteuer: { postMessage } } });
  return messages;
}

const text = (value: string) => new TextEncoder().encode(value);

beforeEach(() => {
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe('the way to the app', () => {
  it('is not there in a browser', async () => {
    const { inApp, native } = await import('./native');
    expect(inApp).toBe(false);
    expect(await native.available()).toEqual({ ocr: false, model: 'none', speech: false, scan: false });
    await expect(native.ask('vault', new Uint8Array())).rejects.toThrow('no_app');
  });

  it('says what the device can do, without asking what takes long', async () => {
    let asked = '';
    appWith({ available: (request) => [(asked = new TextDecoder().decode(request), text('{"ocr":true,"model":"none","speech":false}'))] });
    const { inApp, native } = await import('./native');
    expect(inApp).toBe(true);
    expect(await native.available()).toEqual({ ocr: true, model: 'none', speech: false, scan: false });
    expect(asked).toBe('start');
  });

  it('hands on the pieces one by one, and every byte arrives as it was', async () => {
    const all = Uint8Array.from({ length: 70_000 }, (_, at) => at % 256);
    let asked = new Uint8Array();
    appWith({ echo: (request) => ((asked = request), [text('a'), text('b')]) });
    const { native } = await import('./native');
    const pieces: string[] = [];
    for await (const piece of native.call('echo', all)) pieces.push(new TextDecoder().decode(piece));
    expect(pieces).toEqual(['a', 'b']);
    expect(asked).toEqual(all);
  });

  it('gives the reason of a refusal', async () => {
    appWith({ ocr: () => ['no_text'] });
    const { native, NativeError } = await import('./native');
    await expect(native.ask('ocr', new Uint8Array())).rejects.toEqual(new NativeError('no_text'));
  });

  it('ends the work in the app when nobody listens any more', async () => {
    const messages = appWith({ model: () => [text('a'), text('b'), text('c')] });
    const { native } = await import('./native');
    for await (const _ of native.call('model', new Uint8Array())) break;
    expect(messages.at(-1)).toMatchObject({ do: 'cancel', id: messages[0]!.id });

    const stop = new AbortController();
    const heard = async () => {
      for await (const _ of native.call('model', new Uint8Array(), stop.signal)) stop.abort();
    };
    await expect(heard()).rejects.toThrow();
    expect(messages.at(-1)).toMatchObject({ do: 'cancel' });
  });
});

describe('the vault of the app', () => {
  const kept: Kept = { revision: 'r1', content: 'c1', build: 'b1', database: Uint8Array.from([10, 0, 255]), rules: null };

  /** The files of native/App/Features/Vault.swift in memory. */
  function files() {
    const records = new Map<string, Uint8Array>();
    const ask = vi.fn(async (request: Uint8Array<ArrayBuffer>) => {
      const end = request.indexOf(10);
      const { do: order, key } = JSON.parse(new TextDecoder().decode(request.subarray(0, end))) as { do: string; key: string };
      if (order === 'write') records.set(key, request.slice(end + 1));
      if (order === 'clear') records.clear();
      if (order !== 'read') return Uint8Array.of(1);
      const found = records.get(key);
      return found ? Uint8Array.from([1, ...found]) : Uint8Array.of(0);
    });
    return { records, ask };
  }

  it('gives back what was kept, with and without rules', async () => {
    const { nativeStorage } = await import('./vault-native');
    const storage = nativeStorage(files().ask);
    expect(await storage.read('state')).toBeUndefined();
    for (const rules of [null, new Uint8Array(), Uint8Array.from([10, 7])]) {
      await storage.write('state', { ...kept, rules });
      expect(await storage.read('state')).toEqual({ ...kept, rules });
    }
    const backup: Records['backup'] = { at: '2026-12-23T10:00:00Z', revision: 'r1' };
    await storage.write('backup', backup);
    expect(await storage.read('backup')).toEqual(backup);
    await storage.clear();
    expect(await storage.read('state')).toBeUndefined();
  });

  it('never takes a damaged file for an empty device', async () => {
    const { nativeStorage } = await import('./vault-native');
    const { records, ask } = files();
    const storage = nativeStorage(ask);
    await storage.write('state', kept);
    const whole = records.get('state')!;
    for (const damaged of [whole.slice(0, -1), whole.slice(5), new Uint8Array()]) {
      records.set('state', damaged);
      await expect(storage.read('state')).rejects.toBeInstanceOf(DOMException);
    }
  });

  it('says so when something could not be kept', async () => {
    const { nativeStorage } = await import('./vault-native');
    const storage = nativeStorage(() => Promise.reject(new Error('failed')));
    await expect(storage.write('state', kept)).rejects.toBeInstanceOf(DOMException);
  });
});

describe('photos of a certificate', () => {
  const answer = (status: number, body: string) => ({ status, headers: [] as [string, string][], body: text(body) });
  const proposals = answer(200, '{"values":[]}');

  it('are read by the app and checked by the program', async () => {
    appWith({ ocr: () => [text('{"readings":[]}')] });
    const { readCertificate } = await import('./photos');
    const aside = vi.fn();
    const checked: string[] = [];
    const check = async (words: Uint8Array) => (checked.push(new TextDecoder().decode(words)), proposals);
    expect(await readCertificate('image/heic', text('photo'), aside, check)).toBe(proposals);
    expect(aside).not.toHaveBeenCalled();
    expect(checked).toEqual(['{"readings":[]}']);
  });

  it('a PDF with text needs no picture, a scanned one does', async () => {
    const messages = appWith({ ocr: () => [text('words')] });
    const { readCertificate } = await import('./photos');
    const check = vi.fn(async () => proposals);
    const read = answer(200, '{}');
    expect(await readCertificate('application/pdf', text('%PDF-'), async () => read, check)).toBe(read);
    expect(messages).toEqual([]);
    expect(await readCertificate('application/pdf', text('%PDF-'), async () => answer(422, '{"detail":"no_photos"}'), check)).toBe(proposals);
  });

  it('without words are refused with the reason', async () => {
    appWith({ ocr: () => ['no_text'] });
    const { readCertificate } = await import('./photos');
    const check = vi.fn();
    const refused = await readCertificate('image/png', text('photo'), vi.fn(), check);
    expect([refused.status, new TextDecoder().decode(refused.body)]).toEqual([422, '{"detail":"no_text"}']);
    expect(check).not.toHaveBeenCalled();
  });
});
