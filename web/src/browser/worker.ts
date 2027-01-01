// The worker behind the browser edition: answers the requests of the page with the Python program and keeps the data after
// every change, before the page gets its answer. All tabs share one lock and one record; a tab whose data are older reads
// them again first, so that none overwrites the other. An answer that waits for a language model does not hold the lock: what it
// had to change is kept by then, and the person goes on filling in meanwhile.

import { Link } from './link';
import { DOCUMENTS, type Answer, type Asked, type FromWorker, type ToWorker } from './protocol';
import { inApp } from './native';
import { DownloadFailed, missing } from './files';
import { startPython, type Python } from './runtime';
import { contentOf, keepIn, locked, read, write } from './vault';
import { nativeStorage } from './vault-native';

declare const __BUILD__: string;

const say = (message: FromWorker, transfer: Transferable[] = []) => self.postMessage(message, { transfer });
/** A worker of its own for one untrusted file; it knows no data and keeps none. */
const forDocuments = self.name.startsWith(DOCUMENTS);

// Only the page can ask the app.
if (inApp) {
  keepIn(
    nativeStorage(
      (request) =>
        new Promise((resolve, reject) => {
          const { port1, port2 } = new MessageChannel();
          port1.onmessage = ({ data }: MessageEvent<Uint8Array<ArrayBuffer> | null>) => (data ? resolve(data) : reject(new Error('vault')));
          say({ is: 'vault', request }, [port2, request.buffer]);
        }),
    ),
  );
}

/** The one answer the page wants while it is written. */
const STREAM = '/assistant/stream';

let python: Python;
/** Of the data Python has; undefined until it was given the first ones. */
let revision: string | null | undefined;
let content: string | null = null;
let ready = false;

/** The state the device keeps counts, not the one in memory. */
async function catchUp(): Promise<boolean> {
  const kept = await read('state');
  if ((kept?.revision ?? null) === revision) return true;
  if (kept && revision && kept.build !== __BUILD__) return false;
  python.device.load(kept?.database ?? null, kept?.rules ?? null);
  revision = kept?.revision ?? null;
  content = contentOf(kept);
  return true;
}

async function keep(): Promise<void> {
  const changed = python.device.state();
  if (!changed) return;
  const [database, rules] = changed.toJs();
  changed.destroy();
  const next = crypto.randomUUID();
  const nextContent = python.device.backup_differs ? next : content;
  try {
    await write('state', { revision: next, content: nextContent, build: __BUILD__, database, rules: rules ?? null });
    revision = next;
    content = nextContent;
  } catch (error) {
    // What could not be kept must not look as if it was: back to the last kept state.
    revision = 'lost';
    throw error;
  }
}

const problem = (status: number, detail: string): Answer => ({
  status,
  headers: [['content-type', 'application/json']],
  body: new TextEncoder().encode(JSON.stringify({ detail })),
});

async function answer(asked: Asked, link: Link | null): Promise<Answer> {
  if (asked.do === 'backup') {
    const packed = python.device.backup();
    const body = packed.toJs();
    packed.destroy();
    return { status: 200, headers: [], body };
  }
  if (asked.do === 'restore') {
    try {
      python.device.load_backup(asked.packed);
    } catch (error) {
      const code = /BackupRefused: (\w+)/.exec(String(error))?.[1];
      if (!code) throw error;
      return problem(422, code);
    }
    return { status: 204, headers: [], body: new Uint8Array() };
  }
  // Only a PDF or a calendar needs the first, only a picture and a PDF without text the second.
  if (forDocuments && !(asked.do === 'open' && asked.kind === 'image')) await python.add('documents');
  if (asked.do === 'open' && asked.kind !== 'long_pdf') await python.add('pictures');
  if (asked.do === 'open') {
    const opened = python.device.open_document(asked.kind, asked.data);
    const body = opened.toJs();
    opened.destroy();
    return { status: 200, headers: [], body };
  }
  if (asked.path.includes('/filing.pdf')) await python.add('pdf');
  const result = await python.device.ask(asked.method, asked.path, asked.type, asked.body, asked.opened ?? null, link);
  const [status, headers, body] = result.toJs();
  result.destroy();
  return { status, headers, body };
}

/** The texts of the law come with the first question that needs them. The assistant answers without them too. */
async function addLaw(asked: Asked): Promise<void> {
  if (asked.do !== 'request') return;
  if (asked.path.startsWith('/law/')) return python.add('law');
  if (asked.method !== 'POST' || !asked.path.startsWith('/assistant/')) return;
  if (!inApp && !navigator.onLine && (await missing(['law.zip']))) return;
  await python.add('law').catch((error: unknown) => {
    if (!(error instanceof DownloadFailed)) throw error;
  });
}

type Request = Asked & { id: number };
const links = new Map<number, Link>();

async function handle(message: Request, link: Link | null): Promise<void> {
  if (!link) return finish(message, answer(message, null));
  await addLaw(message);
  const held = await locked(async () => {
    if (!(await catchUp())) return null;
    const result = answer(message, link);
    // A PUT stores what it found out, such as a key a service has accepted, so nobody may change the data before it is done.
    await (message.do === 'request' && message.method === 'PUT' ? result : Promise.race([result, link.waiting]));
    try {
      await keep();
    } catch {
      link.cancel();
      result.catch(() => undefined);
      return { result: Promise.resolve(problem(507, 'not_kept')) };
    }
    return { result };
  });
  if (!held) return say({ is: 'outdated' });
  // Not waited for: the next request may start.
  void finish(message, held.result);
}

async function finish({ id }: Request, result: Promise<Answer>): Promise<void> {
  try {
    const done = await result;
    say({ is: 'answer', id, answer: done, content }, [done.body.buffer]);
  } catch (error) {
    if (error instanceof DownloadFailed) say({ is: 'answer', id, answer: problem(503, 'download'), content });
    else say({ is: 'dead', detail: String(error) });
  } finally {
    links.delete(id);
  }
}

/** Python broke off outside of a request that could report it, so nothing would ever answer. */
function brokenOff(event: ErrorEvent | PromiseRejectionEvent) {
  event.preventDefault();
  const detail = String(event instanceof ErrorEvent ? event.message : event.reason);
  say(ready ? { is: 'dead', detail } : { is: 'failed', problem: 'start', detail });
}
self.addEventListener('error', brokenOff);
self.addEventListener('unhandledrejection', brokenOff);

// Requests may come before Python is there; they wait for their turn.
let queue: Promise<void> = start();
self.onmessage = ({ data }: MessageEvent<ToWorker>) => {
  if (data.do === 'cancel') return links.get(data.id)?.cancel();
  if (data.do === 'offer') {
    queue = queue.then(() => python.device.offer(data.origin, data.included));
    return;
  }
  // A worker for a document gets no way out.
  const link = forDocuments ? null : new Link(data.id, data.do === 'request' && data.path === STREAM, say);
  if (link) links.set(data.id, link);
  queue = queue.then(() => handle(data, link).catch((error: unknown) => finish(data, Promise.reject(error as Error))));
};

async function start(): Promise<void> {
  try {
    python = await startPython((progress) => say({ is: 'progress', progress }));
    if (forDocuments) {
      python.device.load(null, null);
    } else {
      await locked(async () => {
        await catchUp();
        // An older version may have written it: the tables are brought up to date once, not at every start.
        await keep();
      });
    }
    ready = true;
    say({ is: 'ready', content });
  } catch (error) {
    // Only the storage of the browser fails with a DOMException.
    const reason = error instanceof DownloadFailed ? 'download' : error instanceof DOMException ? 'storage' : 'start';
    say({ is: 'failed', problem: reason, detail: String(error) });
    // Nothing that waits may run without the program.
    await new Promise(() => undefined);
  }
}
