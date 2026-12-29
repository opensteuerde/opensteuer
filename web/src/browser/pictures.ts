// Photos and scans of a certificate in a browser, without the app. Python prepares the picture as on a server (document_worker.py)
// in a worker without data, a second worker (reader.ts) reads it twice, and the words go to the same checks as those of the
// app (photos.ts). What this needs is loaded at the first picture and kept.

import { useSyncExternalStore } from 'react';
import { RUNTIME } from './build';
import { missing } from './files';
import { NoWords } from './photos';
import type { Answer } from './protocol';
import { READER_FILES, type FromReader, type ToReader } from './reader-protocol';
import { MODES, picturesOf, readingsOf, type FoundWord } from './reading';

type Bytes = Uint8Array<ArrayBuffer>;

/** Without any progress for so long it is given up. How long a whole page takes says nothing: a slow phone needs minutes. */
const SILENT_MS = 240_000;
export interface PictureState {
  /** Bytes still to be loaded before a picture can be read; null while nobody knows. */
  missing: number | null;
  /** From 0 to 1 while a picture is read; `load` counts bytes. */
  busy: { step: 'load' | 'read'; part: number } | null;
}

let state: PictureState = { missing: null, busy: null };
const listeners = new Set<() => void>();
function change(next: Partial<PictureState>) {
  state = { ...state, ...next };
  listeners.forEach((listener) => listener());
}

const look = () => missing(READER_FILES).then((bytes) => change({ missing: bytes }));

export const usePictures = () =>
  useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      if (state.missing === null) void look();
      return () => listeners.delete(listener);
    },
    () => state,
  );

/** The words of a picture or a scanned PDF as JSON; a NoWords says why there are none. */
export async function wordsInBrowser(type: string, file: Bytes, start: () => Worker, open: (kind: string, data: Bytes) => Promise<Answer>): Promise<Bytes> {
  const worker = start();
  let onProgress: (message: FromReader) => void = () => undefined;
  const ask = (message: ToReader, transfer: Transferable[] = []) =>
    new Promise<FromReader>((resolve, reject) => {
      worker.onerror = (event) => reject(new Error(event.message));
      worker.onmessage = ({ data }: MessageEvent<FromReader>) => {
        if (data.is === 'loading' || data.is === 'reading') return onProgress(data);
        if (data.is !== 'failed') return resolve(data);
        console.error(data.detail);
        reject(data.reason === 'broken' ? new Error(data.detail) : new NoWords(data.reason));
      };
      worker.postMessage(message, transfer);
    });
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    let bytes = 0;
    const all = Object.entries(RUNTIME.reading.files).reduce((sum, [name, size]) => (READER_FILES.includes(name.replace(/\.gz$/, '')) ? sum + size : sum), 0);
    change({ busy: { step: 'load', part: 0 } });
    onProgress = (message) => message.is === 'loading' && change({ busy: { step: 'load', part: (bytes += message.bytes) / all } });
    await ask({ do: 'load' });
    change({ missing: 0, busy: { step: 'read', part: 0 } });
    let giveUp: () => void;
    const late = new Promise<never>((_, reject) => (giveUp = () => reject(new NoWords('too_slow'))));
    const alive = () => {
      clearTimeout(timer);
      timer = setTimeout(giveUp, SILENT_MS);
    };
    const read = async () => {
      const opened = await open(type === 'application/pdf' ? 'pdf' : 'image', file);
      if (opened.status !== 200) throw new NoWords((JSON.parse(new TextDecoder().decode(opened.body)) as { detail: string }).detail);
      const pictures = picturesOf(opened.body);
      if (typeof pictures === 'string') throw new NoWords(pictures);
      const found: FoundWord[][] = [];
      // One after the other: a phone has no memory for two at once. Preparing them counts as one more step.
      const show = (percent: number) => {
        alive();
        change({ busy: { step: 'read', part: (1 + found.length + percent / 100) / (1 + pictures.length) } });
      };
      onProgress = (message) => message.is === 'reading' && show(message.percent);
      for (const [index, picture] of pictures.entries()) {
        show(0);
        const answer = await ask({ do: 'read', picture, mode: MODES[index % 2]! }, [picture.pixels.buffer]);
        if (answer.is === 'words') found.push(answer.words);
      }
      return readingsOf(pictures, found);
    };
    const readings = await Promise.race([read(), late]);
    if (readings.some((words) => words.length === 0)) throw new NoWords('no_text');
    return new TextEncoder().encode(JSON.stringify({ readings }));
  } finally {
    clearTimeout(timer);
    worker.terminate();
    change({ busy: null });
    void look();
  }
}
