// Starts the built Python runtime of the browser edition in Node, for checks without a browser.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { gunzipSync } from 'node:zlib';
import { filesOf, PACKAGES, startPyodide } from '../src/browser/image.ts';

const built = resolve(import.meta.dirname, '../.browser');

export async function startRuntime() {
  const runtime = JSON.parse(readFileSync(join(built, 'runtime.json'), 'utf8'));
  const folder = join(built, 'public', runtime.folder);
  const core = mkdtempSync(join(tmpdir(), 'opensteuer-node-'));
  for (const name of ['pyodide.mjs', 'pyodide.asm.mjs']) writeFileSync(join(core, name), readFileSync(join(folder, name)));
  writeFileSync(join(core, 'pyodide.asm.wasm'), gunzipSync(readFileSync(join(folder, 'pyodide.asm.wasm.gz'))));
  writeFileSync(join(core, 'package.json'), '{"type":"module"}');
  writeFileSync(join(core, 'empty.zip'), '');
  const unpacked = (name) => new Uint8Array(gunzipSync(readFileSync(join(folder, `${name}.gz`))));
  const { pyodide } = await startPyodide({
    folder: `${core}/`,
    noLibrary: join(core, 'empty.zip'),
    info: runtime.info,
    files: Promise.resolve(filesOf(unpacked('files.bin'))),
    memory: { bytes: unpacked('memory.bin'), complete: Promise.resolve() },
  });
  const add = (part) => {
    pyodide.unpackArchive(new Uint8Array(readFileSync(join(part === 'pictures' ? join(built, 'public', runtime.reading.folder) : folder, `${part}.zip`))), 'zip', { extractDir: PACKAGES });
    pyodide.runPython('import importlib; importlib.invalidate_caches()');
  };
  rmSync(core, { recursive: true });
  return { pyodide, add };
}
