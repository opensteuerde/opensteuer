// What stays on the device: one record with all data and one about the last backup, in IndexedDB. A record is replaced as a
// whole or not at all, also when the tab is closed in the middle. Inside the app the records are files (vault-native.ts).

export interface Kept {
  /** New with every change; two tabs compare it to see that the other one has written. */
  revision: string;
  /** New with every change of what a backup holds; null as long as that is nothing. Missing in records of older versions. */
  content?: string | null;
  /** The build that wrote it. */
  build: string;
  database: Uint8Array<ArrayBuffer>;
  /** Rules of filed returns, packed. */
  rules: Uint8Array<ArrayBuffer> | null;
}

export interface LastBackup {
  at: string;
  revision: string;
}

export interface Records {
  state: Kept;
  backup: LastBackup;
}

export interface Storage {
  read<K extends keyof Records>(key: K): Promise<Records[K] | undefined>;
  /** Done when the record is on the disk. */
  write<K extends keyof Records>(key: K, value: Records[K]): Promise<unknown>;
  clear(): Promise<unknown>;
}

/** What a backup of this record would hold, to compare with the last one. */
export const contentOf = (kept: Kept | undefined): string | null => (kept?.content === undefined ? (kept?.revision ?? null) : kept.content);

const STORE = 'data';
/** Whoever reads or writes the data holds this lock, across all tabs. */
export const LOCK = 'opensteuer-data';
/** Tells the other tabs that all data were replaced or deleted. */
export const CHANNEL = 'opensteuer-replaced';

let opened: Promise<IDBDatabase> | undefined;

function open(): Promise<IDBDatabase> {
  opened ??= new Promise<IDBDatabase>((resolve, reject) => {
    const asked = indexedDB.open('opensteuer', 1);
    asked.onupgradeneeded = () => asked.result.createObjectStore(STORE);
    asked.onsuccess = () => {
      // A browser that clears the data of the page closes the connection.
      asked.result.onclose = () => (opened = undefined);
      resolve(asked.result);
    };
    asked.onerror = () => reject(asked.error);
  });
  opened.catch(() => (opened = undefined));
  return opened;
}

async function run<T>(mode: IDBTransactionMode, act: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const database = await open();
  return new Promise((resolve, reject) => {
    // Strict: the answer comes when the data are on the disk, not only in a buffer.
    const transaction = database.transaction(STORE, mode, { durability: 'strict' });
    const asked = act(transaction.objectStore(STORE));
    transaction.oncomplete = () => resolve(asked.result);
    transaction.onerror = transaction.onabort = () => reject(transaction.error ?? new Error('aborted'));
  });
}

let storage: Storage = {
  read: (key) => run('readonly', (store) => store.get(key)),
  write: (key, value) => run('readwrite', (store) => store.put(value, key)),
  clear: () => run('readwrite', (store) => store.clear()),
};

/** Before the first access. */
export function keepIn(other: Storage) {
  storage = other;
}

export const read = <K extends keyof Records>(key: K) => storage.read(key);
export const write = <K extends keyof Records>(key: K, value: Records[K]) => storage.write(key, value);
export const clear = () => storage.clear();

export const locked = <T>(act: () => Promise<T>): Promise<T> => navigator.locks.request(LOCK, act) as Promise<T>;
