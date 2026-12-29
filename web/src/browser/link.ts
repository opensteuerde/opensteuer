// The side of the worker for one request to the program: lets Python (opensteuer_start.py) send a request to a language model.
// The worker cannot connect to other servers itself. It asks the page for a frame (sender.ts) and talks to that directly.

import type { FromSender, FromWorker, ToSender } from './protocol';

/** Longer than the frame itself waits: a frame that never starts gives no answer either. */
const GRACE_MS = 15_000;

export class Link {
  /** Resolves when Python waits for a model for the first time. From then on it changes no data any more. */
  readonly waiting: Promise<void>;
  private waits!: () => void;
  private port: MessagePort | null = null;
  private patience = 0;
  private answer: ((found: FromSender | 'cancelled') => void) | null = null;
  private cancelled = false;

  constructor(
    private readonly id: number,
    /** Whether the page wants the body while it is written. */
    readonly streams: boolean,
    private readonly say: (message: FromWorker, transfer: Transferable[]) => void,
  ) {
    this.waiting = new Promise((resolve) => (this.waits = resolve));
  }

  open(method: string, url: string, headers: string, content: Uint8Array<ArrayBuffer>, timeout: number): Promise<FromSender | 'cancelled'> {
    this.close();
    const { port1, port2 } = new MessageChannel();
    this.port = port1;
    this.patience = timeout * 1000 + GRACE_MS;
    port1.onmessage = ({ data }: MessageEvent<FromSender>) => this.answer?.(data);
    this.say({ is: 'send', device: url.startsWith('device:') }, [port2]);
    this.waits();
    return this.ask({ method, url, headers: JSON.parse(headers) as Record<string, string>, content, timeout });
  }

  next(): Promise<FromSender | 'cancelled'> {
    return this.ask('next');
  }

  private ask(message: ToSender): Promise<FromSender | 'cancelled'> {
    if (this.cancelled) return Promise.resolve('cancelled');
    return new Promise<FromSender | 'cancelled'>((resolve) => {
      const timer = setTimeout(() => resolve('unreachable'), this.patience);
      this.answer = (found) => {
        clearTimeout(timer);
        resolve(found);
      };
      this.port?.postMessage(message);
    });
  }

  close(): void {
    this.port?.postMessage('stop' satisfies ToSender);
    this.port = null;
    this.answer = null;
  }

  /** The person does not want the answer any more. */
  cancel(): void {
    this.cancelled = true;
    const answer = this.answer;
    this.close();
    answer?.('cancelled');
  }

  piece(status: number, headers: string, piece: Uint8Array<ArrayBuffer>): void {
    if (!this.cancelled) this.say({ is: 'piece', id: this.id, status, headers: JSON.parse(headers) as [string, string][], piece }, [piece.buffer]);
  }
}
