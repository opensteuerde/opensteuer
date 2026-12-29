// German numbers as people say them and as recognisers write them. Everything stays text ("51266,40"), because an amount
// is never a JS number. What does not read as exactly one number is reported as `odd`, never repaired.

export type Unit = 'euro' | 'km' | 'days' | 'weeks' | 'months' | 'years' | 'hours' | 'minutes' | 'metres' | 'percent' | 'area' | 'hectares' | 'grams' | 'kilograms' | 'kwh';

export interface Spoken {
  /** As typed into a field: "51266,40", "18,5", "-3". */
  value: string;
  unit: Unit | null;
  /** First word and the one after the last. */
  from: number;
  to: number;
}

const UNIT_WORDS: [Unit, RegExp][] = [
  ['euro', /^(euros?|eur)$/],
  ['km', /^(km|kilometern?)$/],
  ['days', /^(tage?|tagen)$/],
  ['weeks', /^wochen?$/],
  ['months', /^monate?n?$/],
  ['years', /^jahre?n?$/],
  ['hours', /^stunden?$/],
  ['minutes', /^minuten?$/],
  ['metres', /^(metern?|m)$/],
  ['percent', /^prozent$/],
  ['area', /^(quadratmetern?|qm)$/],
  ['hectares', /^(hektar|ha)$/],
  ['grams', /^(gramm|g)$/],
  ['kilograms', /^(kilogramm|kilo|kg)$/],
  ['kwh', /^(kilowattstunden?|kwh)$/],
];

export const unitOf = (word: string | undefined): Unit | null => UNIT_WORDS.find(([, words]) => word !== undefined && words.test(word))?.[0] ?? null;

/** Between two parts of a sentence; numbers are never joined across it. */
export const BREAK = '|';

/** Lower case, one spelling, one blank between words, `|` for a comma or full stop between parts. */
export function wordsOf(text: string): string[] {
  return text
    .toLowerCase()
    .normalize('NFC')
    // The hyphens that only break a long label over two lines: nobody says them.
    .replaceAll('\u00ad', '')
    .replace(/ß/g, 'ss')
    .replace(/\bfuenf/g, 'fünf')
    .replace(/zwoelf/g, 'zwölf')
    .replace(/\bzwo/g, 'zwei')
    .replace(/m²/g, ' qm ')
    .replace(/€/g, ' euro ')
    .replace(/%/g, ' prozent ')
    .replace(/[−–—]\s*(?=\d)/g, ' minus ')
    .replace(/(^|\s)-\s*(?=\d)/g, ' minus ')
    .replace(/(\d)(?=[a-zäöü])/g, '$1 ')
    .replace(/["„“”‚‘'’()!?…]/g, ' ')
    .replace(/[.,;:](?=\s|$)/g, ' | ')
    .replace(/-/g, ' ')
    .split(/\s+/)
    .filter(Boolean)
    .filter((word, i, all) => word !== BREAK || (i > 0 && i < all.length - 1 && all[i - 1] !== BREAK));
}

const SMALL: Record<string, number> = {
  null: 0, ein: 1, eins: 1, eine: 1, einen: 1, einem: 1, einer: 1, zwei: 2, drei: 3, vier: 4, fünf: 5, sechs: 6, sieben: 7, acht: 8, neun: 9, zehn: 10, elf: 11, zwölf: 12,
  dreizehn: 13, vierzehn: 14, fünfzehn: 15, sechzehn: 16, siebzehn: 17, achtzehn: 18, neunzehn: 19,
};
const TENS: Record<string, number> = { zwanzig: 20, dreissig: 30, vierzig: 40, fünfzig: 50, sechzig: 60, siebzig: 70, achtzig: 80, neunzig: 90 };

function below100(word: string): number | null {
  const known = SMALL[word] ?? TENS[word];
  if (known !== undefined) return known;
  const parts = /^(ein|zwei|drei|vier|fünf|sechs|sieben|acht|neun)und(\p{L}+)$/u.exec(word);
  const tens = parts && TENS[parts[2] as string];
  return parts && tens ? (SMALL[parts[1] as string] as number) + tens : null;
}

/** `teens`: "zwölfhundert" stands for 1200, but only on its own. */
function below1000(word: string, teens = false): number | null {
  const at = word.indexOf('hundert');
  if (at < 0) return below100(word);
  const head = at === 0 ? 1 : below100(word.slice(0, at));
  const rest = word.slice(at + 7).replace(/^und(?=.)/, '');
  const tail = rest === '' ? 0 : below100(rest);
  if (head === null || tail === null || head === 0 || head === 10 || head > (teens ? 19 : 9) || (rest !== '' && tail === 0)) return null;
  return head * 100 + tail;
}

/** A whole number written in one word, else null. */
export function readInteger(word: string): number | null {
  const at = word.indexOf('tausend');
  if (at < 0) return below1000(word, true);
  const head = at === 0 ? 1 : below1000(word.slice(0, at));
  const rest = word.slice(at + 7).replace(/^und(?=.)/, '');
  const tail = rest === '' ? 0 : below1000(rest);
  if (head === null || tail === null || head === 0 || (rest !== '' && tail === 0)) return null;
  return head * 1000 + tail;
}

const isPart = (word: string) => word === 'und' || readInteger(word) !== null;
/** Said before a noun these are mostly articles. */
const ARTICLE = /^ein(e|en|em|er)?$/;

/** The longest run of words from `from` on that is one whole number: "fünfzig tausend zwei hundert". */
export function readRun(words: string[], from: number): { value: number; to: number } | null {
  let end = from;
  while (end < words.length && isPart(words[end] as string)) end++;
  for (let to = end; to > from; to--) {
    if (words[from] === 'und' || words[to - 1] === 'und') continue;
    const value = readInteger(words.slice(from, to).join(''));
    if (value !== null) return { value, to };
  }
  return null;
}

const GROUPED = /^\d{1,3}(\.\d{3})+(,\d{1,2})?$/;
const PLAIN = /^\d+(,\d+)?$/;
/** Some recognisers write a decimal point; three places would be thousands. */
const POINT = /^\d+\.\d{1,2}$/;

/** The number in digits at this word, or null; "1,200" may be both and is none. */
function readDigits(word: string): string | null {
  if (GROUPED.test(word)) return word.replaceAll('.', '');
  if (POINT.test(word)) return word.replace('.', ',');
  if (!PLAIN.test(word) || /^\d{1,3},\d{3}$/.test(word)) return null;
  return word;
}

function readWhole(words: string[], from: number): { value: string; to: number } | null {
  const word = words[from] as string;
  const digits = readDigits(word);
  if (digits === null) {
    const run = readRun(words, from);
    return run && { value: String(run.value), to: run.to };
  }
  if (words[from + 1] !== 'tausend') return { value: digits.replace(/^0+(?=\d)/, ''), to: from + 1 };
  // "51 tausend 266"
  if (!/^\d{1,3}$/.test(digits)) return null;
  const next = words[from + 2];
  const rest = next === undefined ? null : /^\d{1,3}$/.test(next) ? { value: Number(next), to: from + 3 } : readRun(words, from + 2);
  return rest && rest.value > 0 && rest.value < 1000 ? { value: String(Number(digits) * 1000 + rest.value), to: rest.to } : { value: `${digits}000`, to: from + 2 };
}

/** "komma zwei fünf", "komma fünfundzwanzig", "komma 5". */
function readDecimals(words: string[], from: number): { digits: string; to: number } | null {
  let digits = '';
  let to = from;
  while (to < words.length) {
    const word = words[to] as string;
    if (/^\d+$/.test(word)) digits += word;
    else {
      const run = readRun(words, to);
      if (!run) break;
      if (run.value > 99 || (digits && run.value > 9)) return null;
      digits += String(run.value);
      if (run.value > 9) return { digits, to: run.to };
    }
    to++;
  }
  return digits ? { digits, to } : null;
}

export interface Numbers {
  found: Spoken[];
  /** Something in the sentence looks like part of a number but could not be read. */
  odd: boolean;
}

/** Parts of numbers, and words that change what a number means. */
const LEFT_OVER = /\d|hundert|tausend|million|(zwan|vier|fünf|sech|sieb|acht|neun)zig|dreissig|^komma$|^minus$|^(halb|viertel|drittel|dutzend|hälfte)|(ein|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf)mal$|^mal$|^plus$/;

/** All numbers of a sentence with the unit said behind them. */
export function readNumbers(words: string[]): Numbers {
  const found: Spoken[] = [];
  let odd = false;
  for (let i = 0; i < words.length; ) {
    const start = i;
    const negative = words[i] === 'minus';
    const half = /^(.*)einhalb$|^(anderthalb)$/.exec(words[i] as string);
    let whole = readWhole(words, negative ? i + 1 : i);
    if (half) {
      const head = half[2] ? 1 : half[1] === 'ein' ? 1 : readInteger(half[1] as string);
      whole = head === null ? null : { value: `${head},5`, to: i + 1 };
    }
    if (!whole) {
      odd ||= LEFT_OVER.test(words[i] as string);
      i++;
      continue;
    }
    let { value, to } = whole;
    if (words[to] === 'komma') {
      const decimals = value.includes(',') ? null : readDecimals(words, to + 1);
      if (!decimals) {
        odd = true;
        i = to + 1;
        continue;
      }
      value = `${value},${decimals.digits}`;
      to = decimals.to;
    } else if (words[to] === 'einhalb' && !value.includes(',')) {
      value = `${value},5`;
      to++;
    }
    if (words[to] === 'million' || words[to] === 'millionen') {
      if (value.includes(',')) odd = true;
      const rest = words[to + 1] === undefined ? null : readWhole(words, to + 1);
      const more = rest && !rest.value.includes(',') && Number(rest.value) < 1_000_000 ? rest : null;
      value = String(Number(value.split(',')[0]) * 1_000_000 + Number(more?.value ?? 0));
      to = more?.to ?? to + 1;
    }
    let unit = unitOf(words[to]);
    // "ein" alone is an article, unless something is counted with it.
    if (to - start === 1 && ARTICLE.test(words[start] as string) && !unit && words[to] !== 'cent') {
      if (words.length > 1) {
        i = to;
        continue;
      }
    }
    if (words[to] === 'cent' && !value.includes(',') && Number(value) < 100) {
      value = `0,${value.padStart(2, '0')}`;
      unit = 'euro';
      to++;
    } else if (unit) {
      to++;
      if (unit === 'euro' && !value.includes(',')) {
        const cents = words[to] === undefined ? null : readWhole(words, words[to] === 'und' ? to + 1 : to);
        const named = cents && words[cents.to] === 'cent';
        if (cents && /^\d{1,2}$/.test(cents.value) && (named || (words[to] !== 'und' && !unitOf(words[cents.to]) && words[cents.to] !== 'euro'))) {
          value = `${value},${cents.value.padStart(2, '0')}`;
          to = cents.to + (named ? 1 : 0);
        }
      }
    }
    found.push({ value: negative ? `-${value}` : value, unit, from: start, to });
    i = to;
  }
  return { found, odd };
}

const ORDINALS: Record<string, number> = { erst: 1, dritt: 3, siebt: 7, siebent: 7, acht: 8 };

/** "fünfzehnter", "dritten", "einunddreissigste" as a number, else null. */
export function readOrdinal(word: string): number | null {
  const stem = /^(.+?)e[rnsm]?$/.exec(word)?.[1];
  if (!stem) return null;
  if (ORDINALS[stem] !== undefined) return ORDINALS[stem];
  // "zweite" to "neunzehnte" with t, from "zwanzigste" on with st.
  const low = stem.endsWith('t') ? below100(stem.slice(0, -1)) : null;
  if (low) return low < 20 ? low : null;
  const high = stem.endsWith('st') ? below100(stem.slice(0, -2)) : null;
  return high && high >= 20 ? high : null;
}
