import type { Condition, Question } from './types';

export type FactValues = Record<string, boolean | string | undefined>;

/** Key of the sibling fact a condition refers to: same entity prefix, last segment replaced. */
export function siblingKey(key: string, name: string): string {
  return key.slice(0, key.lastIndexOf('.') + 1) + name;
}

/** Like `siblingKey`, but a repeated entry refers to its own item: `eur_asset_2_special` for item 2. */
function conditionKey(question: Pick<Question, 'key'> & { repeat?: string | null }, name: string): string {
  const item = question.repeat ? /^.*\.\w*?_\d+_/.exec(question.key)?.[0] : undefined;
  return item ? item + name : siblingKey(question.key, name);
}

export type Need = 'required' | 'optional' | 'hidden';

/** Whether a question has to be answered (also by default rules), may be answered, or is not asked. */
export function need(question: Pick<Question, 'key' | 'required'> & { repeat?: string | null }, facts: FactValues): Need {
  const rule = question.required;
  if (typeof rule === 'boolean') return rule ? 'required' : 'optional';
  if (!holds(question, rule, facts)) return 'hidden';
  return rule.optional ? 'optional' : 'required';
}

export function holds(question: Pick<Question, 'key'> & { repeat?: string | null }, rule: Condition, facts: FactValues): boolean {
  if (rule.either && holds(question, rule.either, facts)) return true;
  if (rule.also && !holds(question, rule.also, facts)) return false;
  const value = facts[rule.outer ? siblingKey(question.key, rule.when) : conditionKey(question, rule.when)];
  const present = value !== undefined && value !== '';
  if (rule.equals !== undefined && rule.equals !== null) return value === rule.equals;
  if (rule.differs !== undefined && rule.differs !== null) return present && value !== rule.differs;
  if (rule.above !== undefined && rule.above !== null) return present && Number(value) > Number(rule.above);
  // ISO dates sort like text.
  if (rule.before || rule.since) return present && (!rule.before || String(value) < rule.before) && (!rule.since || String(value) >= rule.since);
  return rule.present !== undefined && rule.present !== null && present === rule.present;
}
