import { fromInput, toInput } from '../answers';
import { need } from '../conditions';
import type { Draft } from './QuestionField';
import { isRequired, MAX_FIELDS, type Case } from '../plan';
import { t } from '../texts';
import type { Question } from '../types';

export type Drafts = Record<string, Draft>;

export function draftsOf(questions: Question[], values: Case['values']): Drafts {
  return Object.fromEntries(
    questions.map((q) => {
      const stored = values[q.key];
      return [q.key, q.type === 'yes_no' ? (typeof stored === 'boolean' ? stored : undefined) : toInput(q, stored)];
    }),
  );
}

export const isBlank = (draft: Draft) => draft === undefined || (typeof draft === 'string' && draft.trim() === '');

/** The canonical value of one draft; null for an empty field, an error text for unreadable input. */
export function parseDraft(question: Question, draft: Draft): { value: boolean | string | null } | { error: string } {
  if (isBlank(draft)) return { value: null };
  if (typeof draft === 'boolean') return { value: draft };
  return fromInput(question, draft as string);
}

/** Stored facts with everything readable in the form on top, so follow-up questions appear while typing. */
export function mergedValues(questions: Question[], drafts: Drafts, values: Case['values']): Case['values'] {
  const merged = { ...values };
  for (const q of questions) {
    const parsed = parseDraft(q, drafts[q.key]);
    if (!('value' in parsed)) continue;
    if (parsed.value === null) delete merged[q.key];
    else merged[q.key] = parsed.value;
  }
  return merged;
}

/**
 * What is asked openly (every required question, then optional ones up to the limit, never a rare one) and what is
 * folded away. What another year had an amount for (`remembered`) is always open.
 */
export function arrange(questions: Question[], values: Case['values'], max = MAX_FIELDS, remembered: Case['values'] = {}): { open: Question[]; more: Question[] } {
  const visible = questions.filter((q) => need(q, values) !== 'hidden');
  const required = visible.filter((q) => isRequired(q, values) || need(q, values) === 'required');
  let free = max - required.length;
  const open: Question[] = [];
  const more: Question[] = [];
  for (const q of visible) {
    if (required.includes(q) || remembered[q.key] !== undefined) open.push(q);
    else if (free > 0 && !q.rare) {
      free -= 1;
      open.push(q);
    } else more.push(q);
  }
  return { open, more };
}

export interface Collected {
  changes: Record<string, boolean | string | null>;
  errors: Record<string, string>;
}

/**
 * What the form stores. `later` accepts gaps in required answers; `zero` stores 0 in every empty
 * required amount, which the button says before it is pressed.
 */
export function collect(questions: Question[], drafts: Drafts, values: Case['values'], mode: 'strict' | 'later' | 'zero'): Collected {
  const merged = mergedValues(questions, drafts, values);
  const changes: Collected['changes'] = {};
  const errors: Collected['errors'] = {};
  for (const q of questions) {
    if (need(q, merged) === 'hidden') continue;
    const parsed = parseDraft(q, drafts[q.key]);
    if ('error' in parsed) errors[q.key] = parsed.error;
    else if (parsed.value !== null) changes[q.key] = parsed.value;
    else if (mode === 'zero' && q.type === 'amount' && isRequired(q, merged)) changes[q.key] = '0';
    else if (mode !== 'later' && isRequired(q, merged)) errors[q.key] = t.errors.required;
    else changes[q.key] = null;
  }
  return { changes, errors };
}
