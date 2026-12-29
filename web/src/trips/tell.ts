// One trip in one sentence: "Vom 12. bis 14. März zur Messe in Kassel, 240 km mit dem eigenen Auto." Fixed words, no model. Only
// what is said clearly goes into the form; the rest stays empty and is asked there.

import { BREAK, readNumbers, readOrdinal, wordsOf } from '../voice/numbers';
import { monthOf } from '../voice/understand';
import { tt } from './texts';
import { addDays, isDate, showRange, type Draft } from './trip';

const REASONS = /\b(messe|schulung|fortbildung|seminar|kunden(?:termin|besuch)?|montage|besprechung|konferenz|kongress|workshop|tagung|baustelle)\b/i;
/** Not a place, though it follows "in" or "nach" in capitals. */
const NO_PLACE = /^(januar|jänner|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember|messe|schulung|seminar|kunden?|hotel|auto|bahn|zug|hause|euro|kilometern?|km|tage?n?|stunden?|uhr|der|dem|den|einem|einer)$/i;
const PART_OF_PLACE = /^(am|an|der|im|bei|vor|ob|in)$/;

const two = (n: number) => String(n).padStart(2, '0');

/** Numbers and names of months as "12. 3." so that one pattern reads every way to say a day. */
function plainDates(text: string): string {
  return text
    .replace(/[–—]/g, ' bis ')
    .replace(/(\d)\s*-\s*(\d)/g, '$1 bis $2')
    .split(/\s+/)
    .map((word) => {
      const bare = word.replace(/[,.;]+$/, '');
      const end = word.slice(bare.length);
      const month = monthOf(bare.toLowerCase());
      if (month > 0) return `${month}.${end.replace('.', '')}`;
      const day = /^\p{L}+$/u.test(bare) ? readOrdinal(bare.toLowerCase()) : null;
      return day ? `${day}.` : word;
    })
    .join(' ');
}

function readDays(text: string, year: number): { from: string; to: string } | null {
  const plain = plainDates(text);
  const DAY = String.raw`(\d{1,2})\.`;
  const MONTH = String.raw`\s*(\d{1,2})\.\s*(20\d\d)?`;
  const make = (day: string | undefined, month: string | undefined, said: string | undefined) => {
    const date = `${said ?? year}-${two(Number(month))}-${two(Number(day))}`;
    // The 31st of February is no day; the date must come back as it went in.
    return isDate(date) && addDays(date, 0) === date ? date : null;
  };
  const range = new RegExp(`(?<!\\d)${DAY}(?:${MONTH})?\\s*(?:bis|und)\\s*(?:zum\\s*|den\\s*|dem\\s*)?${DAY}${MONTH}`).exec(plain);
  if (range) {
    const [, first, month, firstYear, last, lastMonth, lastYear] = range;
    const from = make(first, month ?? lastMonth, firstYear ?? lastYear);
    const to = make(last, lastMonth, lastYear);
    // "und" joins two days in a row; other days are trips of their own.
    if (!from || !to || to < from || (/\bund\b/.test(range[0]) && addDays(from, 1) !== to)) return null;
    return { from, to };
  }
  const all = [...plain.matchAll(new RegExp(`(?<!\\d)${DAY}${MONTH}`, 'g'))];
  const [one] = all;
  if (!one || all.length > 1) return null;
  const from = make(one[1], one[2], one[3]);
  if (!from) return null;
  const nights = /(\d|ein|eine|zwei|drei|vier|fünf|sechs|sieben)\s+(tage|nächte|nacht)\b/i.exec(text);
  const count = nights ? (Number(nights[1]) || ['', 'ein', 'zwei', 'drei', 'vier', 'fünf', 'sechs', 'sieben'].indexOf((nights[1] as string).toLowerCase().replace('eine', 'ein'))) : 0;
  const length = !nights ? 0 : /tage/i.test(nights[2] as string) ? count - 1 : count;
  return { from, to: addDays(from, Math.max(0, length)) };
}

function readPlace(text: string): string | null {
  const words = text.replace(/[,;!?]/g, ' , ').replace(/\.(\s|$)/g, ' , ').split(/\s+/);
  for (let i = 0; i < words.length - 1; i++) {
    if (!/^(in|nach|bei)$/i.test(words[i] as string)) continue;
    const name: string[] = [];
    for (let j = i + 1; j < words.length; j++) {
      const word = words[j] as string;
      const next = words[j + 1] ?? '';
      if (/^\p{Lu}[\p{L}-]+$/u.test(word) && !NO_PLACE.test(word)) name.push(word);
      // "Frankfurt am Main"
      else if (name.length > 0 && PART_OF_PLACE.test(word) && /^(Main|Oder|Rhein|Neckar|See|Ruhr|Donau|Inn|Lech|Saale|Harz|Breisgau|Tauber|Aller)$/.test(next)) name.push(word);
      else break;
    }
    if (name.length > 0) return name.join(' ');
  }
  return null;
}

export interface ToldTrip {
  draft: Partial<Draft>;
  uses: ('km' | 'tickets' | 'hotel')[];
}

/** What a sentence says about a trip; null if it says nothing the form asks for. */
export function readTrip(text: string, year: number): ToldTrip | null {
  const draft: Partial<Draft> = {};
  const uses: ToldTrip['uses'] = [];
  const days = readDays(text, year);
  if (days) Object.assign(draft, days);
  const place = readPlace(text);
  if (place) draft.place = place;
  const reason = REASONS.exec(text)?.[1];
  if (reason) draft.purpose = reason[0]?.toUpperCase() + reason.slice(1).toLowerCase();

  const clock = /\bvon\s+(\d{1,2})(?:[:.](\d\d))?(?:\s*uhr)?\s+bis\s+(\d{1,2})(?:[:.](\d\d))?\s*uhr\b/i.exec(text);
  if (clock && Number(clock[1]) < 24 && Number(clock[3]) < 24) {
    Object.assign(draft, { hours: 'exact', fromTime: `${two(Number(clock[1]))}:${clock[2] ?? '00'}`, toTime: `${two(Number(clock[3]))}:${clock[4] ?? '00'}` });
  } else if (/\b(ganzen tag|(über|mehr als) (8|acht) stunden)\b/i.test(text)) draft.hours = 'long';

  // Each amount belongs to the words around it, up to the next comma or "und".
  const clauses: string[][] = [[]];
  for (const word of wordsOf(text.replace(/\b\d{1,2}\.\s*(\d{1,2}\.|\p{L}+)(20\d\d)?/gu, ' '))) {
    if (word === BREAK || word === 'und') clauses.push([]);
    else clauses.at(-1)?.push(word);
  }
  for (const words of clauses) {
    const said = words.join(' ');
    const { found } = readNumbers(words);
    const [number] = found;
    if (!number || found.length > 1 || /\b(ungefähr|etwa|circa|ca|rund)\b/.test(said)) continue;
    const byRail = /\b(bahn|zug|ticket|tickets|fahrkarte|flug|taxi|bus)\b/.test(said);
    // One way only, or driven by somebody else: the form asks.
    if (number.unit === 'km' && !byRail && !/\b(einfach|einfache|hinweg|firmenwagen|dienstwagen|mietwagen)\b/.test(said) && draft.km === undefined) {
      draft.km = number.value;
      uses.push('km');
    } else if (number.unit === 'euro' && /\b(hotel|übernachtung|unterkunft|pension)\b/.test(said) && draft.hotel === undefined) {
      draft.hotel = number.value;
      uses.push('hotel');
    } else if (number.unit === 'euro' && byRail && draft.tickets === undefined) {
      draft.tickets = number.value;
      uses.push('tickets');
    }
  }
  return Object.keys(draft).length > 0 ? { draft, uses } : null;
}

/** Well-known towns abroad that have no amount of their own; without them a trip to Vienna would count like one in Germany. */
const TOWNS: Record<string, string> = Object.fromEntries(
  Object.entries({
    Österreich: 'Wien Salzburg Graz Linz Innsbruck Bregenz Klagenfurt',
    Schweiz: 'Zürich Basel Luzern Lausanne Winterthur',
    Niederlande: 'Amsterdam Rotterdam Utrecht Eindhoven',
    Belgien: 'Brüssel Antwerpen Gent',
    Luxemburg: 'Luxemburg',
    Frankreich: 'Lyon Straßburg Marseille Nizza Toulouse',
    Italien: 'Bozen Verona Venedig Florenz Bologna Turin',
    Tschechien: 'Prag Brünn Pilsen',
    Dänemark: 'Kopenhagen Aarhus',
    Schweden: 'Stockholm Göteborg Malmö',
    Polen: 'Posen Stettin Kattowitz',
    Spanien: 'Valencia Sevilla Bilbao',
    Portugal: 'Lissabon Porto',
    Ungarn: 'Budapest',
    Irland: 'Dublin',
    Finnland: 'Helsinki',
    Norwegen: 'Oslo',
  }).flatMap(([country, towns]) => towns.split(' ').map((town) => [town.toLowerCase(), country])),
);

/** The entry of the official list for a place; '' if it lies abroad and the form has to ask where, null for Germany. */
export function abroad(place: string, options: { value: string; label: string }[]): string | null {
  const name = place.toLowerCase();
  const own = options.filter((option) => option.label.toLowerCase() === name || option.label.toLowerCase().split(', ')[1] === name);
  if (own.length === 1) return own[0]?.value ?? null;
  const country = TOWNS[name]?.toLowerCase() ?? name;
  const inside = options.filter((option) => option.label.toLowerCase().split(', ')[0] === country);
  if (inside.length === 0) return null;
  if (inside.length === 1) return inside[0]?.value ?? null;
  return (TOWNS[name] && inside.find((option) => option.value.endsWith('__im_uebrigen'))?.value) || '';
}

/** What was understood, to be read back: "12. bis 14. März", "Kassel", "240 km". */
export function partsTold({ draft }: ToldTrip): string[] {
  const { from, to, hours, place, purpose, km, tickets, hotel } = draft;
  const { form } = tt;
  return [
    from && to && showRange({ start: from, end: to }),
    hours === 'exact' && form.clock(draft.fromTime as string, draft.toTime as string),
    place,
    purpose,
    km && `${km} km`,
    tickets && form.toldTickets(tickets),
    hotel && form.toldHotel(hotel),
  ].filter((part): part is string => Boolean(part));
}
