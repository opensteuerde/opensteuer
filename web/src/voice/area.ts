// What one free sentence may answer beside the question that was read aloud: the open questions of the step, and those of the
// steps that follow about the same person, employer or child.

import { arrange, isBlank, parseDraft, type Drafts } from '../flow/drafts';
import type { Case, FieldsStep, Step } from '../plan';
import type { Question } from '../types';
import { isDoubtful } from './doubt';
import { readNumbers, wordsOf } from './numbers';
import { understand } from './understand';

/** Names and long lists are not told in passing. */
const TOLD = ['number', 'amount', 'yes_no', 'choice', 'date'];
/** With fewer open questions the invitation would be longer than the answers. */
const WORTH_TELLING = 3;
/** The model gets a dozen questions at most; those of this step come first. */
const MAX_AREA = 9;

export const canBeTold = (q: Question) => TOLD.includes(q.type);
export const isPrinted = (screen: string) => screen.startsWith('cert_') || screen === 'capital';

/** Open questions of the later steps about the same, as far as they may be spoken about. */
export function laterQuestions(c: Case, steps: Step[], step: FieldsStep, early: ReadonlyMap<string, unknown>, mayAsk: (q: Question) => boolean): Question[] {
  if (step.newSource || step.newChild) return [];
  return steps
    .slice(steps.findIndex((s) => s.id === step.id) + 1)
    .flatMap((s) => (s.kind === 'fields' && s.group === step.group && s.owner === step.owner && s.unit === step.unit && !isPrinted(s.screen) && !c.assessment.interview.seen?.includes(s.id) ? arrange(s.questions, c.values).open : []))
    .filter((q) => canBeTold(q) && c.values[q.key] === undefined && !early.has(q.key) && mayAsk(q))
    .slice(0, MAX_AREA);
}

/** Whether a step begins with an open invitation. */
export const isWorthTelling = (questions: Question[]) => questions.filter(canBeTold).length >= WORTH_TELLING;

/**
 * "Nein, 20 Kilometer" after the next question has begun: the answer to one of the `recent` questions, if it can only be meant
 * for them. Null for anything that may belong to the question asked.
 */
export function readCorrection(recent: Question[], current: Question | null, text: string, year: number): Drafts | null {
  const asked = recent.filter((q) => q.type !== 'yes_no' && q.type !== 'text');
  if (!text.trim() || asked.length === 0 || asked.some((q) => isDoubtful(q, text))) return null;
  const { found } = readNumbers(wordsOf(text));
  const named = found.length > 0 && found.every((n) => n.unit !== null);
  // Without a unit it could be one of several answers, and beside a no a choice could be meant for the question asked.
  if (!named && (asked.length > 1 || current?.type === 'yes_no')) return null;
  const readings = asked.map((q) => understand(q, asked.filter((other) => other !== q), text, year));
  const [first] = readings;
  if (first?.kind !== 'answer' || readings.some((r) => r.kind !== 'answer' || JSON.stringify(r.answer) !== JSON.stringify(first.answer))) return null;
  return first.answer;
}

/** Answers as they are stored. */
export function valuesOf(questions: Question[], answer: Drafts): Record<string, boolean | string> {
  return Object.fromEntries(
    questions.flatMap((q) => {
      const parsed = q.key in answer && !isBlank(answer[q.key]) ? parseDraft(q, answer[q.key]) : null;
      return parsed && 'value' in parsed && parsed.value !== null ? [[q.key, parsed.value]] : [];
    }),
  );
}
