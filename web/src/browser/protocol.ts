// What the page and the worker say to each other.

export interface Progress {
  step: 'load' | 'start';
  /** From 0 to 1. */
  part: number;
  /** Files come over the network and not from this device. */
  first?: boolean;
}

export type Asked =
  | { do: 'request'; method: string; path: string; type: string; body: Uint8Array<ArrayBuffer>; opened?: Uint8Array<ArrayBuffer> }
  /** Only the content of a document, for a request that needs the data as well. */
  | { do: 'open'; kind: string; data: Uint8Array<ArrayBuffer> }
  | { do: 'backup' }
  | { do: 'restore'; packed: Uint8Array<ArrayBuffer> };

export interface Answer {
  status: number;
  headers: [string, string][];
  body: Uint8Array<ArrayBuffer>;
}

/** `offer`: what the host includes (host.ts), as JSON. */
export type ToWorker = (Asked & { id: number }) | { do: 'cancel'; id: number } | { do: 'offer'; origin: string; included: string };

/** One request to a language model, built by Python. `timeout`: seconds without a sign of life. */
export interface ModelRequest {
  method: string;
  url: string;
  headers: Record<string, string>;
  content: Uint8Array<ArrayBuffer>;
  timeout: number;
}

/** From the worker to the frame that sends: the request, then one `next` for each piece of the answer. */
export type ToSender = ModelRequest | 'next' | 'stop';

/** The status, then the pieces and null at the end; a word says why there is no answer. */
export type FromSender = number | Uint8Array | null | 'timeout' | 'unreachable' | 'offline';

/** `download`: the files did not arrive. `storage`: the browser keeps nothing. `start`: anything else. */
export type StartProblem = 'download' | 'storage' | 'start';

export type FromWorker =
  | { is: 'progress'; progress: Progress }
  | { is: 'ready'; content: string | null }
  | { is: 'failed'; problem: StartProblem; detail: string }
  /** `content` of the kept data after this request (vault.ts). */
  | { is: 'answer'; id: number; answer: Answer; content: string | null }
  /** Part of the body of an answer that is still being written; `answer` ends it. */
  | { is: 'piece'; id: number; status: number; headers: [string, string][]; piece: Uint8Array<ArrayBuffer> }
  /** Python has a request for a language model: the page opens a frame for the port that comes along, or asks the model of
      the device. */
  | { is: 'send'; device: boolean }
  /** Only inside the app: a request to its vault, answered through the port that comes along (null: it failed). */
  | { is: 'vault'; request: Uint8Array<ArrayBuffer> }
  /** Python broke down; only a new worker helps. */
  | { is: 'dead'; detail: string }
  /** Another tab runs another version of the program and has written with it. */
  | { is: 'outdated' };

/** Name of the worker that opens one document and is ended afterwards. */
export const DOCUMENTS = 'documents';

/** Ends the name of a worker inside the app: it keeps the data through the page and loads its files from the app. */
export const APP = ' in the app';
