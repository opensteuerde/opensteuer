// Starts Python from the picture of its memory that the build made (browser/snapshot.mjs), or without one to make it. The worker,
// the build and the comparison in Node all start this way. Written so that Node runs it as it is: types only, no other syntax.
//
// Pyodide can restore such a picture but calls the option private (`_loadSnapshot`), and it does not know libraries with
// native code. Those get the same place in the memory again because they are loaded in the same order before Python runs. The
// version of Pyodide is fixed and every build checks the result, so a new version either works or does not build.

type Bytes = Uint8Array<ArrayBuffer>;

/** What Python finds as files. All in one piece: thousands of single files take a second to unpack. */
export interface Files {
  /** Path and size of each file, in the order of `content`. */
  list: [string, number][];
  content: Bytes;
}

/** Reads files.bin: the length of the list, the list as JSON, the content. */
export function filesOf(bytes: Bytes): Files {
  const start = 4 + new DataView(bytes.buffer, bytes.byteOffset).getUint32(0, true);
  return { list: JSON.parse(new TextDecoder().decode(bytes.subarray(4, start))) as Files['list'], content: bytes.subarray(start) };
}

interface FileSystem {
  mkdirTree(path: string): void;
  writeFile(path: string, content: Bytes, options: { canOwn: boolean }): void;
  utime(path: string, atime: number, mtime: number): void;
}

/** The parts of the Emscripten module that are used here. */
interface Module {
  FS: FileSystem;
  HEAP8: Int8Array;
  API: { config: { _loadSnapshot?: Bytes } };
  LDSO: { loadedLibsByName: Record<string, object> };
  wasmTable: WebAssembly.Table;
  growMemory(size: number): number | undefined;
  loadWebAssemblyModule(library: WebAssembly.Module, flags: object, name: string, scope: object): Promise<object>;
  addRunDependency(name: string): void;
  removeRunDependency(name: string): void;
}

interface Settings {
  preRun: ((module: Module) => void)[];
}

export interface Pyodide {
  unpackArchive(buffer: Bytes, format: 'zip', options: { extractDir: string }): void;
  runPython(code: string): unknown;
  runPythonAsync(code: string): Promise<unknown>;
}

export interface Start {
  /** Folder of pyodide.mjs, with a slash at the end. */
  folder: string;
  /** The empty file that stands for the standard library: it is part of `files`. */
  noLibrary: string;
  /** Build of Pyodide, from its lock file. */
  info: object;
  files: Promise<Files>;
  /** The picture; without it Python starts from the beginning. It may still arrive while everything else is prepared. */
  memory?: { bytes: Bytes; complete: Promise<unknown> };
}

export const HOME = '/lib/python3.14/';
export const PACKAGES = `${HOME}site-packages/`;
/** One date for all files: the program knows a rule file it has read by its path, size and date. */
const DATE = Date.UTC(1980, 0, 1);
const FLAGS = { loadAsync: true, nodelete: true };

function write(system: FileSystem, { list, content }: Files): void {
  const folders = new Set<string>();
  let at = 0;
  for (const [path, size] of list) {
    const folder = path.slice(0, path.lastIndexOf('/'));
    if (!folders.has(folder)) system.mkdirTree(folder);
    folders.add(folder);
    // Without a copy; nobody changes the content.
    system.writeFile(path, content.subarray(at, (at += size)), { canOwn: true });
    system.utime(path, DATE, DATE);
  }
}

/** Libraries with native code. Their order decides where they lie. */
function libraries({ list, content }: Files): [string, Bytes][] {
  let at = 0;
  return list.map(([path, size]): [string, Bytes] => [path, content.subarray(at, (at += size))]).filter(([path]) => path.endsWith('.so'));
}

/**
 * WebKit in iOS 26.5 (not in macOS 27.3) has two objects for one function: one among the exports, another one in the table. Emscripten then
 * takes them for two functions and gives the exported one a new place, so the picture would point to the wrong ones. The name
 * of such a function is its number in the module; with it the exported object goes to the place the function has already.
 */
function unite(exports: WebAssembly.Exports): void {
  const all = Object.values(exports);
  const table = all.find((one) => one instanceof WebAssembly.Table);
  if (!table) return;
  const exported = new Map(all.filter((one) => typeof one === 'function').map((one) => [one.name, one]));
  for (let at = 0; at < table.length; at++) {
    const held = table.get(at) as { name: string } | null;
    const same = held && exported.get(held.name);
    if (same && same !== held) table.set(at, same);
  }
}

/** The main module goes through one of these two, before anything asks for the place of a function. */
function uniteMainModule(): () => void {
  const { instantiate, instantiateStreaming } = WebAssembly;
  type Made = WebAssembly.Instance | WebAssembly.WebAssemblyInstantiatedSource;
  const then = <A extends unknown[]>(make: (...args: A) => Promise<Made>) => async (...args: A) => {
    const made = await make.apply(WebAssembly, args);
    unite('exports' in made ? made.exports : made.instance.exports);
    return made;
  };
  Object.assign(WebAssembly, { instantiate: then(instantiate as never), instantiateStreaming: then(instantiateStreaming as never) });
  return () => void Object.assign(WebAssembly, { instantiate, instantiateStreaming });
}

export async function startPyodide<T extends Pyodide>({ folder, noLibrary, info, files, memory }: Start, options: object = {}): Promise<{ pyodide: T; module: Module }> {
  const [{ loadPyodide }, { default: create }] = (await Promise.all([
    import(/* @vite-ignore */ `${folder}pyodide.mjs`),
    import(/* @vite-ignore */ `${folder}pyodide.asm.mjs`),
  ])) as [{ loadPyodide(options: object): Promise<T> }, { default(settings: Settings): Promise<Module> }];
  const compiled = files.then((known) => Promise.all(libraries(known).map(async ([path, code]) => [path, await WebAssembly.compile(code)] as const)));
  // `prepare` waits for it later and reports the error; until then nobody would.
  compiled.catch(() => undefined);
  let module!: Module;

  async function prepare(): Promise<void> {
    write(module.FS, await files);
    for (const [path, code] of await compiled) {
      const exports = await module.loadWebAssemblyModule(code, FLAGS, path, {});
      module.LDSO.loadedLibsByName[path] = { refcount: Infinity, name: path, exports, global: false };
    }
    const more = memory ? memory.bytes.length - module.HEAP8.length : 0;
    if (more > 0 && !module.growMemory(module.HEAP8.length + more)) throw new RangeError('No memory');
    await memory?.complete;
    module.removeRunDependency('opensteuer');
  }

  let fail: (reason: unknown) => void;
  const broken = new Promise<never>((_, reject) => (fail = reject));
  const restore = uniteMainModule();
  const started = loadPyodide({
    indexURL: folder,
    stdLibURL: noLibrary,
    lockFileContents: { info, packages: {} },
    convertNullToNone: true,
    // The same at every build, so that the same input gives nearly the same picture.
    env: { HOME: '/home/pyodide', PYTHONPATH: HOME.slice(0, -1), PYTHONHASHSEED: '0' },
    _sysExecutable: 'opensteuer',
    _loadSnapshot: memory?.bytes,
    ...options,
    createPyodideModule: (settings: Settings) => {
      settings.preRun.push((created) => {
        module = created;
        module.addRunDependency('opensteuer');
        // Python would wait for good, so the error is told here.
        prepare().catch(fail);
      });
      return create(settings);
    },
  });
  const pyodide = await Promise.race([started, broken]).finally(restore);
  // Pyodide keeps its options for good, and with them a second copy of the memory.
  module.API.config._loadSnapshot = memory = undefined;
  return { pyodide, module };
}
