// Reads photos of certificates like the browser edition, with the files of its build but in Node, and prints one line of JSON
// for each: the words, or why there are none. Usage: node read-words.mjs <picture>... (docs/app/e4a-certificate-import.md)
import { readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { gunzipSync } from 'node:zlib';
import { MODES, picturesOf, readingsOf, readPicture, startEngine } from '../src/browser/reading.ts';
import { startRuntime } from './start-node.mjs';

const built = resolve(import.meta.dirname, '../.browser');
const folder = join(built, 'public', JSON.parse(readFileSync(join(built, 'runtime.json'), 'utf8')).reading.folder);
const { pyodide, add } = await startRuntime();
add('documents');
add('pictures');
pyodide.runPython('from opensteuer_start import browser');
const unpacked = (name) => gunzipSync(readFileSync(join(folder, `${name}.gz`)));
const engine = await startEngine(await import(pathToFileURL(join(folder, 'tesseract.mjs'))), unpacked('tesseract.wasm'), unpacked('deu.traineddata'));

for (const path of process.argv.slice(2)) {
  pyodide.globals.set('data', new Uint8Array(readFileSync(path)));
  const started = Date.now();
  const opened = pyodide.runPython(`browser.open_document("${path.endsWith('.pdf') ? 'pdf' : 'image'}", data.to_bytes())`);
  const pictures = picturesOf(opened.toJs());
  opened.destroy();
  const prepared = Date.now();
  const readings = typeof pictures === 'string' ? [] : readingsOf(pictures, pictures.map((picture, index) => readPicture(engine, picture, MODES[index % 2])));
  console.error(path, `prepared in ${prepared - started} ms, read in ${Date.now() - prepared} ms`);
  console.log(JSON.stringify(readings.length && readings.every((words) => words.length) ? { readings } : { refused: typeof pictures === 'string' ? pictures : 'no_text' }));
}
