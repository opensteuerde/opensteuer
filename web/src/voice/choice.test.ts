import { afterEach, describe, expect, it, vi } from 'vitest';
import { findVoice, HOME, keepChoice, readChoice, withSpareListener, withSpareSpeaker } from './choice';
import { HERE, VoiceError, type Listener, type Speaker, type VoiceProblem } from './provider';
import { fetchSpeech } from './server';

vi.mock('./server', async (original) => ({ ...(await original<object>()), fetchSpeech: vi.fn() }));

const AWAY = { local: false as const, name: 'speech.example.org' };
const options = { signal: new AbortController().signal, done: new AbortController().signal, onPartial: () => undefined, onLevel: () => undefined };
const never = new AbortController().signal;

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe('a service that fails in the middle', () => {
  const failing = (code: VoiceProblem): Listener => ({ receiver: AWAY, listen: () => Promise.reject(new VoiceError(code)) });
  const spare: Listener = { receiver: HERE, listen: () => Promise.resolve('18') };

  it('is followed by the device', async () => {
    const both = withSpareListener(failing('network'), spare);
    await expect(both.listen(options)).rejects.toMatchObject({ code: 'moved' });
    expect(await both.listen(options)).toBe('18');
    // Names stay typed: what was chosen before still counts.
    expect(both.receiver).toBe(AWAY);
  });

  it('says that the credit was the reason', async () => {
    await expect(withSpareListener(failing('no_credit'), spare).listen(options)).rejects.toMatchObject({ code: 'moved', reason: 'no_credit' });
  });

  it('changes nothing about a microphone that is not allowed', async () => {
    await expect(withSpareListener(failing('denied'), spare).listen(options)).rejects.toMatchObject({ code: 'denied' });
  });

  it('says the same sentence with the voice of the device', async () => {
    const said: string[] = [];
    const first: Speaker = { receiver: AWAY, speak: vi.fn(() => Promise.reject(new VoiceError('network'))) };
    const both = withSpareSpeaker(first, { receiver: HERE, speak: (text) => (said.push(text), Promise.resolve()) });
    await both.speak('Wie weit?', never);
    await both.speak('Wie lange?', never);
    expect(said).toEqual(['Wie weit?', 'Wie lange?']);
    expect(first.speak).toHaveBeenCalledOnce();
  });
});

describe('the choice', () => {
  const ears = () => {
    vi.stubGlobal('SpeechRecognition', { available: () => Promise.resolve('available') });
    vi.stubGlobal('speechSynthesis', { getVoices: () => [{ lang: 'de-DE', localService: true }] });
  };
  const known = (url: string) => ({ offered: true, providers: { compatible: { host: 'x', local: false, listens: false, speaks: true, has_key: false, url, voice: '' } } });

  it('is the device until somebody chooses', async () => {
    ears();
    vi.mocked(fetchSpeech).mockResolvedValue({ offered: true, providers: {} });
    expect(readChoice()).toEqual(HOME);
    expect(await findVoice()).toMatchObject({ allAllowed: true, voice: { listener: { receiver: HERE }, speaker: { receiver: HERE } } });
    // A server of one's own is not used by itself.
    vi.mocked(fetchSpeech).mockResolvedValue(known('https://speech.example.org'));
    expect(await findVoice()).toMatchObject({ allAllowed: true });
  });

  it('mixes a voice from outside with the ears of the device', async () => {
    ears();
    vi.mocked(fetchSpeech).mockResolvedValue(known('https://speech.example.org'));
    keepChoice({ ...HOME, speak: 'compatible', agreed: { compatible: 'speech.example.org' } });
    expect(await findVoice()).toMatchObject({ allAllowed: false, voice: { listener: { receiver: HERE }, speaker: { receiver: AWAY } } });
    // Another address than the one of the yes gets nothing.
    vi.mocked(fetchSpeech).mockResolvedValue(known('https://other.example.org'));
    expect(await findVoice()).toMatchObject({ allAllowed: true, voice: { speaker: { receiver: HERE } } });
  });

  it('starts at once with a service that has a key and a yes, until it is taken back', async () => {
    ears();
    vi.mocked(fetchSpeech).mockResolvedValue({ offered: true, providers: { fish: { host: 'x', local: false, listens: false, speaks: true, has_key: true, url: '', voice: '' } } });
    expect(await findVoice()).toMatchObject({ allAllowed: false, voice: { listener: { receiver: HERE }, speaker: { receiver: { name: 'Fish Audio' } } } });
    keepChoice(HOME);
    expect(await findVoice()).toMatchObject({ allAllowed: true, voice: { speaker: { receiver: HERE } } });
  });

  it('has to be made where the device cannot listen', async () => {
    expect(await findVoice()).toBeNull();
    keepChoice({ ...HOME, listen: 'gone' });
    expect(await findVoice()).toBeNull();
  });
});
