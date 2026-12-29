/** The way from an amount back to the answer it comes from. Pure logic, no money arithmetic. */
import { absMoney, formatMoney, signOf } from '../money';
import { d } from './texts';
import type { Origin, Origins, Part, Rule, Sign } from './types';

/** Address of a part: the id of an amount or `key:` plus the key of an answer. Null for rounding. */
export const targetOf = (part: Part): string | null => part.ref ?? (part.key ? `key:${part.key}` : null);

export type Level = { id: string } & ({ kind: 'amount'; origin: Origin } | { kind: 'answer'; part: Part });

/** The levels of a path; stops at the first entry that does not belong to the one before it. */
export function levelsOf(origins: Origins, path: string[]): Level[] {
  const levels: Level[] = [];
  let parts: Part[] | null = null;
  for (const id of path) {
    const part: Part | undefined = parts?.find((p) => targetOf(p) === id);
    if (parts && !part) break;
    const origin = origins[id];
    if (origin) {
      levels.push({ id, kind: 'amount', origin });
      parts = origin.parts;
    } else if (part?.key) {
      levels.push({ id, kind: 'answer', part });
      break;
    } else break;
  }
  return levels;
}

/** Shortest path from an amount to an answer. */
export function pathTo(origins: Origins, start: string, key: string): string[] {
  const queue = [[start]];
  const seen = new Set([start]);
  for (let path = queue.shift(); path; path = queue.shift()) {
    for (const part of origins[path.at(-1) as string]?.parts ?? []) {
      const target = targetOf(part);
      if (part.key === key) return [...path, `key:${key}`];
      if (!target || part.key || seen.has(target)) continue;
      seen.add(target);
      queue.push([...path, target]);
    }
  }
  return [start];
}

const isBalance = (origin: Origin) => origin.node === 'balance';

/** The balance is negative for a refund; people read it as a refund or a back payment. */
export function titleOf(origin: Origin): string {
  if (!isBalance(origin)) return origin.label;
  const sign = signOf(origin.value);
  return sign < 0 ? d.refundLine : sign > 0 ? d.paymentLine : origin.label;
}

export const isRefund = (origin: Origin) => isBalance(origin) && signOf(origin.value) < 0;

export const amountOf = (origin: Origin) => formatMoney(isBalance(origin) ? absMoney(origin.value) : origin.value);

/** What the amount means; the balance is explained without its sign, which is never shown. */
export function textOf(origin: Origin): string | null {
  const sign = isBalance(origin) ? signOf(origin.value) : 0;
  return sign < 0 ? d.refundText : sign > 0 ? d.paymentText : origin.explanation;
}

/** What is added comes first. For a refund the sum is read the other way round: what was paid minus the tax. */
export function partsOf(origin: Origin): Part[] {
  const addedFirst = (parts: Part[]) => [...parts.filter((p) => p.op !== 'subtract'), ...parts.filter((p) => p.op === 'subtract')];
  if (!isRefund(origin)) return addedFirst(origin.parts);
  const flip = (op: Sign | null): Sign | null => (op === 'add' ? 'subtract' : op === 'subtract' ? 'add' : null);
  return addedFirst(origin.parts.map((part) => ({ ...part, op: flip(part.op) })));
}

export function valueOf(part: Part): string {
  if (part.kind === 'money') return formatMoney(part.value);
  if (part.kind === 'yes_no') return part.value === 'true' ? d.yes : d.no;
  return part.value.replace('.', ',');
}

export function ruleValue(rule: Rule): string {
  if (rule.unit === 'EUR') return formatMoney(rule.value);
  const number = rule.value.replace('.', ',');
  return rule.unit === 'percent' ? `${number} %` : rule.unit === 'days' ? d.days(number) : number;
}
