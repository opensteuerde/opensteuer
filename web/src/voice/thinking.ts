// A second pair of ears: what the fixed rules do not read completely goes to the model of the assistant, if there is one and it
// may see the case. The server reads every value from the person's own words and says which may count (assist/interview.py).
// Here both readings are put together; a value only the one or the other found is asked about.

import { draftsOf, isBlank, parseDraft, type Drafts } from '../flow/drafts';
import { request } from '../transport';
import type { Question } from '../types';
import { isDoubtful, leftOver } from './doubt';
import { wordsOf } from './numbers';
import { say } from './texts';
import type { Reading } from './understand';

/** What a sentence says: `sure` counts at once, `unsure` is asked about once. */
export interface Thought<A> {
  sure: A | null;
  unsure: A | null;
}

export interface Told {
  understood: boolean;
  answers: { key: string; value: boolean | string; sure: boolean }[];
  /** Numbers nobody found a question for. */
  unused: string[];
}

export interface Asked {
  /** The return the questions belong to. */
  id: number;
  /** The question that was read aloud; null after an open invitation. */
  question: Question | null;
  /** The open questions of the step, and of the steps that follow about the same. */
  screen: Question[];
  area: Question[];
}

/** Longer than that nobody waits in a conversation; then it goes on as without a model. */
export const PATIENCE_MS = 6000;
const SHORT = 8;
/** In a short sentence the rules say best what is missing; no model may calculate it either. */
const KNOWN = [say.wholeYear, say.notWholeYear, say.oneWay];
const MAX_CHARS = 1000;

/** Whether the rules leave something open that a model may find. */
export function isIncomplete({ question, screen }: Asked, text: string, reading: Reading): boolean {
  if (reading.kind === 'command') return false;
  if (!question) return true;
  const words = wordsOf(text).length;
  if (question.type === 'text' || words < 3) return false;
  if (reading.kind === 'unclear') return words > SHORT || !KNOWN.includes(reading.say);
  return words > SHORT * 2 || isDoubtful(question, text) || leftOver(text, screen) > 1;
}

async function ask({ id, question, screen, area }: Asked, sentence: string, signal: AbortSignal): Promise<Told | null> {
  const keys = (questions: Question[]) => questions.filter((q) => q.type !== 'text').map((q) => q.key);
  const response = await request('/assistant/sentence', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ assessment_id: id, sentence, screen: keys(screen), area: keys(area), asked: question?.key ?? null }),
    signal,
  });
  return response.ok ? ((await response.json()) as Told) : null;
}

/** Both readings as one. Null leaves the sentence to the rules. */
export function merge(rules: Drafts, told: Told | null, { question, screen, area }: Asked, text: string): Thought<Drafts> | null {
  if (!told?.understood) return null;
  const all = [...screen, ...area];
  const find = (key: string) => all.find((q) => q.key === key);
  const canonical = (q: Question, draft: Drafts[string]) => {
    const parsed = parseDraft(q, draft);
    return 'value' in parsed ? parsed.value : null;
  };
  const sure: Drafts = {};
  const unsure: Drafts = {};
  for (const answer of told.answers) {
    const q = find(answer.key);
    if (!q) continue;
    const draft = draftsOf([q], { [q.key]: answer.value })[q.key];
    if (isBlank(draft) || canonical(q, draft) === null) continue;
    const agrees = q.key in rules ? canonical(q, rules[q.key]) === canonical(q, draft) : null;
    const counts = agrees === null ? answer.sure : agrees && (answer.sure || !(question && isDoubtful(question, text)));
    (counts ? sure : unsure)[q.key] = draft;
  }
  for (const [key, draft] of Object.entries(rules)) if (!(key in sure) && !(key in unsure)) unsure[key] = draft;
  const some = (drafts: Drafts) => (Object.keys(drafts).length > 0 ? drafts : null);
  return some(sure) || some(unsure) ? { sure: some(sure), unsure: some(unsure) } : null;
}

/** Asks the model about a sentence the rules did not read completely. `doubted`: badly heard, so nothing counts at once. */
export async function think(asked: Asked, text: string, reading: Reading, doubted: boolean, signal: AbortSignal): Promise<Thought<Drafts> | null> {
  if (!isIncomplete(asked, text, reading) || text.length > MAX_CHARS) return null;
  const told = await ask(asked, text, AbortSignal.any([signal, AbortSignal.timeout(PATIENCE_MS)])).catch(() => null);
  const thought = merge(reading.kind === 'answer' ? reading.answer : {}, told, asked, text);
  if (!thought && !asked.question) return { sure: null, unsure: null };
  return thought && doubted ? { sure: null, unsure: { ...thought.sure, ...thought.unsure } } : thought;
}
