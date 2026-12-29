// Runs the program once up to the point where it can answer and keeps the memory, so that no start has to do it again.
// Usage: node snapshot.mjs <folder of Pyodide> <folder with stdlib/ and site/, compiled> <folder for memory.bin and files.bin>
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import { filesOf, HOME, PACKAGES, startPyodide } from '../src/browser/image.ts';

const [core, input, output] = process.argv.slice(2).map((path) => resolve(path));
const { info } = JSON.parse(readFileSync(join(core, 'pyodide-lock.json'), 'utf8'));

const found = [['stdlib', HOME], ['site', PACKAGES]].flatMap(([part, place]) =>
  readdirSync(join(input, part), { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name))
    .sort()
    .map((path) => [place + relative(join(input, part), path), readFileSync(path)]),
);

/** What `filesOf` reads. */
function pack(files) {
  const list = Buffer.from(JSON.stringify(files.map(([path, content]) => [path, content.length])));
  const length = Buffer.alloc(4);
  length.writeUInt32LE(list.length);
  return new Uint8Array(Buffer.concat([length, list, ...files.map(([, content]) => content)]));
}

/** Changes nothing in the free memory but its content: what programs left there would only make the picture larger. */
function wipeFreeMemory(module) {
  const top = module._malloc(8 << 20);
  const taken = [];
  for (let size = 1 << 20; size >= 64; size >>= 1) {
    for (;;) {
      const place = module._malloc(size);
      taken.push(place);
      if (place > top || taken.length > 1_000_000) break;
      module.HEAPU8.fill(0, place, place + size);
    }
  }
  module.HEAPU8.fill(0, top, top + (8 << 20));
  for (const place of [...taken, top]) module._free(place);
}

try {
  writeFileSync(join(core, 'empty.zip'), '');
  const { pyodide, module } = await startPyodide(
    { folder: `${core}/`, noLibrary: join(core, 'empty.zip'), info, files: Promise.resolve(filesOf(pack(found))) },
    { _makeSnapshot: true },
  );
  const table = module.wasmTable.length;
  const loaded = new Set(JSON.parse(await pyodide.runPythonAsync(`
import opensteuer_start
await opensteuer_start.settle()
import gc, importlib, json, sys
importlib.invalidate_caches()
sys.path_importer_cache.clear()
gc.collect()
json.dumps([file for module in list(sys.modules.values()) if (file := getattr(module, "__file__", None))])
`)));
  // A library or a callback that is loaded later has another place, and the picture would point to nothing.
  if (module.wasmTable.length !== table) throw new Error('Python has added functions that a start would not find');
  // Only a list for people and part of what Pyodide keeps; a picture has to be without it.
  for (const name of Object.keys(pyodide.loadedPackages)) delete pyodide.loadedPackages[name];
  wipeFreeMemory(module);
  writeFileSync(join(output, 'memory.bin'), pyodide.makeMemorySnapshot());
  // The code of a loaded module is in the picture, its file would never be read again.
  writeFileSync(join(output, 'files.bin'), pack(found.filter(([path]) => !(path.endsWith('.pyc') && loaded.has(path)))));
  console.log(`${loaded.size} modules in a picture of ${module.HEAP8.length >> 20} MB`);
} catch (error) {
  // Only the message: Node would print the whole minified source of Pyodide around it.
  console.error(error.message);
  process.exit(1);
}
