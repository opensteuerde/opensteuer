/** Pure logic of the dashboard. Money stays a string; numbers are used for bar geometry only. */
import { signOf, toCents } from '../money';
import type { Case } from '../plan';
import { onlyEntries } from '../refusals';
import type { Assessment, Catalogue, FactView, Result } from '../types';
import type { caseStatus } from '../useCase';
import type { Overview, Step } from './types';

export type CaseState = 'start' | 'progress' | 'conflict' | 'unsupported' | 'refund' | 'payment' | 'even';

export function caseOf(assessment: Assessment, catalogue: Catalogue, facts: FactView[], result: Result | undefined): Case {
  return { assessment, catalogue, values: Object.fromEntries(facts.flatMap((f) => (f.current ? [[f.key, f.current.value]] : []))), result };
}

/** `status` is what the flow knows: an unsupported tile or an unfinished certificate rules out an amount. `result` is undefined when the server cannot calculate the case yet (no people entered). */
export function caseState(result: Result | undefined, facts: FactView[] | undefined, status?: ReturnType<typeof caseStatus>): CaseState {
  const answered = facts?.some((f) => f.current) ?? false;
  if (!result) return 'start';
  const refusals = status?.refusals ?? result.unsupported;
  if (result.status === 'unsupported' || refusals.length > 0) return onlyEntries(refusals) ? 'conflict' : 'unsupported';
  if (result.status === 'incomplete' || !result.balance || status?.certificateMissing) return answered ? 'progress' : 'start';
  const sign = signOf(result.balance.total);
  return sign < 0 ? 'refund' : sign > 0 ? 'payment' : 'even';
}

/** The cases of the same people, one per year: same household and, for spouses filing apart, same name. */
export const yearsOf = (cases: Assessment[], of: Assessment): Assessment[] =>
  cases.filter((a) => a.household_id === of.household_id && a.label === of.label).sort((a, b) => a.year - b.year);

/** The case the address asks for, else the only one. */
export function selectedCase(cases: Assessment[], wanted: string | null): Assessment | undefined {
  return cases.find((a) => a.id === Number(wanted)) ?? (cases.length === 1 ? cases[0] : undefined);
}

/** Section of the flow each amount belongs to; the first one that the case has is taken. */
const GROUPS_OF: Record<string, string[]> = {
  wages: ['job'],
  work_expenses: ['job'],
  child_allowances: ['children', 'family'],
  single_parent_relief: ['children', 'family'],
  household_reduction: ['home'],
  energy_reduction: ['home'],
  basic_health_provisions: ['health'],
  dependants_health_provisions: ['special', 'health'],
  extraordinary_burdens: ['health'],
  pension_provisions: ['provision'],
  pension_income: ['provision'],
  donations_deduction: ['provision'],
  capital_taxable: ['money', 'capital'],
  business_profit: ['business', 'money'],
  rental_income: ['rental', 'money'],
  agriculture_income: ['farm', 'money'],
  monument_deduction: ['home'],
  inheritance_tax_relief: ['special'],
};

/** The amounts of the overview, sorted into the sections of the flow. */
export function sectionFigures(figures: Overview['sections'], groups: string[]): Overview['sections'] {
  const sorted: Overview['sections'] = {};
  for (const figure of Object.values(figures).flat()) {
    const group = GROUPS_OF[figure.node]?.find((g) => groups.includes(g));
    if (group) (sorted[group] ??= []).push(figure);
  }
  return sorted;
}

export interface Bar {
  /** Both in percent of the track. */
  start: number;
  width: number;
}

/**
 * Position of every line of one block on a shared scale: what a line adds or takes away floats between the
 * totals before and after it, a subtotal starts at zero.
 */
export function bars(steps: Step[]): Bar[] {
  let running = 0n;
  const spans = steps.map((step): [bigint, bigint] => {
    const amount = toCents(step.amount);
    if (step.op === 'equals') {
      running = amount;
      return amount < 0n ? [amount, 0n] : [0n, amount];
    }
    const before = running;
    running = step.op === 'add' ? before + amount : before - amount;
    return before < running ? [before, running] : [running, before];
  });
  let low = 0n;
  let high = 0n;
  for (const [from, to] of spans) {
    if (from < low) low = from;
    if (to > high) high = to;
  }
  const range = Number(high - low);
  return spans.map(([from, to]) =>
    range === 0 ? { start: 0, width: 0 } : { start: (Number(from - low) / range) * 100, width: (Number(to - from) / range) * 100 },
  );
}

export function formatDate(iso: string): string {
  const [year, month, day] = iso.split('-');
  return `${day}.${month}.${year}`;
}
