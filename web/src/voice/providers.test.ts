import { afterEach, describe, expect, it, vi } from 'vitest';
import { appListener, appPrepares, appSpeaker, appTalks } from './app';
import { browserListener, browserSpeaker, onDevice, installPack } from './browser';
import { HERE } from './provider';
import { browser, makerOf } from './providers/browser';
import { device } from './providers/device';
import { endOfSpeech } from './recorder';

afterEach(() => {
  vi.unstubAllGlobals();
});

const AWAY = { local: false as const, name: 'Google' };
const options = (over = {}) => ({ signal: new AbortController().signal, done: new AbortController().signal, onPartial: vi.fn(), onLevel: vi.fn(), ...over });
const encoded = (value: object) => btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(value))));

describe('the recogniser of the browser', () => {
  function stub(act: (ear: Record<string, (event?: unknown) => void>) => void) {
    const ears: Record<string, unknown>[] = [];
    class Recognition {
      constructor() {
        ears.push(this as never);
      }
      start() {
        queueMicrotask(() => act(this as never));
      }
      stop() {}
      abort() {}
    }
    vi.stubGlobal('SpeechRecognition', Recognition);
    return ears;
  }

  it('keeps the sound on the device when that was chosen, and only then says so', async () => {
    const ears = stub((ear) => {
      ear.onresult?.({ results: [[{ transcript: ' 18 Kilometer ' }]] });
      ear.onend?.();
    });
    expect(await browserListener(HERE).listen(options())).toBe('18 Kilometer');
    expect(ears[0]?.processLocally).toBe(true);
    await browserListener(AWAY).listen(options());
    expect(ears[1]?.processLocally).toBeUndefined();
    expect([browserListener(HERE).receiver, browserListener(AWAY).receiver]).toEqual([HERE, AWAY]);
  });

  it.each([['not-allowed', 'denied'], ['audio-capture', 'no_microphone'], ['language-not-supported', 'no_language'], ['network', 'network'], ['odd', 'failed']])('%s is %s', async (error, code) => {
    stub((ear) => {
      ear.onerror?.({ error });
      ear.onend?.();
    });
    await expect(browserListener(HERE).listen(options())).rejects.toMatchObject({ code });
  });

  it('takes silence for no answer', async () => {
    stub((ear) => {
      ear.onerror?.({ error: 'no-speech' });
      ear.onend?.();
    });
    expect(await browserListener(HERE).listen(options())).toBe('');
  });

  it('knows whether German is on the device', async () => {
    expect(await onDevice()).toBe('none');
    for (const [state, expected] of [['available', 'ready'], ['downloadable', 'download'], ['unavailable', 'none']]) {
      vi.stubGlobal('SpeechRecognition', { available: () => Promise.resolve(state) });
      expect(await onDevice()).toBe(expected);
    }
  });

  it('takes the plain pack where the browser has no better one', async () => {
    const install = vi.fn(() => Promise.resolve(true));
    vi.stubGlobal('SpeechRecognition', { available: ({ quality }: { quality?: string }) => Promise.resolve(quality ? 'unavailable' : 'downloadable'), install });
    expect(await onDevice()).toBe('download');
    expect(await installPack()).toBe(true);
    expect(install).toHaveBeenCalledWith({ langs: ['de-DE'], processLocally: true });
  });

  it('does not ask a second time after the question closed the page', async () => {
    vi.stubGlobal('SpeechRecognition', { available: () => Promise.resolve('available') });
    sessionStorage.setItem('opensteuer.voice.asked', '1');
    expect(await onDevice()).toBe('none');
    sessionStorage.clear();
    expect(await onDevice()).toBe('ready');
  });

  it('names the maker', () => {
    expect(makerOf('Mozilla/5.0 Chrome/150.0 Safari/537.36 Edg/150.0')).toBe('Microsoft');
    expect(makerOf('Mozilla/5.0 Chrome/150.0 Safari/537.36')).toBe('Google');
    expect(makerOf('Mozilla/5.0 (iPhone) Version/27.0 Mobile Safari/604.1')).toBe('Apple');
  });
});

describe('the voice of the browser', () => {
  const voices = (...list: object[]) => vi.stubGlobal('speechSynthesis', { getVoices: () => list });

  it('uses a German voice of the device, a distant one only with a yes', async () => {
    voices({ lang: 'en-US', localService: true }, { lang: 'de-DE', localService: false });
    expect(await browserSpeaker(HERE)).toBeNull();
    expect((await browserSpeaker(AWAY))?.receiver).toBe(AWAY);
    voices({ lang: 'de-DE', localService: false }, { lang: 'de_AT', localService: true });
    expect((await browserSpeaker(HERE))?.receiver).toBe(HERE);
  });
});

describe('the app around the page', () => {
  function app(answers: Record<string, ({ piece: string | null } | { error: string })[]>) {
    const messages: { do: string; id: string; feature?: string; request?: string }[] = [];
    const running = new Map<string, ({ piece: string | null } | { error: string })[]>();
    vi.stubGlobal('webkit', {
      messageHandlers: {
        opensteuer: {
          postMessage: (message: (typeof messages)[number]) => {
            messages.push(message);
            if (message.do === 'start') running.set(message.id, [...(answers[message.feature ?? ''] ?? [{ error: 'unknown' }])]);
            return Promise.resolve(running.get(message.id)?.shift() ?? { piece: null });
          },
        },
      },
    });
    return messages;
  }

  it('listens piece by piece', async () => {
    app({ available: [{ piece: encoded({ speech: true }) }], speech_listen: [{ piece: encoded({ level: 0.5 }) }, { piece: encoded({ partial: 'fünf' }) }, { piece: encoded({ heard: 'fünf Tage' }) }, { piece: null }] });
    expect(await appTalks()).toBe('ready');
    const asked = options();
    expect(await appListener.listen(asked)).toBe('fünf Tage');
    expect(asked.onPartial).toHaveBeenCalledWith('fünf');
    expect(asked.onLevel).toHaveBeenCalledWith(0.5);
  });

  it('knows an app without speech, and its refusals', async () => {
    expect(await appTalks()).toBe('none');
    app({ available: [{ piece: encoded({ map: true }) }], speech_listen: [{ error: 'denied' }] });
    expect(await appTalks()).toBe('none');
    await expect(appListener.listen(options())).rejects.toMatchObject({ code: 'denied' });
  });

  it('loads the language pack of the device only if asked', async () => {
    const messages = app({ available: [{ piece: encoded({ speech: false, speechPack: true }) }], speech_prepare: [{ piece: null }] });
    expect(await device.state(null)).toEqual({ listen: 'download', speak: 'ready' });
    expect(await browser.state(null)).toEqual({ listen: 'none', speak: 'none' });
    expect(messages.some((m) => m.feature === 'speech_prepare')).toBe(false);
    expect(await device.prepare?.()).toBe(true);
    app({ speech_prepare: [{ error: 'no_language' }] });
    expect(await appPrepares()).toBe(false);
  });

  it('tells the app to stop talking', async () => {
    const messages = app({ speech_speak: [{ piece: encoded({}) }, { piece: encoded({}) }, { piece: encoded({}) }] });
    const over = new AbortController();
    const speaking = appSpeaker.speak('Wie weit?', over.signal);
    over.abort();
    await speaking;
    expect(messages.at(-1)?.do).toBe('cancel');
  });
});

describe('the end of a recorded answer', () => {
  it('comes with silence after speech, not before it', () => {
    const over = endOfSpeech();
    expect([over(0, 0), over(0.2, 3000), over(0, 4000), over(0, 4400)]).toEqual(['go', 'go', 'go', 'end']);
    const silent = endOfSpeech();
    expect([silent(0, 0), silent(0, 7100)]).toEqual(['go', 'nothing']);
    const endless = endOfSpeech();
    endless(0.2, 0);
    expect(endless(0.2, 25_100)).toBe('end');
  });
});
