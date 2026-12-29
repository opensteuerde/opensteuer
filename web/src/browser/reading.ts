// How a prepared picture becomes the words of two readings (docs/app/e4a-certificate-import.md). The worker of the page and the
// measurement in Node (browser/read-words.mjs) share this. Written so that Node runs it as it is: types only, no imports.

/** Page, left, top, right, bottom, text, confidence from 0 to 100, as `POST /documents/wage-certificate/words` takes it. */
export type ReadWord = [number, number, number, number, number, string, number];

/** One picture in shades of grey, a byte per pixel. */
export interface Picture {
  width: number;
  height: number;
  pixels: Uint8Array<ArrayBuffer>;
}

/** A word as Tesseract found it, with its position in pixels of the picture. */
export interface FoundWord {
  box: [number, number, number, number];
  text: string;
  confidence: number;
}

/** The part of tesseract-wasm that is used here. */
export interface Engine {
  loadModel(model: Uint8Array): void;
  setVariable(name: string, value: string): void;
  loadImage(image: { data: Uint8ClampedArray; width: number; height: number }): void;
  getTextBoxes(unit: 'word', onProgress: (percent: number) => void): { rect: { left: number; top: number; right: number; bottom: number }; confidence: number; text: string }[];
  clearImage(): void;
}

export interface Library {
  supportsFastBuild(): boolean;
  createOCREngine(options: { wasmBinary: Uint8Array }): Promise<Engine>;
}

/** The same two ways to look at a page as on a server (documents.py): as a whole, and as scattered text. */
export const MODES = ['3', '11'];
/** Longest word the program accepts. */
const LONGEST = 100;


export async function startEngine(library: Library, wasmBinary: Uint8Array, model: Uint8Array): Promise<Engine> {
  const engine = await library.createOCREngine({ wasmBinary });
  engine.loadModel(model);
  // A threshold for each place instead of one for the page: a shadow or the table under the paper no longer hides the text.
  engine.setVariable('thresholding_method', '2');
  return engine;
}

/** The words of one picture. */
export function readPicture(engine: Engine, { width, height, pixels }: Picture, mode: string, onProgress: (percent: number) => void = () => undefined): FoundWord[] {
  const data = new Uint8ClampedArray(width * height * 4);
  new Uint32Array(data.buffer).set(Uint32Array.from(pixels, (level) => 0xff000000 | (level * 0x010101)));
  engine.setVariable('tessedit_pageseg_mode', mode);
  engine.loadImage({ data, width, height });
  const found = engine.getTextBoxes('word', onProgress);
  engine.clearImage();
  return found.map(({ rect, text, confidence }) => ({ box: [rect.left, rect.top, rect.right, rect.bottom], text: text.trim(), confidence: Math.floor(confidence * 100) }));
}

/** What `document_worker.py` writes: one line of JSON, then the pictures it announces, two sizes of each page. A text says why it
    refused the file. */
export function picturesOf(output: Uint8Array<ArrayBuffer>): Picture[] | string {
  const end = output.indexOf(10);
  if (end < 0) return 'unsupported_type';
  const head = JSON.parse(new TextDecoder().decode(output.subarray(0, end))) as { code: string | null; pictures: [number, number][] };
  if (head.code) return head.code;
  let at = end + 1;
  return head.pictures.map(([width, height]) => ({ width, height, pixels: output.slice(at, (at += width * height)) }));
}

/** Two readings of every page, both with the coordinates of its first size. */
export function readingsOf(pictures: Pick<Picture, 'width'>[], found: FoundWord[][]): [ReadWord[], ReadWord[]] {
  const readings: [ReadWord[], ReadWord[]] = [[], []];
  found.forEach((words, index) => {
    const [wanted, actual] = [pictures[index - (index % 2)]!.width, pictures[index]!.width];
    for (const { box, text, confidence } of words) {
      if (!text) continue;
      const edges = box.map((edge) => Math.floor((Math.max(0, edge) * wanted) / actual)) as [number, number, number, number];
      // A longer run is no word, but it says that something is printed there.
      readings[index % 2]!.push([Math.floor(index / 2), ...edges, text.slice(0, LONGEST), text.length > LONGEST ? 0 : confidence]);
    }
  });
  return readings;
}
