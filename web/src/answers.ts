import { formatMoneyPlain, parseMoney } from './money';
import { t } from './texts';
import type { Question } from './types';

/** What decides how a text is read; the blocks of the assistant bring only this. */
type Rules = Pick<Question, 'type' | 'whole' | 'min' | 'max'>;

export type Stored = boolean | string | undefined;

/** Text shown in the input for a stored value. */
export function toInput(question: Pick<Question, 'type'>, stored: Stored): string {
  if (stored === undefined || typeof stored === 'boolean') return '';
  if (question.type === 'amount') {
    try {
      return formatMoneyPlain(stored);
    } catch {
      return stored;
    }
  }
  if (question.type === 'date') {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(stored);
    return m ? `${m[3]}.${m[2]}.${m[1]}` : stored;
  }
  return stored;
}

/** Plain-language description of what a field accepts. */
export function expectation(question: Rules): string {
  if (question.type === 'amount') return t.errors.amountDecimals;
  if (question.type === 'date') return t.errors.date;
  if (question.type === 'number') {
    if (question.min !== null && question.max !== null) {
      return question.whole ? t.errors.wholeBetween(question.min, question.max) : t.errors.numberBetween(question.min, question.max);
    }
    return question.whole ? t.errors.whole : t.errors.number;
  }
  return t.errors.rejected;
}

export function parseDate(text: string): string | null {
  const m = /^(\d{1,2})\.(\d{1,2})\.(\d{4})$/.exec(text);
  if (!m) return null;
  const [day, month, year] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const probe = new Date(Date.UTC(year, month - 1, day));
  if (probe.getUTCFullYear() !== year || probe.getUTCMonth() !== month - 1 || probe.getUTCDate() !== day) return null;
  return `${m[3]}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

/** Canonical value for a typed text, or a German error message. */
export function fromInput(question: Rules, text: string): { value: string } | { error: string } {
  const trimmed = text.trim();
  if (question.type === 'amount') {
    const parsed = parseMoney(trimmed);
    if (parsed.ok) return { value: parsed.value };
    return { error: parsed.error === 'decimals' ? t.errors.amountDecimals : t.errors.amount };
  }
  if (question.type === 'number') {
    if (!/^-?\d+([.,]\d+)?$/.test(trimmed)) return { error: expectation(question) };
    const value = trimmed.replace(',', '.');
    if (question.whole && value.includes('.')) return { error: expectation(question) };
    if (question.min !== null && Number(value) < Number(question.min)) return { error: expectation(question) };
    if (question.max !== null && Number(value) > Number(question.max)) return { error: expectation(question) };
    return { value };
  }
  if (question.type === 'date') {
    const iso = parseDate(trimmed);
    return iso ? { value: iso } : { error: t.errors.date };
  }
  return { value: trimmed };
}
