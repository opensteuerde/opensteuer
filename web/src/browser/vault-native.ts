// The same records as in vault.ts, kept by the app in files instead of IndexedDB: a web view may lose its storage, files of the
// app stay and are part of the backup of the device. The app sees one block of bytes per record and answers when it is on the disk.

import { withHeader } from './native';
import type { Kept, LastBackup, Records, Storage } from './vault';

type Bytes = Uint8Array<ArrayBuffer>;
/** One request to the feature `vault` of the app. */
export type AskVault = (request: Bytes) => Promise<Bytes>;

/** The start of a kept file: name and version of its layout. */
const MAGIC = 'opensteuer-vault 1';

interface Head {
  layout: typeof MAGIC;
  revision: string;
  /** Missing in files of older versions, as in vault.ts. */
  content?: string | null;
  build: string;
  /** Length of the two parts that follow; null: there is no second one. */
  database: number;
  rules: number | null;
}

export function packState({ revision, content, build, database, rules }: Kept): Bytes {
  const parts = new Uint8Array(database.length + (rules?.length ?? 0));
  parts.set(database);
  if (rules) parts.set(rules, database.length);
  return withHeader({ layout: MAGIC, revision, content, build, database: database.length, rules: rules && rules.length } satisfies Head, parts);
}

/** Throws if anything is missing: a damaged file must never look like an empty device. */
export function unpackState(file: Bytes): Kept {
  const end = file.indexOf(10);
  const head = JSON.parse(new TextDecoder().decode(file.subarray(0, end))) as Head;
  const split = end + 1 + head.database;
  if (head.layout !== MAGIC || split + (head.rules ?? 0) !== file.length) throw new Error('damaged');
  return { revision: head.revision, content: head.content, build: head.build, database: file.slice(end + 1, split), rules: head.rules === null ? null : file.slice(split) };
}

const plain = {
  state: { pack: packState, unpack: unpackState },
  backup: {
    pack: (value: LastBackup) => withHeader(value),
    unpack: (file: Bytes) => JSON.parse(new TextDecoder().decode(file)) as LastBackup,
  },
};

export function nativeStorage(ask: AskVault): Storage {
  /** Whoever starts the program tells a storage that fails by this kind of error (worker.ts). */
  const guarded = async <T>(act: () => Promise<T>): Promise<T> => {
    try {
      return await act();
    } catch (error) {
      throw new DOMException(String(error), 'NotReadableError');
    }
  };
  return {
    read: <K extends keyof Records>(key: K) =>
      guarded(async () => {
        const file = await ask(withHeader({ do: 'read', key }));
        // The first byte says whether there is a record.
        return file[0] === 1 ? (plain[key].unpack(file.slice(1)) as Records[K]) : undefined;
      }),
    write: <K extends keyof Records>(key: K, value: Records[K]) =>
      guarded(async () => void (await ask(withHeader({ do: 'write', key }, (plain[key].pack as (value: Records[K]) => Bytes)(value))))),
    clear: () => guarded(async () => void (await ask(withHeader({ do: 'clear' })))),
  };
}
