// What somebody said, as an answer to the question asked. Plain rules without a model: one clear reading or none. An answer is
// a draft like a typed one and passes the same check (flow/drafts.ts); it only counts after the person has confirmed it.

import { parseDraft, type Drafts } from '../flow/drafts';
import type { Draft } from '../flow/QuestionField';
import type { Question } from '../types';
import { BREAK, readInteger, readNumbers, readOrdinal, readRun, unitOf, wordsOf, type Spoken, type Unit } from './numbers';
import { say } from './texts';

export type Command = 'unknown' | 'skip' | 'back' | 'repeat' | 'explain' | 'type' | 'pause';

export type Reading<A = Drafts> =
  | { kind: 'answer'; answer: A }
  | { kind: 'command'; command: Command }
  /** `say` tells what is needed instead. */
  | { kind: 'unclear'; say: string };

const unclear = (text: string): { kind: 'unclear'; say: string } => ({ kind: 'unclear', say: text });

const FILLERS = /^(äh+m?|ehm?|öh+m?|hm+|also|na|naja|tja|bitte|mal|eigentlich|das|ich|es|okay|ok|so|dann|jetzt|gerade|grad|batzi)$/;
const plain = (words: string[]) => words.filter((w) => w !== BREAK && !FILLERS.test(w)).join(' ');

const COMMANDS: [Command, RegExp][] = [
  ['unknown', /^(da )?(weiss( nicht| (ich )?(leider )?nicht( genau| mehr| so genau| auswendig)?)|weiss leider nicht|keine ahnung|(habe )?keinen? (ahnung|plan|schimmer)|(bin|da bin) (mir )?(nicht|un) ?sicher|kann nicht sagen|müsste nachsehen|müsste nachschauen)$/],
  ['skip', /^((frage )?überspringe?n?( die)?( frage)?|überspring( die)?( frage)?|(zur )?nächsten? frage|weiter|später|lass uns weitermachen|frage auslassen|auslassen)$/],
  ['back', /^((geh |gehe )?(noch )?(einen schritt |eine frage )?zurück|(zur )?vorherigen? frage|(die )?frage davor|korrigieren|(nein )*(ist |war |hast (du |mich |du mich )?)?(leider )?falsch( verstanden| notiert)?)$/],
  ['repeat', /^(wiederhole?n?( die)?( frage)?|(die )?frage wiederholen|(sag |frag )?(noch|nochmal|nochmals|noch einmal)( sagen| fragen| vorlesen)?|wie bitte|was|wie|nicht verstanden|habe nicht verstanden|was war die frage)$/],
  ['explain', /^((kannst du |könntest du )?(mir )?erklär(e|en|ung)?( mir)?( die frage| genauer)?|wie ist gemeint|verstehe (die frage |ich )?nicht|hilfe|hilf mir|wo (steht|finde)( denn)?|mehr dazu)$/],
  ['type', /^(will |möchte |lieber )*(selbst |selber )?(tippen|eintippen|schreiben|eingeben)$/],
  ['pause', /^(pause|stopp?|halt|warte( kurz)?|moment|einen moment|kurze pause|mach pause|aufhören|sei still|ruhe)$/],
];

/** A wish about the conversation itself. Only the whole sentence counts: "hin und zurück" is no wish to go back. */
export function readCommand(text: string): Command | null {
  const said = plain(wordsOf(text));
  return COMMANDS.find(([, words]) => words.test(said))?.[0] ?? null;
}

const YES = /^(ja|jo|jop|jep|jepp|jup|joa|jawohl|jaja|yes|genau|stimmt|richtig|korrekt|klar|natürlich|selbstverständlich|sicher|passt|logisch|einverstanden|exakt)$/;
const NO = /^(nein|nö|nee|ne|nicht|nie|niemals|falsch|keine?s?n?|keineswegs|quatsch|stopp)$/;
const DENIES = /^(nein|nö|nee|nicht|nie|niemals|keine?[snmr]?|falsch|keineswegs)$/;
const UNSURE = /^(vielleicht|glaube?|wahrscheinlich|vermutlich|eventuell|manchmal|teilweise|teils|eher|möglicherweise|jein|bisschen|selten|halb|fast|oder|aber|ausser|kommt|meistens|meist|denke|schätze|jemals)$/;

/** Yes or no in everyday words; null for anything in between. */
export function readYesNo(text: string): boolean | null {
  const words = wordsOf(text).filter((w) => w !== BREAK && !FILLERS.test(w) && w !== 'schon');
  if (words.length === 0 || words.some((w) => UNSURE.test(w))) return null;
  const said = words.join(' ');
  if (/^(auf (gar )?keinen fall|(leider |ganz und |gar |überhaupt |habe? |hatte |war |bin |trifft |stimmt |ist )*nicht( (zu|der fall|richtig|so|gehabt|gemacht))?|(habe? |hatte )?keine?[sn]?|noch nie)$/.test(said)) return false;
  if (/^(auf jeden fall|habe?|hatte|bin|war|trifft zu|ist (richtig|so|korrekt)|(aber )?sicher|ganz genau|sehr gut|perfekt|gut)$/.test(said)) return true;
  const first = words[0] as string;
  const denied = words.some((w) => DENIES.test(w));
  if (YES.test(first)) return denied ? null : true;
  if (NO.test(first) && first !== 'nicht' && !/^keine/.test(first)) return words.some((w) => YES.test(w)) || (words.includes('doch') && !words.includes('nicht')) ? null : false;
  return null;
}

/** Whether a sentence begins by refusing, and what comes after it: "nein, 20 Kilometer". */
export function afterNo(text: string): string | null {
  const rest = /^\s*(?:äh+m?[, ]*)?(?:nein|nö|nee|falsch|stimmt nicht|das stimmt nicht|nicht richtig)(?!\p{L})[\s,.:!-]*(?:(?:das|es) (?:sind|ist|war|waren)|sondern)?\s*(.+)$/iu.exec(text)?.[1];
  return rest?.trim() ? rest : null;
}

/** What follows a yes: "ja, 20 Kilometer". */
export function afterYes(text: string): string | null {
  const rest = /^\s*(?:(?:ja|jo|genau|stimmt|richtig)(?!\p{L})[\s,.:!-]*)+(.+)$/iu.exec(text)?.[1];
  return rest?.trim() ? rest : null;
}

/** What somebody wants to correct: "zurück zu den Kilometern", "das Datum stimmt nicht"; the words that name it. */
export function readPlace(text: string): string[] | null {
  const words = wordsOf(text).filter((w) => w !== BREAK);
  const said = words.join(' ');
  const named = /^(?:(?:ich will|ich möchte|lass uns|geh|gehen wir|bitte|noch ?mal|nochmal|korrigiere?) )*(?:zurück|nochmal|noch mal)?(?: ?noch ?mal)? ?(?:zu[rm]|(?:zu|korrigiere?|ändere?) (?:der|die|das|den|dem|meinen?|meinem|meiner)) (.+?)(?: ändern| korrigieren| zurück)?$/.exec(said)?.[1] ?? /^(?:nein )?(?:der|die|das|den|dem|meine?) (.+?) (?:stimmt|stimmen|ist|sind|war|waren) (?:noch |so |leider )*(?:nicht(?: richtig)?|falsch|verkehrt)$/.exec(said)?.[1];
  return named ? named.split(' ') : null;
}

const KINDS: [RegExp, (q: Question) => boolean][] = [
  [/^(datum|geburtsdatum|geburtstag)$/, (q) => q.type === 'date'],
  [/^(betrag|summe)$/, (q) => q.type === 'amount'],
];

/** The one question these words name; null when it is none or more than one. */
export function questionNamed(words: string[], questions: Question[]): Question | null {
  const byKind = questions.filter((q) => words.some((w) => KINDS.some(([word, fits]) => word.test(w) && fits(q)) || (unitOf(w) !== null && unitOf(w) === expectedUnit(q))));
  if (byKind.length === 1) return byKind[0] as Question;
  const pool = byKind.length > 1 ? byKind : questions;
  const named = pool.filter((q) => words.some((w) => w.length > 4 && [...nameWords(q)].some((x) => same(w, x))));
  return named.length === 1 ? (named[0] as Question) : null;
}

// -- numbers ---------------------------------------------------------------------------------------------------------

/** What the question counts: from its own sentence, else from the name of the answer. */
export function expectedUnit(question: Question): Unit | null {
  if (question.type === 'amount') return 'euro';
  if (question.type !== 'number') return null;
  const asked = wordsOf(question.text?.question ?? '');
  const how = asked.findIndex((w) => /^(viele?[nr]?|welche[mnrs]?)$/.test(w));
  for (const word of how < 0 ? [] : asked.slice(how + 1, how + 4)) {
    const unit = unitOf(word);
    if (unit) return unit;
  }
  const name = question.key.slice(question.key.lastIndexOf('.') + 1);
  return /_km$/.test(name) ? 'km' : /_days$|^days/.test(name) ? 'days' : /_months$/.test(name) ? 'months' : /percent|_share$/.test(name) ? 'percent' : null;
}

/** An amount "per month" is no answer to a question about the year. */
const PERIODS = [
  /\b(am|pro|je|jeden|ein) tag\b|\btäglich/,
  /\b(die|pro|je|jede|in der|einer) woche\b|\bwöchentlich/,
  /\b(im|pro|je|jeden|einen) monat\b|\bmonatlich/,
];
// Between blanks, because \b does not know umlauts.
const VAGUE = / (über|unter|mehr als|weniger als|mindestens|wenigstens|höchstens|maximal|bis|fast|knapp|zwischen|beinahe|oder|nicht ganz|rund um|jeweils|jedes mal|jeweilige) /;
const NOTHING = /^((gar|überhaupt) )?(keine?[nr]?|nichts|nix|nie|niemals|garnichts|null)( (einzige[nrs]?|\p{L}+))?$/u;

const nameWords = (q: Question) => new Set(wordsOf(`${q.text?.label ?? ''} ${q.text?.question ?? ''}`).filter((w) => w.length > 4 && !unitOf(w)));

/** The one question the words beside a number name, `current` when they name none of the others; null when it is open. */
function topicOf(words: string[], candidates: Question[], current: Question | undefined): Question | null {
  const names = candidates.map(nameWords);
  const named = candidates.filter((_, i) => words.some((w) => names[i]?.has(w) && names.every((other, j) => j === i || !other.has(w))));
  if (named.length > 1) return null;
  return named[0] ?? current ?? (candidates.length === 1 ? (candidates[0] as Question) : null);
}

function readNumber(question: Question, others: Question[], text: string): Reading {
  const said = text.replace(/\boder so\b/gi, ' ').replace(/^.*\bsondern\b/i, '');
  const words = wordsOf(said);
  const joined = words.join(' ');
  const own = expectedUnit(question);
  const asked = wordsOf(`${question.text?.question ?? ''} ${question.text?.hint ?? ''}`).join(' ');
  const period = PERIODS.find((pattern) => pattern.test(joined));
  if (period && (!period.test(asked) || /\bim jahr\b/.test(asked))) return unclear(say.wholeYear);
  if (/\b(im|pro) jahr\b(?! \d)|\bjährlich/.test(joined) && own === 'euro' && PERIODS.some((pattern) => pattern.test(asked))) return unclear(say.notWholeYear);
  if (own === 'km' && /\bhin und (her|zurück)\b|\bbeide\b/.test(joined) && !/hin und zurück/.test(asked)) return unclear(say.oneWay);
  const { found: all, odd } = readNumbers(words);
  if (all.length === 0 && !odd && NOTHING.test(plain(words))) return finish({ [question.key]: '0' }, [question]);
  // "im Jahr 2025 waren es 300 Euro"
  const found = all.length > 1 ? all.filter((n) => !(words[n.from - 1] === 'jahr' && /^(19|20)\d\d$/.test(n.value))) : all;
  if (odd || VAGUE.test(` ${joined} `)) return unclear(found.length > 1 ? say.oneNumber : say.exactNumber);
  if (found.length === 0) return unclear(own === 'euro' ? say.needAmount : say.needNumber);
  if (/\b(nein|nicht|kein\p{L}*|doch)\b/u.test(joined)) return unclear(say.oneNumber);

  const numeric = [question, ...others].filter((q) => q.type === 'amount' || q.type === 'number');
  const answer: Drafts = {};
  const used: Question[] = [];
  for (const [i, number] of found.entries()) {
    const near = clause(words, found, i);
    const fits = (q: Question) => number.unit === null || expectedUnit(q) === number.unit;
    // Without a unit a second number could be anything.
    if (found.length > 1 && number.unit === null) return unclear(say.oneNumber);
    const candidates = numeric.filter(fits);
    if (candidates.length === 0) return unclear(!own ? say.needNumber : found.some((n) => n.unit === own) ? say.oneNumber : say.otherUnit(own));
    const sameUnit = found.filter((n) => n.unit === number.unit).length > 1;
    const target = topicOf(near, candidates, !sameUnit && candidates.includes(question) ? question : undefined);
    // A bare number belongs to the question asked, whatever else the sentence mentions.
    if (!target || used.includes(target) || (number.unit === null && target !== question)) return unclear(say.oneNumber);
    used.push(target);
    answer[target.key] = number.value;
  }
  return finish(answer, used);
}

/** The words that belong to one number: its part of the sentence, where every part holds only one. */
function clause(words: string[], found: Spoken[], index: number): string[] {
  const own = found[index] as Spoken;
  if (found.length === 1) return words;
  const isEnd = (word: string | undefined) => word === BREAK || word === 'und';
  let from = own.from;
  while (from > 0 && !isEnd(words[from - 1]) && !found.some((n) => n !== own && n.to === from)) from--;
  let to = own.to;
  while (to < words.length && !isEnd(words[to]) && !found.some((n) => n !== own && n.from === to)) to++;
  return words.slice(from, to);
}

/** The same check as for typed answers. */
function finish(answer: Drafts, questions: Question[]): Reading {
  for (const q of questions) {
    const parsed = parseDraft(q, answer[q.key] as Draft);
    if ('error' in parsed) return unclear(parsed.error);
  }
  return { kind: 'answer', answer };
}

// -- dates -----------------------------------------------------------------------------------------------------------

const MONTHS: RegExp[] = [/^(januar|jänner|jan)$/, /^(februar|feber|feb)$/, /^(märz|maerz|mrz)$/, /^(april|apr)$/, /^mai$/, /^(juni|juno|jun)$/, /^(juli|julei|jul)$/, /^(august|aug)$/, /^(september|sept|sep)$/, /^(oktober|okt)$/, /^(november|nov)$/, /^(dezember|dez)$/];
export const monthOf = (word: string) => MONTHS.findIndex((m) => m.test(word)) + 1;

function readDate(question: Question, text: string, year: number, today: Date): Reading {
  const compact = text.replace(/(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*(\d{4}|\d{2})(?!\d)/, ' $1 $2 $3 ').replace(/(\d{4})-(\d{2})-(\d{2})/, ' $3 $2 $1 ');
  // A full stop behind a number belongs to it: "15. März".
  const words = wordsOf(compact.replace(/(\d)\.(?=\s|$)/g, '$1')).filter((w) => w !== BREAK && !/^(am|im|den|der|dem|des|jahr|jahre|vom|seit|ab|bis|zum|geboren|bin|war|wurde|monats|tag|monat)$/.test(w) && !FILLERS.test(w));
  const parts: number[] = [];
  let named = false;
  for (let i = 0; i < words.length; ) {
    const word = words[i] as string;
    const month = monthOf(word);
    if (month) {
      if (parts.length !== 1) return unclear(say.needDate);
      parts.push(month);
      named = true;
      i++;
      continue;
    }
    if (/^\d+$/.test(word)) {
      parts.push(Number(word));
      i++;
      continue;
    }
    // Day and month are said as ordinals, the year as a number of one or several words.
    const ordinal = parts.length < 2 ? readOrdinal(word) : null;
    if (ordinal) {
      parts.push(ordinal);
      i++;
      continue;
    }
    const run = readRun(words, i);
    if (run) {
      parts.push(run.value);
      i = run.to;
      continue;
    }
    return unclear(say.needDate);
  }
  if (parts.length === 1 && String(parts[0]).length === 8) parts.splice(0, 1, ...[0, 2, 4].map((at) => Number(String(parts[0]).slice(at, at === 4 ? 8 : at + 2))));
  const [day, month] = parts as [number, number];
  let full = parts[2] ?? -1;
  if (parts.length !== 3 || (!named && month > 12)) return unclear(say.needDate);
  const born = /birth_date$/.test(question.key);
  const adult = born && question.entity === 'taxpayer';
  if (full >= 0 && full < 100) {
    full += full > year % 100 ? 1900 : 2000;
    if (adult && full > year - 16) return unclear(say.wholeDate);
  }
  const draft = `${String(day).padStart(2, '0')}.${String(month).padStart(2, '0')}.${full}`;
  const checked = finish({ [question.key]: draft }, [question]);
  if (checked.kind !== 'answer') return unclear(say.needDate);
  const date = new Date(full, month - 1, day);
  if (full < 1900 || (born && date > today) || full > year + 1 || (adult && (full > year - 14 || full < year - 115))) return unclear(say.oddDate);
  return checked;
}

// -- choices ---------------------------------------------------------------------------------------------------------

export interface Option {
  value: string;
  label: string;
  /** Further words that belong to it, such as the examples on a tile. */
  more?: string;
}

const SMALL_WORDS = /^(der|die|das|den|dem|des|ein|eine|einen|einem|einer|in|im|am|an|auf|aus|zu|zur|zum|von|vom|mit|für|und|oder|auch|ich|du|er|sie|es|wir|bin|ist|war|sind|habe?|hatte|hab|wohne|gewohnt|komme|mein|meine|meinem|meiner|nur|etwa|zum|beispiel|bei|steuerklasse|klasse|nehme|nimm|trifft|gerne?|noch|dazu)$/;
/** Everyday names of what the lists call differently. */
const SYNONYMS: Record<string, string> = {
  nrw: 'nordrhein westfalen', bawü: 'baden württemberg', schwaben: '', meckpomm: 'mecklenburg vorpommern', mv: 'mecklenburg vorpommern', protestantisch: 'evangelisch', lutherisch: 'evangelisch',
  usa: 'vereinigte staaten', amerika: 'vereinigte staaten', england: 'vereinigtes königreich', grossbritannien: 'vereinigtes königreich', holland: 'niederlande', tschechien: 'tschechische republik',
  diesel: 'benzin', benziner: 'benzin', elektro: 'strom', elektrisch: 'strom', elektroauto: 'strom', plugin: 'hybrid', dienstwagen: 'firmenwagen', privatwagen: 'privaten auto',
  homeoffice: 'hause', arbeitsweg: 'weg arbeit', fahrtweg: 'weg arbeit', pendeln: 'weg arbeit', arbeitsmittel: 'laptop',
  // Roman numbers, as some recognisers write the tax class.
  i: '1', ii: '2', iii: '3', iv: '4', v: '5', vi: '6',
};

function contentOf(text: string, synonyms = false): string[] {
  const words = wordsOf(text).filter((w) => w !== BREAK);
  return words
    .flatMap((w) => (synonyms && SYNONYMS[w] !== undefined ? (SYNONYMS[w] as string).split(' ') : [w]))
    .filter((w) => w && !FILLERS.test(w) && !SMALL_WORDS.test(w))
    .map((w) => String(readInteger(w) ?? w));
}

/** Endings may differ, short words may not. */
const same = (a: string, b: string) => a === b || (a.length > 4 && b.length > 4 && (a.startsWith(b.slice(0, Math.max(5, b.length - 2))) || b.startsWith(a.slice(0, Math.max(5, a.length - 2)))));
const inside = (words: string[], all: string[]) => words.every((w) => all.some((x) => same(w, x)));

/** The one option somebody means, `several` when more than one fits. */
export function readChoice(options: Option[], text: string): string | 'several' | null {
  if (wordsOf(text).some((w) => UNSURE.test(w) && w !== 'oder')) return null;
  for (const synonyms of [false, true]) {
    const said = contentOf(text, synonyms);
    if (said.length === 0) continue;
    const labels = options.map((o) => contentOf(o.label));
    const literal = options.filter((_, i) => labels[i]?.join(' ') === said.join(' '));
    if (literal.length === 1) return (literal[0] as Option).value;
    const exact = options.filter((_, i) => inside(said, labels[i] as string[]) && inside(labels[i] as string[], said));
    if (exact.length === 1) return (exact[0] as Option).value;
    const partly = options.filter((_, i) => inside(said, labels[i] as string[]));
    if (partly.length === 1) return (partly[0] as Option).value;
    if (partly.length > 1) return 'several';
    // The label within a longer sentence, unless something in it is denied.
    const denied = said.some((w) => DENIES.test(w));
    const held = denied ? [] : options.filter((_, i) => (labels[i] as string[]).length > 0 && inside(labels[i] as string[], said));
    if (held.length > 0) return held.length === 1 ? (held[0] as Option).value : 'several';
    const more = denied ? [] : options.filter((o) => o.more && inside(said, contentOf(`${o.label} ${o.more}`)));
    if (more.length > 0) return more.length === 1 ? (more[0] as Option).value : 'several';
  }
  // The options are shown with numbers: "das zweite", "Nummer drei".
  const place = /^(?:(?:der|die|das)\s+)?(?:(?:nummer|antwort|punkt)\s+)?(\S+)$/.exec(wordsOf(text).join(' '))?.[1];
  const at = place === undefined ? null : (readOrdinal(place) ?? (/^\d$/.test(place) ? Number(place) : readInteger(place)));
  const numbered = options.length <= 9 && !options.some((o) => /\d/.test(o.label));
  return at && numbered && options[at - 1] ? (options[at - 1] as Option).value : null;
}

const NONE_OF_IT = /^((davon )?(trifft )?(nichts|keine?[sr]?)( davon| von (allem|denen))?( (trifft )?zu)?|nein( danke)?|nichts weiter|weiter nichts|fertig|nö|nee|gar nichts)$/;

/** Several points of a list. An empty list means "none of this". */
export function readSeveral(options: Option[], text: string): string[] | null {
  if (NONE_OF_IT.test(plain(wordsOf(text)))) return [];
  const parts = text.split(/,|\bund\b|\bsowie\b|\bauch\b/i).filter((p) => contentOf(p).length > 0);
  const found = parts.map((p) => readChoice(options, p));
  if (parts.length > 1 && found.every((f) => f && f !== 'several')) return [...new Set(found as string[])];
  const whole = readChoice(options, text);
  if (!whole || whole === 'several') return null;
  // One point recognised among several said would drop the others.
  const label = options.find((o) => o.value === whole)?.label ?? '';
  return parts.length <= 1 || inside(contentOf(text), contentOf(label)) ? [whole] : null;
}

function choose(question: Question, text: string): Reading {
  const { options, key } = question;
  if (question.type === 'checks') {
    const several = readSeveral(options.filter((o) => o.value !== 'none'), text);
    const none = options.some((o) => o.value === 'none');
    if (!several || (several.length === 0 && !none)) return unclear(say.needChoice);
    return { kind: 'answer', answer: { [key]: several.length === 0 ? 'none' : options.map((o) => o.value).filter((v) => several.includes(v)).join(',') } };
  }
  const found = readChoice(options, text);
  if (found === null || found === 'several') return unclear(found ? say.severalChoices : say.needChoice);
  return { kind: 'answer', answer: { [key]: found } };
}

// -- names -----------------------------------------------------------------------------------------------------------

/** A name is taken as it was written down, without the sentence around it. */
export function readName(text: string): string | null {
  const name = text
    .trim()
    .replace(/[.!?]+$/, '')
    .replace(/^(?:äh+m?[, ]+)?(?:ich (?:arbeite|war|bin) (?:bei|für)(?: der| dem)?|(?:mein arbeitgeber|die firma|es|sie|er|das kind|mein sohn|meine tochter) (?:ist|heißt|heisst)(?: die| der)?|bei(?: der| dem)?|das ist(?: die| der)?)\s+/i, '')
    .trim();
  return name.length > 1 && name.length <= 80 ? name : null;
}

// -- all together ----------------------------------------------------------------------------------------------------

/**
 * `others` are open questions of the same step; a second number goes there only when its unit or a word names one of them.
 */
export function understand(question: Question, others: Question[], text: string, year: number, today = new Date()): Reading {
  if (question.type === 'yes_no') {
    const command = readCommand(text);
    if (command) return { kind: 'command', command };
    const yes = readYesNo(text);
    return yes === null ? unclear(say.needYesNo) : { kind: 'answer', answer: { [question.key]: yes } };
  }
  const command = readCommand(text);
  if (command) {
    const unknown = question.options.find((o) => o.value === 'unknown');
    return command === 'unknown' && unknown ? { kind: 'answer', answer: { [question.key]: unknown.value } } : { kind: 'command', command };
  }
  if (question.type === 'choice' || question.type === 'checks') return choose(question, text);
  if (question.type === 'date') return readDate(question, text, year, today);
  if (question.type === 'text') {
    const name = readName(text);
    return name ? { kind: 'answer', answer: { [question.key]: name } } : unclear(say.needName);
  }
  const month = question.month || /_month$/.test(question.key) ? wordsOf(text).map(monthOf).filter(Boolean) : [];
  if (month.length === 1) return finish({ [question.key]: String(month[0]) }, [question]);
  return readNumber(question, others, text);
}
