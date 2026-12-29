// How an understood answer is shown and read back before it counts.

import type { Draft } from '../flow/QuestionField';
import { parseDraft } from '../flow/drafts';
import { formatMoneyPlain } from '../money';
import { t } from '../texts';
import type { Question } from '../types';
import { expectedUnit } from './understand';
import type { Unit } from './numbers';

/** One and several of it. */
const COUNTED: Record<Exclude<Unit, 'euro'>, [string, string]> = {
  km: ['Kilometer', 'Kilometer'], days: ['Tag', 'Tage'], weeks: ['Woche', 'Wochen'], months: ['Monat', 'Monate'], years: ['Jahr', 'Jahre'], hours: ['Stunde', 'Stunden'],
  minutes: ['Minute', 'Minuten'], metres: ['Meter', 'Meter'], percent: ['Prozent', 'Prozent'], area: ['Quadratmeter', 'Quadratmeter'], hectares: ['Hektar', 'Hektar'],
  grams: ['Gramm', 'Gramm'], kilograms: ['Kilogramm', 'Kilogramm'], kwh: ['Kilowattstunde', 'Kilowattstunden'],
};
const MONTH_NAMES = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember'];

export interface Shown {
  label: string;
  text: string;
}

export function readBack(question: Question, draft: Draft): string {
  if (typeof draft === 'boolean') return draft ? t.yes : t.no;
  const parsed = parseDraft(question, draft);
  const value = 'value' in parsed && typeof parsed.value === 'string' ? parsed.value : String(draft ?? '');
  if (question.options.length > 0) return value.split(',').map((v) => question.options.find((o) => o.value === v)?.label ?? v).join(', ');
  if (question.type === 'amount') return `${formatMoneyPlain(value).replace(/,00$/, '')} Euro`;
  if (question.type === 'date') {
    const [year, month, day] = value.split('-');
    return `${Number(day)}. ${MONTH_NAMES[Number(month) - 1]} ${year}`;
  }
  if (question.type !== 'number') return value;
  if (question.month || /_month$/.test(question.key)) return MONTH_NAMES[Number(value) - 1] ?? value;
  const unit = expectedUnit(question);
  const text = value.replace('.', ',');
  if (!unit || unit === 'euro' || /_year$/.test(question.key)) return text;
  return `${text} ${COUNTED[unit][value === '1' ? 0 : 1]}`;
}

/** For the voice: a comma in an amount is said as cents. */
export function aloud(shown: string): string {
  return shown.replace(/^−/, 'minus ').replace(/^(.*),(\d\d) Euro$/, (_, euro: string, cents: string) => `${euro} Euro und ${Number(cents)} Cent`);
}
