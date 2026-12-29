// The language model built into the device, which only the app shell around this edition can reach. The shell connects it at
// the start; Python (assist/device.py) builds a request the same way as for any other model, and it goes there instead of
// into a frame that may connect to a server (sender.ts). Without a shell the answer is that nobody is there.

import type { FromSender, ToSender } from './protocol';

/** One JSON object in, lines of JSON out, cut at any place. An aborted signal ends the answer. */
export type DeviceModel = (request: Uint8Array<ArrayBuffer>, signal: AbortSignal) => AsyncIterable<Uint8Array>;

let model: DeviceModel | null = null;

/** Called by the bridge to the shell, before the program starts. */
export function connectDeviceModel(found: DeviceModel | null): void {
  model = found;
}

/** Answers one request of the worker on its port, like the frame does for a server. */
export function answerFromDevice(port: MessagePort): void {
  const over = new AbortController();
  let pieces: AsyncIterator<Uint8Array> | undefined;
  let patience = 0;
  const step = async (asked: Exclude<ToSender, 'stop'>): Promise<FromSender> => {
    if (asked !== 'next') {
      if (!model) return 'unreachable';
      patience = asked.timeout * 1000;
      pieces = model(asked.content, over.signal)[Symbol.asyncIterator]();
      return 200;
    }
    const piece = await pieces?.next();
    return !piece || piece.done ? null : piece.value;
  };
  port.onmessage = async ({ data }: MessageEvent<ToSender>) => {
    if (data === 'stop') {
      over.abort();
      port.close();
      return;
    }
    let timer: ReturnType<typeof setTimeout> | undefined;
    const late = new Promise<FromSender>((resolve) => {
      timer = setTimeout(() => {
        over.abort();
        resolve('timeout');
      }, data === 'next' ? patience : data.timeout * 1000);
    });
    const answer = await Promise.race([step(data).catch((): FromSender => 'unreachable'), late]);
    clearTimeout(timer);
    port.postMessage(answer);
  };
}
