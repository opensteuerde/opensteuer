// Photos and scans of a certificate: the app or, in a browser, a worker (pictures.ts) reads the words on the device, Python checks
// them as it checks those of every other certificate (`POST /documents/wage-certificate/words`). The picture itself never gets to
// the program with the data.

import { native, NativeError, withHeader } from './native';
import type { Answer } from './protocol';

type Bytes = Uint8Array<ArrayBuffer>;

/** What the camera hands over instead of a picture: the words the app has read already. */
export const WORDS = 'application/vnd.opensteuer.words+json';
export const PICTURES = ['image/jpeg', 'image/png', 'image/heic', 'image/heif'];

/** Why there are no words; the text is a code of the API. */
export class NoWords extends Error {}

/** The words of a picture or a scanned PDF as JSON; a NativeError says why there are none. */
export const wordsOf = (type: string, file: Bytes) => native.ask('ocr', withHeader({ type }, file));

/** Opens the camera; null if the person closes it without a photo. */
export async function scan(): Promise<File | null> {
  const words = await native.ask('scan', new Uint8Array());
  return words.length === 0 ? null : new File([words], 'scan.json', { type: WORDS });
}

const refusal = (detail: string): Answer => ({ status: 422, headers: [['content-type', 'application/json']], body: new TextEncoder().encode(JSON.stringify({ detail })) });

const isNoPhotos = (answer: Answer) => answer.status === 422 && new TextDecoder().decode(answer.body).includes('"no_photos"');

/** Answers `POST /documents/wage-certificate`. `aside` opens a PDF apart from the data, `check` asks the program about words,
    `read` finds them. */
export async function readCertificate(type: string, file: Bytes, aside: () => Promise<Answer>, check: (words: Bytes) => Promise<Answer>, read = wordsOf): Promise<Answer> {
  if (type === WORDS) return check(file);
  if (!PICTURES.includes(type)) {
    const answer = await aside();
    if (!isNoPhotos(answer)) return answer;
  }
  let words: Bytes;
  try {
    words = await read(type, file);
  } catch (error) {
    if (error instanceof NativeError || error instanceof NoWords) return refusal(error.message);
    throw error;
  }
  return check(words);
}
