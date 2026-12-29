import { daysOf } from './car/days';
import { canonicalDecimal, formatMoneyPlain } from './money';
import { t } from './texts';
import type { Question } from './types';

export interface FormRow {
  key: string;
  label: string;
  value: string;
  copy: string;
  question: Question;
}

export interface FormGroup {
  annex: string;
  title: string;
  rows: FormRow[];
}

export interface StoredFact {
  key: string;
  value: boolean | string;
  origin: string;
}

/** Value as typed into the tax portal: German number format without the euro sign. */
export function formValue(question: Question, value: boolean | string): { shown: string; copy: string } {
  if (typeof value === 'boolean') return { shown: value ? t.why.yes : t.why.no, copy: value ? 'Ja' : 'Nein' };
  if (question.type === 'amount') {
    const text = formatMoneyPlain(value);
    return { shown: text, copy: text };
  }
  if (question.type === 'date') {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
    const text = m ? `${m[3]}.${m[2]}.${m[1]}` : value;
    return { shown: text, copy: text };
  }
  if (question.type === 'days') {
    const text = t.step.days(daysOf(value).length);
    return { shown: text, copy: text };
  }
  if (question.type === 'choice') {
    const label = question.options.find((o) => o.value === value)?.label ?? value;
    return { shown: label, copy: value };
  }
  if (question.type === 'checks') {
    const label = value.split(',').map((v) => question.options.find((o) => o.value === v)?.label ?? v).join(', ');
    return { shown: label, copy: label };
  }
  return { shown: value.replace('.', ','), copy: value.replace('.', ',') };
}

/** True when the fact says something the user did not leave at its default. */
export function isWorthShowing(question: Question, fact: StoredFact): boolean {
  if (['user', 'voice', 'assistant'].includes(fact.origin)) return true;
  if (question.default === null) return true;
  const stored = canonicalDecimal(String(fact.value));
  const standard = canonicalDecimal(String(question.default));
  if (stored !== null && standard !== null) return stored !== standard;
  return String(question.default) !== String(fact.value);
}

/** Groups by the form text of the catalogue ("Anlage N, Steuerklasse": annex first, then label). */
export function groupRows(rows: FormRow[]): FormGroup[] {
  const groups = new Map<string, FormGroup>();
  for (const row of rows) {
    const form = row.question.text?.form ?? '';
    const comma = form.indexOf(',');
    const annex = comma < 0 ? (form || t.form.ungrouped) : form.slice(0, comma).trim();
    const title = comma < 0 ? '' : form.slice(comma + 1).trim();
    const id = `${annex}|${title}`;
    const group = groups.get(id) ?? { annex, title, rows: [] };
    group.rows.push(row);
    groups.set(id, group);
  }
  return [...groups.values()].sort((a, b) => a.annex.localeCompare(b.annex, 'de') || a.title.localeCompare(b.title, 'de'));
}
