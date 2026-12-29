// Listening and speaking through the app around the page (docs/app/e5h-voice.md, "The app"). The messages are those of the
// bridge of the native app: `start`, `next` and `cancel`, bytes as base64. This file only adds two features to it.

import { LANGUAGE, type OnDevice } from './browser';
import { VoiceError, type Listener, type Speaker, type VoiceProblem } from './provider';

type Message = { do: 'start'; id: string; feature: string; request: string } | { do: 'next' | 'cancel'; id: string };
type Answer = { piece: string | null } | { error: string };
interface Handler {
  postMessage(message: Message): Promise<Answer>;
}

/** What `speech_listen` sends while it listens; the last piece carries `heard`. */
type Heard = { partial?: string; level?: number; heard?: string };

const handler = () => (globalThis as { webkit?: { messageHandlers?: Record<string, Handler | undefined> } }).webkit?.messageHandlers?.opensteuer;

const encode = (value: object) => btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(value))));
const decode = (piece: string): unknown => {
  const text = new TextDecoder().decode(Uint8Array.from(atob(piece), (c) => c.charCodeAt(0)));
  return text ? JSON.parse(text) : {};
};

const PROBLEMS: VoiceProblem[] = ['denied', 'no_microphone', 'no_language'];

async function* call(feature: string, request: object, signal: AbortSignal): AsyncGenerator<unknown, void> {
  const app = handler();
  if (!app) throw new VoiceError('failed');
  const id = crypto.randomUUID();
  const cancel = () => void app.postMessage({ do: 'cancel', id });
  signal.addEventListener('abort', cancel, { once: true });
  let over = false;
  try {
    for (let message: Message = { do: 'start', id, feature, request: encode(request) }; !signal.aborted; message = { do: 'next', id }) {
      const answer = await app.postMessage(message);
      if (signal.aborted) return;
      if ('error' in answer) {
        over = true;
        throw new VoiceError(PROBLEMS.find((p) => p === answer.error) ?? 'failed');
      }
      if (answer.piece === null) {
        over = true;
        return;
      }
      yield decode(answer.piece);
    }
  } finally {
    signal.removeEventListener('abort', cancel);
    if (!over && !signal.aborted) cancel();
  }
}

/** Whether there is an app around the page. */
export const insideApp = () => handler() !== undefined;

/** Whether the app recognises and speaks German on the device, now or once a language pack is loaded. */
export async function appTalks(): Promise<OnDevice> {
  if (!insideApp()) return 'none';
  try {
    for await (const piece of call('available', {}, new AbortController().signal)) {
      const { speech, speechPack } = piece as { speech?: boolean; speechPack?: boolean };
      return speech ? 'ready' : speechPack ? 'download' : 'none';
    }
  } catch {
    // An older app does not know the question.
  }
  return 'none';
}

/** Loads the German language pack of the device once. */
export async function appPrepares(): Promise<boolean> {
  try {
    for await (const _ of call('speech_prepare', { language: LANGUAGE }, new AbortController().signal)) void _;
    return true;
  } catch {
    return false;
  }
}

export const appListener: Listener = {
  receiver: { local: true },
  async listen({ signal, done, onPartial, onLevel }) {
    let heard = '';
    const own = new AbortController();
    const stop = () => own.abort();
    signal.addEventListener('abort', stop, { once: true });
    // What was understood so far is the answer.
    done.addEventListener('abort', stop, { once: true });
    try {
      for await (const piece of call('speech_listen', { language: LANGUAGE }, own.signal)) {
        const { partial, level, heard: final } = piece as Heard;
        if (level !== undefined) onLevel(level);
        if (partial !== undefined || final !== undefined) onPartial((heard = final ?? partial ?? ''));
      }
    } finally {
      signal.removeEventListener('abort', stop);
      done.removeEventListener('abort', stop);
    }
    return signal.aborted ? '' : heard.trim();
  },
};

export const appSpeaker: Speaker = {
  receiver: { local: true },
  async speak(text, signal) {
    for await (const _ of call('speech_speak', { language: LANGUAGE, text }, signal)) void _;
  },
};
