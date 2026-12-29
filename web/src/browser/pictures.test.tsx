import { act, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { missing } from './files';
import { NoWords, readCertificate } from './photos';
import { wordsInBrowser } from './pictures';
import { PictureStatus } from './PictureStatus';
import type { Answer } from './protocol';
import type { FromReader, ToReader } from './reader-protocol';
import { picturesOf, readingsOf, readPicture, type Engine } from './reading';

vi.mock('./build', () => ({ RUNTIME: { folder: 'python-1', files: {}, unpacked: {}, reading: { folder: 'reading-1', files: { 'pictures.zip': 1_000_000, 'tesseract.wasm.gz': 2_000_000, 'LICENSES.txt': 9_000_000 }, unpacked: {} } } }));
vi.mock('./files', () => ({ missing: vi.fn(async () => 3_000_000) }));

const text = (value: string) => new TextEncoder().encode(value);
/** What document_worker.py writes for one page in two sizes. */
const page = () => Uint8Array.from([...text('{"code":null,"words":[],"pictures":[[4,2],[2,1]]}\n'), 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
const opened = (body = page(), status = 200): Answer => ({ status, headers: [], body });
const word = (name: string, box: [number, number, number, number] = [0, 0, 2, 1], confidence = 95) => ({ box, text: name, confidence });

/** A reader that answers each picture with the next entry. */
function readerWith(...answers: FromReader[]) {
  const asked: ToReader[] = [];
  const worker = {
    onmessage: null as ((event: { data: FromReader }) => void) | null,
    terminate: vi.fn(),
    postMessage(message: ToReader) {
      asked.push(message);
      const say = (data: FromReader) => worker.onmessage?.({ data });
      queueMicrotask(() => {
        if (message.do === 'read') return say(answers.shift()!);
        say({ is: 'loading', bytes: 1_500_000 });
        say(answers[0]?.is === 'failed' ? answers.shift()! : { is: 'loaded' });
      });
    },
  };
  return { worker, asked, start: () => worker as unknown as Worker };
}

beforeEach(() => vi.spyOn(console, 'error').mockImplementation(() => undefined));

describe('a photo in the browser', () => {
  it('is read twice, and both readings get the positions of the first size', async () => {
    const { worker, asked, start } = readerWith({ is: 'words', words: [word('51.266', [0, 0, 4, 2])] }, { is: 'words', words: [word('51.266', [0, 0, 2, 1], 80)] });
    const open = vi.fn(async () => opened());
    const words = await wordsInBrowser('image/jpeg', text('photo'), start, open);
    expect(JSON.parse(new TextDecoder().decode(words))).toEqual({ readings: [[[0, 0, 0, 4, 2, '51.266', 95]], [[0, 0, 0, 4, 2, '51.266', 80]]] });
    expect(open).toHaveBeenCalledWith('image', text('photo'));
    expect(asked.map((message) => (message.do === 'read' ? [message.mode, message.picture.width, [...message.picture.pixels]] : message.do))).toEqual(['load', ['3', 4, [1, 2, 3, 4, 5, 6, 7, 8]], ['11', 2, [9, 10]]]);
    expect(worker.terminate).toHaveBeenCalled();
  });

  it.each<[string, FromReader[], Answer]>([
    ['download', [{ is: 'failed', reason: 'download', detail: '' }], opened()],
    ['no_text', [{ is: 'words', words: [word('Lohn')] }, { is: 'words', words: [] }], opened()],
    ['too_large', [], opened(text('{"code":"too_large","words":[],"pictures":[]}\n'))],
    ['unsupported_type', [], opened(new Uint8Array())],
    ['too_slow', [], opened(text('{"detail":"too_slow"}'), 422)],
  ])('without words says why: %s', async (code, answers, picture) => {
    const { worker, start } = readerWith(...answers);
    await expect(wordsInBrowser('image/png', text('photo'), start, async () => picture)).rejects.toEqual(new NoWords(code));
    expect(worker.terminate).toHaveBeenCalled();
  });

  it('is refused as every other certificate, and nothing is asked about it', async () => {
    const check = vi.fn();
    const refused = await readCertificate('image/png', text('photo'), vi.fn(), check, () => Promise.reject(new NoWords('download')));
    expect([refused.status, new TextDecoder().decode(refused.body)]).toEqual([422, '{"detail":"download"}']);
    expect(check).not.toHaveBeenCalled();
  });

  it('names the size before the first one, shows the way and is quiet later', async () => {
    render(<PictureStatus />);
    expect(await screen.findByText(/lädt dein Browser einmal 3 MB/)).toBeInTheDocument();
    let release!: (answer: Answer) => void;
    const { start } = readerWith({ is: 'words', words: [word('a')] }, { is: 'words', words: [word('a')] });
    const reading = wordsInBrowser('application/pdf', text('%PDF-'), start, () => new Promise((resolve) => (release = resolve)));
    expect(await screen.findByRole('progressbar', { name: 'Einmalig werden 3 MB geladen' })).toBeInTheDocument();
    expect(await screen.findByRole('progressbar', { name: /^Dein Gerät liest/ })).toBeInTheDocument();
    vi.mocked(missing).mockResolvedValue(0);
    await act(async () => (release(opened()), void (await reading)));
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
    expect(screen.queryByText(/ MB/)).not.toBeInTheDocument();
  });
});

describe('the words of a picture', () => {
  it('of several pages stay apart, and an endless one counts as unreadable', () => {
    const sizes = [{ width: 10 }, { width: 5 }, { width: 8 }, { width: 4 }];
    const [first, second] = readingsOf(sizes, [[word('a')], [word('b'), word('')], [word('c')], [word('d'.repeat(101), [-1, 0, 2, 1])]]);
    expect(first).toEqual([[0, 0, 0, 2, 1, 'a', 95], [1, 0, 0, 2, 1, 'c', 95]]);
    expect(second).toEqual([[0, 0, 0, 4, 2, 'b', 95], [1, 0, 0, 4, 2, 'd'.repeat(100), 0]]);
  });

  it('are asked for in grey, and doubt is never rounded away', () => {
    let given: { data: Uint8ClampedArray } | undefined;
    const engine: Engine = {
      loadModel: vi.fn(),
      setVariable: vi.fn(),
      loadImage: (image) => (given = image),
      getTextBoxes: () => [{ rect: { left: 1, top: 2, right: 3, bottom: 4 }, confidence: 0.5999, text: ' 12 ' }],
      clearImage: vi.fn(),
    };
    expect(readPicture(engine, { width: 2, height: 1, pixels: Uint8Array.of(0, 200) }, '11')).toEqual([{ box: [1, 2, 3, 4], text: '12', confidence: 59 }]);
    expect([...given!.data]).toEqual([0, 0, 0, 255, 200, 200, 200, 255]);
    expect(engine.setVariable).toHaveBeenCalledWith('tessedit_pageseg_mode', '11');
  });

  it('come from what Python prepared', () => {
    expect(picturesOf(page())).toEqual([{ width: 4, height: 2, pixels: Uint8Array.of(1, 2, 3, 4, 5, 6, 7, 8) }, { width: 2, height: 1, pixels: Uint8Array.of(9, 10) }]);
    expect(picturesOf(new Uint8Array())).toBe('unsupported_type');
  });
});
