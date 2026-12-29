// The way from the page to the app around it (native/, docs/app/e6-native-app.md). In a browser there is no app: `inApp` is false
// and nothing here is used. Everything goes through one message handler of the web view, which answers only the page itself.
// A feature gets bytes and answers with pieces of bytes, one for each `next`; so an answer can be long, slow or cancelled.

import { APP } from './protocol';

type Bytes = Uint8Array<ArrayBuffer>;

/** From the page to the app. Bytes travel as base64, because messages of a web view hold text only. */
type ToApp = { do: 'start'; id: string; feature: string; request: string } | { do: 'next' | 'cancel'; id: string };
/** The next piece, or null at the end; a word says why there is none. */
type FromApp = { piece: string | null } | { error: string };

interface Handler {
  postMessage(message: ToApp): Promise<FromApp>;
}

const handler = (globalThis as { webkit?: { messageHandlers?: Record<string, Handler | undefined> } }).webkit?.messageHandlers?.opensteuer;

/** Whether this page or worker runs inside the app. A worker cannot ask the app; it knows from its name. */
export const inApp = handler !== undefined || (typeof document === 'undefined' && String((globalThis as { name?: string }).name).endsWith(APP));

/** Why the app did not do something; the text is a stable code. */
export class NativeError extends Error {}

const CHUNK = 0x8000;

export function toBase64(bytes: Uint8Array): string {
  let text = '';
  for (let at = 0; at < bytes.length; at += CHUNK) text += String.fromCharCode(...bytes.subarray(at, at + CHUNK));
  return btoa(text);
}

export function fromBase64(text: string): Bytes {
  const binary = atob(text);
  const bytes = new Uint8Array(binary.length);
  for (let at = 0; at < binary.length; at++) bytes[at] = binary.charCodeAt(at);
  return bytes;
}

async function* call(feature: string, request: Bytes, signal?: AbortSignal): AsyncGenerator<Bytes, void> {
  if (!handler) throw new NativeError('no_app');
  const id = crypto.randomUUID();
  const cancel = () => void handler.postMessage({ do: 'cancel', id });
  let over = false;
  const say = async (message: ToApp) => {
    const answer = await handler.postMessage(message);
    signal?.throwIfAborted();
    if ('error' in answer) {
      over = true;
      throw new NativeError(answer.error);
    }
    return answer.piece;
  };
  signal?.throwIfAborted();
  signal?.addEventListener('abort', cancel, { once: true });
  try {
    for (let piece = await say({ do: 'start', id, feature, request: toBase64(request) }); piece !== null; piece = await say({ do: 'next', id })) yield fromBase64(piece);
    over = true;
  } finally {
    signal?.removeEventListener('abort', cancel);
    // Whoever stops listening ends the work in the app as well.
    if (!over) cancel();
  }
}

/** The whole answer of a feature that says everything at once. */
async function ask(feature: string, request: Bytes, signal?: AbortSignal): Promise<Bytes> {
  let answer: Bytes = new Uint8Array();
  for await (const piece of call(feature, request, signal)) answer = piece;
  return answer;
}

export interface Available {
  /** Reads text in photos and scans. */
  ocr: boolean;
  /** The language model of the device. */
  model: 'ready' | 'off' | 'loading' | 'none';
  /** Understands and speaks German on the device; `speechPack`: once a language pack is loaded (voice/app.ts). */
  speech: boolean;
  speechPack?: boolean;
  /** A camera that finds the sheet of paper by itself. */
  scan?: boolean;
}

const NOTHING: Available = { ocr: false, model: 'none', speech: false, scan: false };

export const native = {
  /** What the first screen has to know: photos and the camera. Speech and the model are asked later, because the system may take long
   * to say (native/App/Features/Available.swift). Everything is off without the app. */
  async available(): Promise<Available> {
    if (!handler) return NOTHING;
    return { ...NOTHING, ...(JSON.parse(new TextDecoder().decode(await ask('available', new TextEncoder().encode('start')))) as Partial<Available>) };
  },
  call,
  ask,
};

/** A request of one line that says what to do, and the bytes it is about. */
export function withHeader(header: object, content: Uint8Array = new Uint8Array()): Bytes {
  const line = new TextEncoder().encode(`${JSON.stringify(header)}\n`);
  const whole = new Uint8Array(line.length + content.length);
  whole.set(line);
  whole.set(content, line.length);
  return whole;
}
