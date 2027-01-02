// Loads the files of the build from the own origin and keeps them for the next time. Workers use it, and the page to see what is
// there already.

import { RUNTIME } from './build';
import { inApp } from './native';

const ORIGIN = new URL(import.meta.env.BASE_URL, self.location.origin).href;
export const FOLDER = `${ORIGIN}${RUNTIME.folder}/`;
/** What reads the text in photos. Its name stays when the program changes, so it is loaded once and not with every version. */
export const READING_FOLDER = `${ORIGIN}${RUNTIME.reading.folder}/`;
const CACHE = 'opensteuer-python';
const READING = RUNTIME.reading;

export class DownloadFailed extends Error {}

type Bytes = Uint8Array<ArrayBuffer>;

/** The app brings the files with it, so there is nothing to keep. */
const cache = () => (inApp ? Promise.resolve(undefined) : caches.open(CACHE).catch(() => undefined));
const network = self.fetch.bind(self);

/** Told for every piece; `fresh` if it came over the network and not from this device. */
type OnBytes = (bytes: number, fresh: boolean) => void;

const unpackedSize = (name: string) => RUNTIME.unpacked[name] ?? READING.unpacked[name];
/** The name of a file on the server, and its address there. */
const packed = (name: string) => (unpackedSize(name) === undefined ? name : `${name}.gz`);
const addressOf = (file: string) => (file in READING.files ? READING_FOLDER : FOLDER) + file;

export const room = (name: string): Bytes => new Uint8Array(unpackedSize(name) ?? RUNTIME.files[name] ?? READING.files[name] ?? 0);

let keeping: Promise<unknown> = Promise.resolve();
/** Done when every file loaded so far lies on the device, as far as there is room. */
export const kept = () => keeping;

/** A phone changes its network now and then; a download that breaks off for that begins again by itself. */
const PAUSES = [500, 2000, 5000];
/** A connection that is half gone neither delivers nor breaks off. After this long without a byte it counts as broken. */
const SILENCE_MS = 30_000;

export async function file(name: string, onBytes: OnBytes = () => undefined, bytes = room(name)): Promise<Bytes> {
  for (let again = 0; ; again++) {
    let counted = 0;
    let fresh = false;
    try {
      return await attempt(
        name,
        (piece, over) => {
          counted += piece;
          fresh ||= over;
          onBytes(piece, over);
        },
        bytes,
      );
    } catch (error) {
      if (again === PAUSES.length) throw error;
      onBytes(-counted, fresh);
      await new Promise((resolve) => setTimeout(resolve, PAUSES[again]));
    }
  }
}

/** One file of the build, from the device or from the server, unpacked while it arrives if the build packed it. */
async function attempt(name: string, onBytes: OnBytes, bytes: Bytes): Promise<Bytes> {
  const kind = packed(name);
  const url = addressOf(kind);
  const store = await cache();
  const known = await store?.match(url);
  const arrived: Bytes[] = [];
  let at = 0;
  const silent = new AbortController();
  let silence: ReturnType<typeof setTimeout> | undefined;
  const listen = () => {
    clearTimeout(silence);
    silence = setTimeout(() => silent.abort(), SILENCE_MS);
  };
  try {
    if (!known) listen();
    const answer = known ?? (await network(url, { signal: silent.signal }));
    if (!answer.ok || !answer.body) throw new Error(String(answer.status));
    const counted = (answer.body as ReadableStream<Bytes>).pipeThrough(
      new TransformStream<Bytes, Bytes>({
        transform(piece, next) {
          if (!known) listen();
          if (store && !known) arrived.push(piece);
          onBytes(piece.length, !known && !inApp);
          next.enqueue(piece);
        },
      }),
    );
    const content = kind === name ? counted : counted.pipeThrough(new DecompressionStream('gzip'));
    for (const reader = content.getReader(); ; ) {
      const { done, value } = await reader.read();
      if (done) break;
      bytes.set(value, at);
      at += value.length;
    }
    if (at !== bytes.length) throw new Error('incomplete');
  } catch (error) {
    // Also when the kept file is damaged: the next try gets a new one.
    await store?.delete(url);
    throw new DownloadFailed(`${kind}: ${String(error)}`);
  } finally {
    clearTimeout(silence);
  }
  // Not waited for. Without room for it the program still runs, it only has to be loaded again next time.
  if (!known) keeping = Promise.all([keeping, store?.put(url, new Response(new Blob(arrived))).catch(() => undefined)]);
  return bytes;
}

/** Bytes that would have to come over the network to have these files. */
export async function missing(names: string[]): Promise<number> {
  const store = await cache();
  const found = await Promise.all(names.map(async (name) => ((await store?.match(addressOf(packed(name)))) ? 0 : (READING.files[packed(name)] ?? RUNTIME.files[packed(name)] ?? 0))));
  return found.reduce((sum, bytes) => sum + bytes, 0);
}

/** Of former versions of the program. */
export async function dropOldFiles(): Promise<void> {
  const store = await cache();
  for (const { url } of (await store?.keys()) ?? []) if (!url.startsWith(FOLDER) && !url.startsWith(READING_FOLDER)) await store?.delete(url);
}
