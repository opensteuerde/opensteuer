// Listening and speaking with what the browser brings along (Web Speech API, read on 23 December 2026 at MDN).
// `processLocally` keeps the sound on the device; without it the browser sends it to its maker.

import { VoiceError, type Listener, type Receiver, type Speaker, type VoiceProblem } from './provider';

export const LANGUAGE = 'de-DE';

interface RecognitionEvent {
  results: ArrayLike<ArrayLike<{ transcript: string; confidence?: number }> & { isFinal: boolean }>;
}
interface Recognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  processLocally?: boolean;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
interface Pack {
  langs: string[];
  processLocally: true;
  quality?: 'dictation';
}
interface RecognitionClass {
  new (): Recognition;
  available?(options: Pack): Promise<'available' | 'downloadable' | 'downloading' | 'unavailable'>;
  install?(options: Pack): Promise<boolean>;
}

/** The better pack first. Chrome 158 only has the plain one for German (tried on 24 December 2026). */
const PLAIN: Pack = { langs: [LANGUAGE], processLocally: true };
const PACKS: Pack[] = [{ ...PLAIN, quality: 'dictation' }, PLAIN];

const recognition = (): RecognitionClass | undefined => {
  const page = globalThis as { SpeechRecognition?: RecognitionClass; webkitSpeechRecognition?: RecognitionClass };
  return page.SpeechRecognition ?? page.webkitSpeechRecognition;
};

export type OnDevice = 'ready' | 'download' | 'none';

/** A browser built without the service behind `available` closes the whole page at that call, so it is asked once per tab. */
const ASKED = 'opensteuer.voice.asked';
let asking = 0;

async function packState(pack: Pack): Promise<OnDevice> {
  const Recogniser = recognition();
  if (!Recogniser?.available) return 'none';
  if (asking === 0 && sessionStorage.getItem(ASKED)) return 'none';
  asking += 1;
  sessionStorage.setItem(ASKED, '1');
  try {
    const state = await Recogniser.available(pack);
    return state === 'available' ? 'ready' : state === 'downloadable' || state === 'downloading' ? 'download' : 'none';
  } finally {
    asking -= 1;
    if (asking === 0) sessionStorage.removeItem(ASKED);
  }
}

/** The state of the first German pack this browser knows, and the pack. */
async function findPack(): Promise<{ state: OnDevice; pack: Pack }> {
  for (const pack of PACKS) {
    const state = await packState(pack).catch(() => 'none' as const);
    if (state !== 'none') return { state, pack };
  }
  return { state: 'none', pack: PLAIN };
}

/** Whether the browser recognises German on the device itself. */
export const onDevice = async (): Promise<OnDevice> => (await findPack()).state;

/** Loads the German language pack of the browser once. */
export async function installPack(): Promise<boolean> {
  try {
    return (await recognition()?.install?.((await findPack()).pack)) === true;
  } catch {
    return false;
  }
}

/** Below this the recogniser counts as unsure; a 0 only means that it does not say. */
const SURE = 0.6;

export const browserListens = () => recognition() !== undefined;

const PROBLEMS: Record<string, VoiceProblem> = {
  'not-allowed': 'denied', 'service-not-allowed': 'denied', 'audio-capture': 'no_microphone', 'language-not-supported': 'no_language', network: 'network',
};

/** `receiver` decides whether the browser has to keep the sound on the device. */
export function browserListener(receiver: Receiver): Listener {
  return {
    receiver,
    listen: ({ signal, done, onPartial, onDoubt }) =>
      new Promise((resolve, reject) => {
        const Recogniser = recognition();
        if (!Recogniser) return reject(new VoiceError('failed'));
        const ear = new Recogniser();
        ear.lang = LANGUAGE;
        ear.interimResults = true;
        ear.continuous = false;
        ear.maxAlternatives = 1;
        // Never without: if the pack is gone, the browser refuses instead of sending the sound away.
        if (receiver.local) ear.processLocally = true;
        let heard = '';
        let doubt = false;
        let problem: VoiceProblem | null = null;
        const abort = () => ear.abort();
        const finish = () => ear.stop();
        signal.addEventListener('abort', abort, { once: true });
        done.addEventListener('abort', finish, { once: true });
        ear.onresult = ({ results }) => {
          heard = Array.from(results, (result) => result[0]?.transcript ?? '').join('');
          doubt = Array.from(results, (result) => result[0]?.confidence ?? 0).some((sure) => sure > 0 && sure < SURE);
          onPartial(heard.trim());
        };
        // Silence and an end by hand are no failures; `onend` follows in every case.
        ear.onerror = ({ error }) => {
          if (error !== 'no-speech' && error !== 'aborted') problem = PROBLEMS[error] ?? 'failed';
        };
        ear.onend = () => {
          signal.removeEventListener('abort', abort);
          done.removeEventListener('abort', finish);
          if (problem) return reject(new VoiceError(problem));
          if (doubt) onDoubt?.();
          resolve(signal.aborted ? '' : heard.trim());
        };
        try {
          ear.start();
        } catch {
          reject(new VoiceError('failed'));
        }
      }),
  };
}

/** The voices often arrive a moment after the page. */
async function voices(): Promise<SpeechSynthesisVoice[]> {
  const speech = globalThis.speechSynthesis;
  if (!speech) return [];
  const now = speech.getVoices();
  if (now.length > 0) return now;
  return new Promise((resolve) => {
    const answer = () => {
      clearTimeout(patience);
      speech.removeEventListener?.('voiceschanged', answer);
      resolve(speech.getVoices());
    };
    const patience = setTimeout(answer, 1000);
    speech.addEventListener?.('voiceschanged', answer);
  });
}

/** The best German voice of the device, or of the maker of the browser. */
export async function browserSpeaker(receiver: Receiver): Promise<Speaker | null> {
  const german = (await voices()).filter((v) => /^de([-_]|$)/i.test(v.lang)).sort((a, b) => Number(/de[-_]DE/i.test(b.lang)) - Number(/de[-_]DE/i.test(a.lang)));
  const voice = german.find((v) => v.localService === receiver.local);
  if (!voice) return null;
  const speech = globalThis.speechSynthesis;
  return {
    receiver,
    prime() {
      const nothing = new SpeechSynthesisUtterance('');
      nothing.volume = 0;
      speech.speak(nothing);
    },
    speak: (text, signal) =>
      new Promise((resolve) => {
        if (signal.aborted) return resolve();
        const words = new SpeechSynthesisUtterance(text);
        words.voice = voice;
        words.lang = voice.lang;
        const end = () => {
          clearTimeout(patience);
          signal.removeEventListener('abort', stop);
          resolve();
        };
        const stop = () => {
          speech.cancel();
          end();
        };
        // Some browsers forget to say that they are done.
        const patience = setTimeout(stop, 5000 + text.length * 130);
        words.onend = end;
        words.onerror = end;
        signal.addEventListener('abort', stop, { once: true });
        speech.cancel();
        speech.speak(words);
      }),
  };
}
