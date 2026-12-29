import { formatMoney } from './money';
import { t } from './texts';
import type { DerivationStep } from './types';

const MONEY = /^-?\d+\.\d{2}$/;

/** Plain-language text of a derivation value; grouped values become one text per part. */
export function valueText(value: DerivationStep['value']): string {
  if (value === null || value === undefined) return t.why.unknownValue;
  if (typeof value === 'boolean') return value ? t.why.yes : t.why.no;
  if (typeof value === 'number') return String(value);
  if (typeof value === 'string') return MONEY.test(value) ? formatMoney(value) : value;
  return Object.entries(value)
    .map(([part, inner]) => `${t.why.parts[part] ?? part}: ${valueText(inner as DerivationStep['value'])}`)
    .join(' · ');
}

/** Context of the values that count for the result; others are side calculations. */
export const MAIN = 'assessment';

type Address = Pick<DerivationStep, 'node' | 'entity' | 'context'>;

const idOf = (s: Address) => `${s.node}/${s.entity}/${s.context}`;

export function findStep(steps: DerivationStep[], node: string, entity: string | null, context = MAIN): DerivationStep | undefined {
  return steps.find((s) => s.node === node && s.entity === entity && s.context === context);
}

/** The shortest chain of steps from the balance down to a value, without the value itself. */
export function trailTo(steps: DerivationStep[], node: string, entity: string | null, context = MAIN): DerivationStep[] {
  const start = findStep(steps, 'balance', null);
  const goal = idOf({ node, entity, context });
  if (!start || idOf(start) === goal) return [];
  const queue: DerivationStep[][] = [[start]];
  const seen = new Set([idOf(start)]);
  while (queue.length > 0) {
    const path = queue.shift() as DerivationStep[];
    for (const input of (path.at(-1) as DerivationStep).inputs) {
      if (idOf(input) === goal) return path;
      if (seen.has(idOf(input))) continue;
      seen.add(idOf(input));
      const step = findStep(steps, input.node, input.entity, input.context);
      if (step) queue.push([...path, step]);
    }
  }
  return [];
}

/** Address of the explanation of a value. */
export function whyLink(id: number, node: string, entity: string | null, context = MAIN): string {
  const query = new URLSearchParams();
  if (entity) query.set('entity', entity);
  if (context !== MAIN) query.set('context', context);
  return `/fall/${id}/warum/${encodeURIComponent(node)}${query.size > 0 ? `?${query}` : ''}`;
}
