// The page's side of the browser edition: starts the worker, passes on the requests of the app and knows how the start and
// the backup stand.

import { useSyncExternalStore } from 'react';
import { answerFromDevice } from './device-model';
import { includedOf, NOTHING } from './host';
import { inApp, native } from './native';
import { readCertificate, wordsOf } from './photos';
import { wordsInBrowser } from './pictures';
import { APP, DOCUMENTS, type Answer, type Asked, type FromWorker, type Progress, type StartProblem, type ToWorker } from './protocol';
import { CHANNEL, clear, contentOf, keepIn, locked, read, write, type LastBackup } from './vault';
import { nativeStorage } from './vault-native';
import readerUrl from './reader?worker&url';
import workerUrl from './worker?worker&url';

/** Longer than any document needs on a slow phone. */
const DOCUMENT_MS = 120_000;
/** A photo of a phone has far more to look at than a PDF with text. */
const PICTURE_MS = 240_000;

export interface DeviceState {
  progress: Progress;
  ready: boolean;
  problem: StartProblem | null;
  /** Nothing was ever kept here, not even the answer to the disclaimer. */
  empty: boolean;
  /** Of what a backup would hold; null while that is nothing. */
  revision: string | null;
  /** Something is to be stored before the program is there. */
  early: boolean;
  backup: LastBackup | null;
  /** Whether the browser promised not to throw the data away when it needs room. */
  persistent: boolean | null;
}

let state: DeviceState = { progress: { step: 'load', part: 0 }, ready: false, problem: null, empty: false, revision: null, early: false, backup: null, persistent: null };
const listeners = new Set<() => void>();

function change(next: Partial<DeviceState>) {
  state = { ...state, ...next };
  listeners.forEach((listener) => listener());
}

export const useDevice = () =>
  useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => state,
  );

/** Through a blob, because only such a worker is bound to the rules of the page (`connect-src 'self'` in vite.config.ts). */
function newWorker(name: string, address = workerUrl): Worker {
  const source = URL.createObjectURL(new Blob([`import ${JSON.stringify(new URL(address, location.href).href)};`], { type: 'text/javascript' }));
  const worker = new Worker(source, { type: 'module', name: inApp ? name + APP : name });
  setTimeout(() => URL.revokeObjectURL(source), 60_000);
  return worker;
}

/** The other tabs. One object for both directions: a second one in this tab would hear its own message. */
const others = new BroadcastChannel(CHANNEL);

let worker: Worker | undefined;
let last = 0;
interface Waiting {
  done(answer: Answer): void;
  onPiece?(part: Extract<FromWorker, { is: 'piece' }>): void;
}
const waiting = new Map<number, Waiting>();

const failure = (status: number, detail: string): Answer => ({ status, headers: [], body: new TextEncoder().encode(JSON.stringify({ detail })) });

/** For one request to a language model or speech service: a frame with a policy of its own (sender.ts), which removes itself afterwards. */
function openSender(port: MessagePort) {
  const frame = document.createElement('iframe');
  frame.hidden = true;
  frame.dataset.sender = '';
  frame.src = `${import.meta.env.BASE_URL}sender.html`;
  frame.onload = () => frame.contentWindow?.postMessage(null, location.origin, [port]);
  document.body.append(frame);
}

function onMessage({ data, ports }: MessageEvent<FromWorker>) {
  if (data.is === 'progress') change({ progress: data.progress });
  else if (data.is === 'ready') change({ ready: true, problem: null, revision: data.content });
  else if (data.is === 'send') (data.device ? answerFromDevice : openSender)(ports[0]!);
  else if (data.is === 'vault') {
    const [port] = ports;
    native.ask('vault', data.request).then(
      (found) => port!.postMessage(found, [found.buffer]),
      () => port!.postMessage(null),
    );
  } else if (data.is === 'piece') waiting.get(data.id)?.onPiece?.(data);
  else if (data.is === 'failed') {
    console.error(data.detail);
    change({ problem: data.problem });
  } else if (data.is === 'outdated') location.reload();
  else if (data.is === 'dead') {
    console.error(data.detail);
    // What was asked may have been the reason, so it is not tried again; the kept data are untouched.
    for (const [id, { done }] of waiting) {
      waiting.delete(id);
      done(failure(500, 'broken'));
    }
    worker?.terminate();
    document.querySelectorAll('iframe[data-sender]').forEach((frame) => frame.remove());
    startWorker();
  } else {
    if (data.content !== state.revision) {
      change({ revision: data.content });
      void askForStorage();
    }
    waiting.get(data.id)?.done(data.answer);
    waiting.delete(data.id);
  }
}

/** What the worker knows of the services the host includes. */
let told = NOTHING;

/** Before every request to the assistant; the host itself is asked only once. */
async function tellOffer() {
  const included = await includedOf();
  if (included === told) return;
  told = included;
  worker?.postMessage({ do: 'offer', origin: location.origin, included } satisfies ToWorker);
}

function startWorker() {
  told = NOTHING;
  worker = newWorker('data');
  worker.onmessage = onMessage;
  worker.onerror = (event) => {
    console.error(event.message);
    change({ problem: 'start' });
  };
}

/** Whoever aborts it ends a request to a service as well. */
function ask(asked: Asked, signal?: AbortSignal | null): Promise<Answer> {
  return new Promise((done, reject) => {
    const message = { ...asked, id: ++last };
    waiting.set(message.id, { done });
    const cancel = () => {
      if (!waiting.delete(message.id)) return;
      worker?.postMessage({ do: 'cancel', id: message.id } satisfies ToWorker);
      reject(new DOMException('Aborted', 'AbortError'));
    };
    signal?.addEventListener('abort', cancel, { once: true });
    worker?.postMessage(message);
  });
}

/** An answer that arrives while it is written. Whoever aborts it ends the request to the model as well. */
function askStreaming(asked: Asked, signal: AbortSignal | null | undefined): Promise<Response> {
  return new Promise((resolve, reject) => {
    const id = ++last;
    let body: ReadableStreamDefaultController<Uint8Array> | undefined;
    let status = 0;
    const cancel = () => {
      if (!waiting.delete(id)) return;
      worker?.postMessage({ do: 'cancel', id } satisfies ToWorker);
      const reason = new DOMException('Aborted', 'AbortError');
      body?.error(reason);
      reject(reason);
    };
    waiting.set(id, {
      onPiece(part) {
        if (!body) {
          status = part.status;
          resolve(new Response(new ReadableStream({ start: (controller) => void (body = controller), cancel }), { status, headers: part.headers }));
        }
        body!.enqueue(part.piece);
      },
      done(answer) {
        if (!body) resolve(new Response(answer.body, answer));
        else if (answer.status === status) body.close();
        else body.error(new Error('broken'));
      },
    });
    signal?.addEventListener('abort', cancel, { once: true });
    worker?.postMessage({ ...asked, id } satisfies ToWorker);
  });
}

/** One untrusted file: a worker without any data opens it and is ended afterwards, whatever happens. */
function askAside(asked: Asked, limit = DOCUMENT_MS): Promise<Answer> {
  const aside = newWorker(DOCUMENTS);
  return new Promise<Answer>((done) => {
    const timer = setTimeout(() => done(failure(422, 'too_slow')), limit);
    aside.onerror = () => done(failure(500, 'broken'));
    aside.onmessage = ({ data }: MessageEvent<FromWorker>) => {
      if (data.is === 'answer') done(data.answer);
      if (data.is === 'failed' || data.is === 'dead') done(failure(data.is === 'failed' && data.problem === 'download' ? 503 : 500, 'broken'));
      if (data.is === 'answer' || data.is === 'failed' || data.is === 'dead') clearTimeout(timer);
    };
    aside.postMessage({ ...asked, id: 1 });
  }).finally(() => aside.terminate());
}

async function bytesOf(body: BodyInit | null | undefined): Promise<Uint8Array<ArrayBuffer>> {
  return new Uint8Array(await new Response(body).arrayBuffer());
}

/** The PDF of a bank belongs to a case: opened without the data, then read with them. */
const BANK_PDF = /^\/assessments\/\d+\/bank-certificates\/read\?/;

async function answerTo(asked: Extract<Asked, { do: 'request' }>, signal?: AbortSignal | null): Promise<Answer> {
  if (asked.path.startsWith('/documents/wage-certificate?')) {
    const path = asked.path.replace('?', '/words?');
    const read = inApp ? wordsOf : (type: string, file: Uint8Array<ArrayBuffer>) => wordsInBrowser(type, file, () => newWorker('reader', readerUrl), (kind, data) => askAside({ do: 'open', kind, data }, PICTURE_MS));
    return readCertificate(asked.type, asked.body, () => askAside(asked), (body) => ask({ ...asked, path, type: 'application/json', body }), read);
  }
  if (asked.path.startsWith('/documents/')) return askAside(asked);
  if (!BANK_PDF.test(asked.path)) return ask(asked, signal);
  const opened = await askAside({ do: 'open', kind: 'long_pdf', data: asked.body });
  return opened.status === 200 ? ask({ ...asked, opened: opened.body }) : opened;
}

export async function deviceRequest(path: string, init?: RequestInit): Promise<Response> {
  const type = new Headers(init?.headers).get('Content-Type') ?? '';
  const asked = { do: 'request' as const, method: init?.method ?? 'GET', path, type, body: await bytesOf(init?.body) };
  if (!inApp && path.startsWith('/assistant')) await tellOffer();
  // Stopped before it was sent: an aborted signal would not say so again.
  init?.signal?.throwIfAborted();
  if (path === '/assistant/stream') return askStreaming(asked, init?.signal);
  const early = !state.ready && asked.method !== 'GET';
  if (early) change({ early });
  const { status, headers, body } = await answerTo(asked, init?.signal);
  if (asked.method !== 'GET') change({ empty: false, early: false });
  return new Response(status === 204 ? null : body, { status, headers });
}

async function askForStorage() {
  if (inApp || state.persistent || !navigator.storage?.persist) return;
  change({ persistent: (await navigator.storage.persisted()) || (await navigator.storage.persist()) });
}

/** Reads what is on the device and starts the program behind the page. */
export async function startDevice(): Promise<void> {
  if (inApp) keepIn(nativeStorage((request) => native.ask('vault', request)));
  const known = await Promise.all([read('state'), read('backup')]).catch(() => undefined);
  if (known) change({ empty: !known[0], revision: contentOf(known[0]), backup: known[1] ?? null });
  if (!inApp && navigator.storage?.persisted) change({ persistent: await navigator.storage.persisted() });
  others.onmessage = () => location.reload();
  startWorker();
}

/** All data as one file content; it counts as the last backup only after `backedUp`. */
export async function takeBackup(): Promise<Uint8Array<ArrayBuffer>> {
  const answer = await ask({ do: 'backup' });
  if (answer.status !== 200) throw new Error('backup');
  return answer.body;
}

export async function backedUp(): Promise<void> {
  if (state.revision === null) return;
  const backup = { at: new Date().toISOString(), revision: state.revision };
  await write('backup', backup);
  change({ backup });
}

/** Replaces everything. Returns the reason if the content was refused; then nothing has changed. */
export async function restoreBackup(packed: Uint8Array<ArrayBuffer>): Promise<string | null> {
  const answer = await ask({ do: 'restore', packed });
  if (answer.status !== 204) return ((JSON.parse(new TextDecoder().decode(answer.body)) as { detail: string }).detail);
  await backedUp();
  sessionStorage.clear();
  others.postMessage(null);
  return null;
}

/** Deletes every answer on this device. The program itself stays loaded. */
export async function eraseDevice(): Promise<void> {
  worker?.terminate();
  await locked(() => clear());
  sessionStorage.clear();
  localStorage.clear();
  others.postMessage(null);
  location.replace(import.meta.env.BASE_URL);
}
