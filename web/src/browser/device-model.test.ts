import { afterEach, describe, expect, it, vi } from 'vitest';
import { answerFromDevice, connectDeviceModel, type DeviceModel } from './device-model';
import type { FromSender, ToSender } from './protocol';

const request = (timeout = 5): ToSender => ({ method: 'POST', url: 'device://model', headers: {}, content: new TextEncoder().encode('{"task":"status"}'), timeout });

/** The worker's end of the port. */
function worker() {
  const { port1, port2 } = new MessageChannel();
  answerFromDevice(port2);
  return {
    ask: (message: ToSender) =>
      new Promise<FromSender>((resolve) => {
        port1.onmessage = ({ data }: MessageEvent<FromSender>) => resolve(data);
        port1.postMessage(message);
      }),
    stop: () => port1.postMessage('stop' satisfies ToSender),
  };
}

const says = (...lines: string[]): DeviceModel =>
  async function* () {
    for (const line of lines) yield new TextEncoder().encode(line);
  };

afterEach(() => connectDeviceModel(null));

describe('the model of the device', () => {
  it('hands its answer on piece by piece', async () => {
    const asked: string[] = [];
    connectDeviceModel((content, signal) => {
      asked.push(new TextDecoder().decode(content));
      return says('{"type":', '"end"}\n')(content, signal);
    });
    const { ask } = worker();
    expect(await ask(request())).toBe(200);
    const pieces = [await ask('next'), await ask('next')] as Uint8Array[];
    expect(pieces.map((piece) => new TextDecoder().decode(piece)).join('')).toBe('{"type":"end"}\n');
    expect(await ask('next')).toBeNull();
    expect(asked).toEqual(['{"task":"status"}']);
  });

  it('is not there in a plain browser', async () => {
    expect(await worker().ask(request())).toBe('unreachable');
  });

  it('is unreachable when the shell breaks off', async () => {
    connectDeviceModel(async function* () {
      yield new Uint8Array([1]);
      throw new Error('gone');
    });
    const { ask } = worker();
    await ask(request());
    await ask('next');
    expect(await ask('next')).toBe('unreachable');
  });

  it('ends when nobody waits any more, and after its time', async () => {
    const signals: AbortSignal[] = [];
    connectDeviceModel(async function* (_, signal) {
      signals.push(signal);
      await new Promise((resolve) => signal.addEventListener('abort', resolve));
      yield new Uint8Array();
    });
    const slow = worker();
    await slow.ask(request(0.05));
    expect(await slow.ask('next')).toBe('timeout');
    const stopped = worker();
    await stopped.ask(request());
    void stopped.ask('next');
    await vi.waitFor(() => expect(signals).toHaveLength(2));
    stopped.stop();
    await vi.waitFor(() => expect(signals.map((signal) => signal.aborted)).toEqual([true, true]));
  });
});
