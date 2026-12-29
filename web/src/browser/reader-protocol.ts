// What the page and the worker that reads pictures (reader.ts) say to each other.

import type { FoundWord, Picture } from './reading';

export type ToReader =
  | { do: 'load' }
  /** `mode`: page segmentation of Tesseract. */
  | { do: 'read'; picture: Picture; mode: string };

export type FromReader =
  | { is: 'loading'; bytes: number }
  | { is: 'loaded' }
  /** From 0 to 100. */
  | { is: 'reading'; percent: number }
  | { is: 'words'; words: FoundWord[] }
  /** `no_photos`: this browser cannot run it. */
  | { is: 'failed'; reason: 'download' | 'no_photos' | 'broken'; detail: string };

/** Everything that has to be there to read a picture. The first one is for Python, which prepares the picture. */
export const READER_FILES = ['pictures.zip', 'tesseract.mjs', 'tesseract.wasm', 'deu.traineddata'];
