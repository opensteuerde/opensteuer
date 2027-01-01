// Python in this worker: loads the files of the build, starts Pyodide from the picture of its memory (image.ts) and hands out
// the `Device` of opensteuer_app/browser.py (browser/opensteuer_start.py). Everything comes from the own origin and is kept
// for the next start.

import { FIRST, FIRST_BYTES, RUNTIME } from './build';
import { dropOldFiles, file, FOLDER, room } from './files';
import { filesOf, PACKAGES, startPyodide } from './image';
import type { Link } from './link';
import type { Progress } from './protocol';

/** Asked for by Pyodide; the standard library is part of files.bin. */
const NO_LIBRARY = `${FOLDER}no-library`;

type Bytes = Uint8Array<ArrayBuffer>;

interface Proxy<T> {
  toJs(): T;
  destroy(): void;
}

export interface Device {
  /** Before anything else: the picture of the memory comes without files. */
  load(database: Bytes | null, rules: Bytes | null): void;
  state(): Proxy<[Bytes, Bytes | undefined]> | null | undefined;
  /** Of the last `state`: whether a backup would be another one now. */
  readonly backup_differs: boolean;
  backup(): Proxy<Bytes>;
  load_backup(packed: Bytes): void;
  ask(method: string, target: string, type: string, body: Bytes, opened: Bytes | null, link: Link | null): Promise<Proxy<[number, [string, string][], Bytes]>>;
  /** What the host includes, as JSON. */
  offer(origin: string, included: string): void;
  open_document(kind: string, data: Bytes): Proxy<Bytes>;
}

export interface Python {
  device: Device;
  /** Loads a part that not everybody needs. */
  add(part: 'documents' | 'law' | 'pdf' | 'pictures'): Promise<void>;
}

export async function startPython(onProgress: (progress: Progress) => void): Promise<Python> {
  let done = 0;
  let first = false;
  const picture = room('memory.bin');
  const [wasm, files, complete] = FIRST.map((name) =>
    file(
      name,
      (bytes, fresh) => {
        first ||= fresh;
        onProgress({ step: 'load', part: (done += bytes) / FIRST_BYTES, first });
      },
      name === 'memory.bin' ? picture : undefined,
    ),
  ) as [Promise<Bytes>, Promise<Bytes>, Promise<Bytes>];

  const refuse = () => Promise.reject(new TypeError('This edition loads nothing else'));
  // Pyodide asks for its files with `fetch`. It gets the ones loaded above and nothing from anywhere else.
  self.fetch = async (input) => {
    const url = input instanceof Request ? input.url : String(input);
    if (url === `${FOLDER}pyodide.asm.wasm`) return new Response(await wasm, { headers: { 'Content-Type': 'application/wasm' } });
    if (url === NO_LIBRARY) return new Response(new Uint8Array());
    return refuse();
  };
  // The typesetter of the PDF asks for the time zone as a piece of code. The page forbids running text as code, so this one
  // question is answered here and everything else stays forbidden.
  self.eval = (code: string) => {
    if (code === 'Intl.DateTimeFormat().resolvedOptions().timeZone') return Intl.DateTimeFormat().resolvedOptions().timeZone;
    throw new EvalError('This edition runs no text as code');
  };
  const started = startPyodide({ folder: FOLDER, noLibrary: NO_LIBRARY, info: RUNTIME.info, files: files.then(filesOf), memory: { bytes: picture, complete } });
  // All of them, so that a failed download is told as one and not as what Pyodide makes of it.
  const [{ pyodide }] = await Promise.all([started, wasm, files, complete]);
  self.fetch = refuse;
  onProgress({ step: 'start', part: 0.5, first });
  const device = pyodide.runPython('from opensteuer_start import awake; awake()') as Device;
  void dropOldFiles();
  const added = new Set<string>();
  return {
    device,
    async add(part) {
      if (added.has(part)) return;
      pyodide.unpackArchive(await file(`${part}.zip`), 'zip', { extractDir: PACKAGES });
      pyodide.runPython('import importlib; importlib.invalidate_caches()');
      added.add(part);
    },
  };
}
