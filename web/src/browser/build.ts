// What scripts/browser-runtime.py says about the build; vite.config.ts puts it in the place of `__RUNTIME__`.

import type { Shown } from '../disclaimer/Disclaimer';

interface Runtime {
  /** Build of Pyodide. */
  info: object;
  folder: string;
  /** Size of each file, and of those that are packed also the size of their content. */
  files: Record<string, number>;
  unpacked: Record<string, number>;
  /** What reads the text in photos, loaded at the first photo. */
  reading: Pick<Runtime, 'folder' | 'files' | 'unpacked'>;
  /** What the program answers on a device that keeps nothing yet. */
  disclaimer: Shown;
}

declare const __RUNTIME__: Runtime;

export const RUNTIME = __RUNTIME__;
/** Needed before the first answer, each packed as `.gz`. */
export const FIRST = ['pyodide.asm.wasm', 'files.bin', 'memory.bin'] as const;
export const FIRST_BYTES = FIRST.reduce((sum, name) => sum + (RUNTIME.files[`${name}.gz`] ?? 0), 0);
