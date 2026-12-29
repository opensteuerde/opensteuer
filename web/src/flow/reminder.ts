// What the case of another year said to a question, shown beside the empty field and never stored by itself.

import { toInput } from '../answers';
import { formValue } from '../form';
import { t } from '../texts';
import type { Assessment, Question } from '../types';

export interface Reminder {
  text: string;
  /** What the button writes into the field; null without a button. */
  draft: string | null;
  /** What the button says when it does more than repeat the text beside it. */
  action?: string;
}

export function reminderOf(assessment: Assessment, question: Question): Reminder | undefined {
  const value = assessment.previous?.values[question.key];
  // The days of another year say nothing about this one.
  if (!assessment.previous || value === undefined || question.type === 'days') return undefined;
  const { year } = assessment.previous;
  const shown = `${formValue(question, value).shown}${question.type === 'amount' ? '\u00a0€' : ''}`;
  const text = question.opening ? t.step.fromYear(year, shown) : year === assessment.year - 1 ? t.step.lastYear(shown) : t.step.inYear(year, shown);
  // The lines of a certificate are copied from the new certificate, never from last year.
  return { text, draft: question.screen.startsWith('cert_') ? null : toInput(question, value) };
}
