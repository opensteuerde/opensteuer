import { vi } from 'vitest';
import type { ListenOptions, Voice } from './provider';

/** A voice that says and hears what the test decides, and notes when both happen at once. */
export function fakeVoice() {
  const said: string[] = [];
  let speaking = 0;
  let ear: { options: ListenOptions; resolve: (text: string) => void; reject: (error: Error) => void } | null = null;
  let mouth: (() => void) | null = null;
  const state = { overlap: false, ends: 0 };
  const voice: Voice = {
    speaker: {
      receiver: { local: true },
      speak: (text, signal) =>
        new Promise((resolve) => {
          said.push(text);
          if (ear) state.overlap = true;
          speaking++;
          mouth = () => {
            speaking--;
            mouth = null;
            resolve();
          };
          signal.addEventListener('abort', () => mouth?.(), { once: true });
        }),
    },
    listener: {
      receiver: { local: true },
      listen: (options) =>
        new Promise((resolve, reject) => {
          if (speaking > 0) state.overlap = true;
          const end = <T>(settle: (value: T) => void) => (value: T) => {
            ear = null;
            settle(value);
          };
          ear = { options, resolve: end(resolve), reject: end(reject) };
          options.signal.addEventListener('abort', () => ear?.resolve(''), { once: true });
          options.done.addEventListener('abort', () => (state.ends += 1), { once: true });
        }),
    },
  };
  const settle = () => vi.advanceTimersByTimeAsync(500);
  return {
    voice,
    said,
    state,
    isListening: () => ear !== null,
    /** Lets it finish its sentence. */
    async finish() {
      mouth?.();
      await settle();
    },
    async hear(text: string) {
      if (!ear) throw new Error('It is not listening.');
      ear.resolve(text);
      await settle();
    },
    /** The recogniser is not sure of what it heard. */
    async unsure(text: string) {
      ear?.options.onDoubt?.();
      ear?.resolve(text);
      await settle();
    },
    async fail(error: Error) {
      ear?.reject(error);
      await settle();
    },
  };
}
