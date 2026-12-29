// The conductor: what is said around a question. It only links sentences; which question comes next, what counts as an answer
// and what is stored stays with the plan and the flow.

import type { Draft } from '../flow/QuestionField';
import type { Question } from '../types';
import { phrases } from './phrases';

export interface Place {
  /** Area of life; a new one gets a sentence of its own. */
  group?: string;
  /** Name of the step, for "Wir waren bei". */
  name: string;
  /** Whom the step is about, if it may be said. */
  about?: string | null;
  tip?: string | null;
  /** Something of this case was answered before today. */
  begun: boolean;
}

/** At most three names; more nobody remembers. */
const listed = (names: string[]) => (names.length > 3 ? [...names.slice(0, 3), 'weitere Punkte'] : names).join(', ').replace(/, ([^,]*)$/, ' und $1');

export class Script {
  private turns: Record<string, number> = {};
  private last: { group?: string; about?: string | null } | null = null;
  private tipFor: string | undefined;
  private answered = false;
  private away = false;
  private hand: string | null = null;
  /** The last answer, for the beginning of the next question. */
  private echo = '';
  private aside = '';
  private case: number | null = null;
  /** Whether the question that is open now began with the answer before. */
  repeated = false;
  /** The questions of that answer. */
  recent: Question[] = [];
  /** Answers that were told before their question came. */
  readonly early = new Map<string, Draft>();
  /** Steps that began with an open invitation. */
  readonly invited = new Set<string>();

  /** The next sentence of a kind; none comes twice before all had their turn. */
  pick(kind: string, sentences: string[]): string {
    const turn = this.turns[kind] ?? 0;
    this.turns[kind] = turn + 1;
    return sentences[turn % sentences.length] ?? '';
  }

  /** An answer was confirmed and taken. */
  stored(): void {
    this.answered = true;
  }

  /** What was told belongs to one return; another one begins empty. */
  enter(id: number): void {
    if (this.case === id) return;
    this.case = id;
    this.recent = [];
    this.early.clear();
    this.invited.clear();
  }

  /** An answer that counted without being asked about. */
  took(value: string): void {
    this.echo = value;
  }

  /** The same said at once, because the question stays. A "nein" after it means this answer. */
  taken(value: string): string {
    this.repeated = true;
    return this.pick('took', phrases.took).replace('{}', () => value);
  }

  /** A sentence of its own in front of the next question. */
  announce(sentence: string): void {
    this.aside = sentence;
  }

  /** The person went on by hand; whoever comes back hears where they were. */
  pause(): void {
    this.away = this.last !== null;
  }

  /** Whether a sentence for the hands is new; on two pages in a row it is said once. */
  fresh(sentence: string): boolean {
    const known = this.hand === sentence;
    this.hand = sentence;
    this.echo = '';
    this.repeated = false;
    return !known;
  }

  /** What comes before a question. */
  before(place: Place): string {
    const { last } = this;
    this.hand = null;
    this.repeated = false;
    const said: string[] = [];
    if (!last) said.push(...(place.begun ? [phrases.greetingBack, phrases.place(place.name)] : [phrases.greeting, phrases.way]));
    else if (this.away) said.push(phrases.place(place.name));
    else {
      if (this.answered && this.echo) said.push(this.taken(this.echo));
      else if (this.aside) said.push(this.aside);
      else if (this.answered) said.push(this.acknowledge());
      if (last.group !== place.group && place.group) said.push(this.pick(place.group, phrases.areas[place.group] ?? []));
    }
    if (place.about && place.about !== last?.about) said.push(phrases.about(place.about));
    // One tip per area is enough to listen to; all of them are on the screen.
    if (place.tip && place.group !== this.tipFor && last) {
      said.push(phrases.tip(place.tip));
      this.tipFor = place.group;
    }
    this.last = { group: place.group, about: place.about ?? last?.about };
    this.answered = this.away = false;
    this.echo = this.aside = '';
    return said.filter(Boolean).join(' ');
  }

  /** Every other answer: always would sound like a machine. */
  private acknowledge(): string {
    this.turns.answers = (this.turns.answers ?? 0) + 1;
    return this.turns.answers % 2 === 1 ? this.pick('stored', phrases.stored) : '';
  }

  /** The question whether something was understood; without a value it only stands on the screen. */
  check(value: string, many: boolean): string {
    if (!value) return phrases.onScreen;
    if (/^(ja|nein|nichts davon)$/i.test(value)) {
      const sentence = this.pick('plain', phrases.plain).replace('{}', value.toLowerCase());
      return sentence.charAt(0).toUpperCase() + sentence.slice(1);
    }
    return this.pick(many ? 'many' : 'one', many ? phrases.many : phrases.one).replace('{}', () => value);
  }
}

export interface Outcome {
  blocked: boolean;
  /** Names of the steps that are still open. */
  open: string[];
  sign: number;
  /** Without its sign, as money is shown. */
  amount: string | null;
  preliminary: boolean;
}

/** The end of the conversation, with the amount of the engine and nothing of its own. */
export function ending({ blocked, open, sign, amount, preliminary }: Outcome): string {
  if (blocked) return phrases.end.blocked;
  if (open.length > 0) return phrases.end.open(listed([...new Set(open)]));
  if (amount === null) return phrases.end.blocked;
  const result = sign < 0 ? phrases.end.refund(amount) : sign > 0 ? phrases.end.payment(amount) : phrases.end.zero;
  return preliminary ? `${result} ${phrases.end.preliminary}` : result;
}
