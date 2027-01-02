import { afterEach, beforeEach, expect, test, vi } from 'vitest';

vi.mock('./build', () => ({
  RUNTIME: { folder: 'python', files: { 'law.zip': 4 }, unpacked: {}, reading: { folder: 'reading', files: {}, unpacked: {} } },
}));

const fetched = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>();

/** A connection that stays open and never delivers anything. */
const silent = (_url: string, init?: RequestInit) =>
  new Promise<Response>((_resolve, reject) => init?.signal?.addEventListener('abort', () => reject(new Error('aborted'))));

/** Delivers two bytes, then nothing any more. */
const stuck = async (_url: string, init?: RequestInit) =>
  new Response(
    new ReadableStream({
      start(body) {
        body.enqueue(new Uint8Array([1, 2]));
        init?.signal?.addEventListener('abort', () => body.error(new Error('aborted')));
      },
    }),
  );

beforeEach(() => {
  vi.useFakeTimers();
  vi.resetModules();
  fetched.mockReset();
  vi.stubGlobal('fetch', fetched);
  vi.stubGlobal('caches', { open: () => Promise.reject(new Error('none')) });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test('a download that falls silent begins again and arrives whole', async () => {
  fetched.mockImplementationOnce(silent).mockImplementationOnce(stuck).mockImplementation(async () => new Response(new Uint8Array([1, 2, 3, 4])));
  const { file } = await import('./files');
  let counted = 0;
  const loading = file('law.zip', (bytes) => (counted += bytes));
  await vi.advanceTimersByTimeAsync(90_000);
  expect([...(await loading)]).toEqual([1, 2, 3, 4]);
  expect(fetched).toHaveBeenCalledTimes(3);
  expect(counted).toBe(4);
});

test('a connection that stays silent is reported as a failed download', async () => {
  fetched.mockImplementation(silent);
  const { DownloadFailed, file } = await import('./files');
  const failed = expect(file('law.zip')).rejects.toBeInstanceOf(DownloadFailed);
  await vi.advanceTimersByTimeAsync(180_000);
  await failed;
  expect(fetched).toHaveBeenCalledTimes(4);
});
