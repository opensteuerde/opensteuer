// The way from income to refund in five lines, taken from the engine's derivation of the balance.
// Sums over persons or kinds of tax are added in whole cents; nothing is ever calculated in floats.

import { fromCents, toCents } from '../money';
import type { DerivationStep, Entity } from '../types';
import { labelOf } from '../questions';
import { t } from '../texts';
import { findStep, MAIN } from '../why';

export interface StatementPart {
  node: string;
  entity: string | null;
  label: string;
  amount: string;
}

export type LineId = 'income' | 'deductions' | 'taxable' | 'tax' | 'paid';

export interface StatementLine {
  id: LineId;
  /** Node whose explanation the line opens. */
  node: string;
  amount: string | null;
  /** What the line is made of; parts of zero are left out. */
  parts: StatementPart[];
}

const MONEY = /^-?\d+(\.\d{1,2})?$/;
const DEDUCTIONS = ['old_age_relief', 'single_parent_relief', 'loss_deduction', 'special_expenses', 'extraordinary_burdens', 'riester_deduction', 'child_allowances', 'hardship_relief'];
const TAXES = ['assessed_income_tax', 'solidarity_surcharge', 'church_tax'];
const PAID = ['withheld_income_tax', 'withheld_solidarity', 'withheld_church_tax', 'prepaid_income_tax', 'prepaid_solidarity', 'prepaid_church_tax'];

/** The five lines; every amount is null while the engine has no value for all of them. */
export function statementOf(steps: DerivationStep[] | undefined, entities: Entity[], total: string | null): StatementLine[] {
  const all = steps ?? [];
  const joint = entities.filter((e) => e.kind === 'taxpayer').length > 1;
  const amountOf = (step: DerivationStep | undefined): string | null => {
    const usable = step && (step.status === 'complete' || step.status === 'placeholder');
    return usable && typeof step.value === 'string' && MONEY.test(step.value) ? step.value : null;
  };
  const single = (node: string) => amountOf(findStep(all, node, null));
  const part = (step: DerivationStep | undefined): StatementPart[] => {
    const amount = amountOf(step);
    if (!step || amount === null || toCents(amount) === 0n) return [];
    const person = joint ? entities.find((e) => e.id === step.entity) : undefined;
    return [{ node: step.node, entity: step.entity, label: `${step.label ?? step.node}${person ? `, ${labelOf(person, entities)}` : ''}`, amount }];
  };
  const partsOf = (nodes: string[]) => all.filter((s) => nodes.includes(s.node) && s.context === MAIN).flatMap(part);
  const sum = (nodes: string[]): bigint | null => {
    const values = nodes.map(single);
    return values.some((v) => v === null) ? null : values.reduce((acc, v) => acc + toCents(v as string), 0n);
  };

  const income = single('sum_of_income');
  const taxable = single('taxable_income');
  const tax = sum(TAXES);
  const paid = sum(PAID);
  // Without a result, or if the lines did not lead to it, no line shows an amount.
  const holds = total !== null && income !== null && taxable !== null && tax !== null && paid !== null && tax - paid === toCents(total);
  const deducted = income !== null && taxable !== null ? toCents(income) - toCents(taxable) : null;
  const deductions = partsOf(DEDUCTIONS);
  // The law rounds the taxable income down to whole euros; without this line the parts would not add up.
  const rounding = deducted === null ? 0n : deducted - deductions.reduce((acc, p) => acc + toCents(p.amount), 0n);
  if (rounding > 0n && rounding < 100n) deductions.push({ node: 'taxable_income', entity: null, label: t.statement.rounding, amount: fromCents(rounding) });
  // Income tax alone would only repeat the line above it.
  const several = (parts: StatementPart[]) => (parts.length > 1 ? parts : []);
  const line = (id: LineId, node: string, amount: string | null, parts: StatementPart[]): StatementLine => ({ id, node, amount: holds ? amount : null, parts: holds ? parts : [] });
  return [
    line('income', 'sum_of_income', income, (findStep(all, 'sum_of_income', null)?.inputs ?? []).flatMap((i) => part(findStep(all, i.node, i.entity, i.context)))),
    line('deductions', 'income', deducted === null ? null : fromCents(deducted), deductions),
    line('taxable', 'taxable_income', taxable, []),
    line('tax', 'assessed_income_tax', tax === null ? null : fromCents(tax), several(partsOf(TAXES))),
    line('paid', 'withheld_income_tax', paid === null ? null : fromCents(paid), several(partsOf(PAID))),
  ];
}
