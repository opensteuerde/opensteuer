// Reads the words of a picture with Tesseract as WebAssembly (tesseract-wasm, scripts/browser-runtime.py). A worker of its own:
// it knows no data, gets the picture and hands back words. All its files come from the own origin and are kept.

import { DownloadFailed, file, kept, READING_FOLDER } from './files';
import { READER_FILES, type FromReader, type ToReader } from './reader-protocol';
import { readPicture, startEngine, type Engine, type Library } from './reading';

const say = (message: FromReader) => self.postMessage(message);

let engine: Engine;

async function load(): Promise<boolean> {
  const [, script, wasm, model] = (await Promise.all(READER_FILES.map((name) => file(name, (bytes) => say({ is: 'loading', bytes }))))) as [Uint8Array, Uint8Array<ArrayBuffer>, Uint8Array, Uint8Array];
  // The worker with Python takes its file from the device.
  await kept();
  // From the bytes that are here already. The script builds addresses from its own, which a blob does not allow.
  const code = new TextDecoder().decode(script).replaceAll('import.meta.url', JSON.stringify(READING_FOLDER));
  const address = URL.createObjectURL(new Blob([code], { type: 'text/javascript' }));
  const library = (await import(/* @vite-ignore */ address)) as Library;
  URL.revokeObjectURL(address);
  if (!library.supportsFastBuild()) return false;
  engine = await startEngine(library, wasm, model);
  return true;
}

self.onmessage = async ({ data }: MessageEvent<ToReader>) => {
  try {
    if (data.do === 'read') say({ is: 'words', words: readPicture(engine, data.picture, data.mode, (percent) => say({ is: 'reading', percent })) });
    else if (await load()) say({ is: 'loaded' });
    else say({ is: 'failed', reason: 'no_photos', detail: 'no SIMD' });
  } catch (error) {
    say({ is: 'failed', reason: error instanceof DownloadFailed ? 'download' : 'broken', detail: String(error) });
  }
};
