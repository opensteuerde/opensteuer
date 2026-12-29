// Listening and speaking through the program, which asks the service the person chose (assist/speech.py). In the browser
// edition the program is on the device, and its request goes straight from the page to the service.

import { request } from '../transport';
import { insideApp } from './app';
import { record } from './recorder';
import { REFUSALS, VoiceError, type Listener, type Receiver, type Role, type Speaker, type SpeechStatus, type State } from './provider';

export class SpeechError extends Error {}

async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await request(`/assistant/speech${path}`, { method, ...(body !== undefined && { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) });
  const answer = (await response.json().catch(() => ({}))) as T & { detail?: unknown };
  if (!response.ok) throw new SpeechError(typeof answer.detail === 'string' ? answer.detail : 'failed');
  return answer;
}

export const fetchSpeech = () => call<SpeechStatus>('');
export interface Entered {
  key?: string;
  url?: string;
  voice?: string;
  listen: boolean;
  speak: boolean;
  agreed: boolean;
}
/** Stores it after a check that costs nothing. */
export const chooseSpeech = (id: string, body: Entered) => call<SpeechStatus>(`/${id}`, 'PUT', body);
export const forgetSpeech = (id: string) => call<SpeechStatus>(`/${id}`, 'DELETE');
/** What needs the second yes before it leaves the device. */
export const fetchPrivate = (year: number) => call<{ questions: string[]; topics: string[] }>(`/private/${year}`);

export function serverState(status: SpeechStatus | null, id: string): Record<Role, State> {
  const known = status?.providers[id];
  // The app says when it asks for the microphone that nothing said aloud leaves the device.
  const state = (stored?: boolean): State => (!status?.offered || insideApp() ? 'none' : stored ? 'ready' : 'setup');
  return { listen: state(known?.listens), speak: state(known?.speaks) };
}

/** The reason, where the person can do something about it. */
async function lost(response: Response | null): Promise<VoiceError> {
  const { detail } = ((await response?.json().catch(() => null)) ?? {}) as { detail?: unknown };
  return new VoiceError(REFUSALS.find((code) => code === detail) ?? 'network');
}

export const serverListener = (id: string, receiver: Receiver): Listener => ({
  receiver,
  async listen({ signal, done, onLevel }) {
    const sound = await record({ signal, done, onLevel });
    if (!sound || signal.aborted) return '';
    const response = await request(`/assistant/speech/${id}/listen`, { method: 'POST', headers: { 'Content-Type': sound.type }, body: sound, signal }).catch(() => null);
    if (signal.aborted) return '';
    if (!response?.ok) throw await lost(response);
    return ((await response.json()) as { text: string }).text;
  },
});

export const serverSpeaker = (id: string, receiver: Receiver): Speaker => {
  // One element for all sentences: a tap unlocks it once.
  const player = new Audio();
  return {
    receiver,
    prime() {
      player.muted = true;
      void player.play().catch(() => undefined);
      player.muted = false;
    },
    async speak(text, signal) {
      const response = await request(`/assistant/speech/${id}/speak`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }), signal }).catch(() => null);
      if (signal.aborted) return;
      if (!response?.ok) throw await lost(response);
      const address = URL.createObjectURL(await response.blob());
      try {
        await new Promise<void>((resolve, reject) => {
          const stop = () => {
            player.pause();
            resolve();
          };
          if (signal.aborted) return resolve();
          signal.addEventListener('abort', stop, { once: true });
          player.onended = () => resolve();
          player.onerror = () => reject(new VoiceError('failed'));
          player.src = address;
          player.play().catch(() => (signal.aborted ? resolve() : reject(new VoiceError('failed'))));
        });
      } finally {
        URL.revokeObjectURL(address);
      }
    },
  };
};
