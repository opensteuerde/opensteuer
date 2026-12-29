import { describe, expect, it } from 'vitest';
import type { DerivationStep, Entity } from '../types';
import { statementOf, type LineId } from './statement';

const people = [{ id: 'p1', kind: 'taxpayer', label: 'Anna' }] as Entity[];
const step = (node: string, value: string, context = 'assessment', inputs: { node: string; entity: string | null }[] = [], entity: string | null = null) =>
  ({ node, entity, context, value, label: node, status: 'complete', inputs: inputs.map((i) => ({ ...i, context })) }) as unknown as DerivationStep;

const steps = [
  step('employment_income', '49829.60', 'assessment', [], 'p1'),
  step('sum_of_income', '49829.60', 'assessment', [{ node: 'employment_income', entity: 'p1' }]),
  step('special_expenses', '10247.31'),
  step('extraordinary_burdens', '0.00'),
  step('taxable_income', '39582.00'),
  step('assessed_income_tax', '6897.00'),
  step('solidarity_surcharge', '0.10'),
  step('church_tax', '0.00'),
  step('withheld_income_tax', '6500.00'),
  step('withheld_solidarity', '0.20'),
  step('withheld_church_tax', '0.00'),
  step('prepaid_income_tax', '300.00'),
  step('prepaid_solidarity', '0.00'),
  step('prepaid_church_tax', '0.00'),
  // The base of the surcharge taxes is calculated apart and comes later in the list.
  step('taxable_income', '30000.00', 'surcharge'),
  step('assessed_income_tax', '4000.00', 'surcharge'),
];
const amounts = (total: string | null, from: DerivationStep[] = steps) =>
  Object.fromEntries(statementOf(from, people, total).map((l) => [l.id, l.amount])) as Record<LineId, string | null>;

describe('statementOf', () => {
  it('leads from income to the balance in exact cents', () => {
    expect(amounts('96.90')).toEqual({ income: '49829.60', deductions: '10247.60', taxable: '39582.00', tax: '6897.10', paid: '6800.20' });
  });

  it('names the parts, leaves out zeros and accounts for the rounding to whole euros', () => {
    const parts = Object.fromEntries(statementOf(steps, people, '96.90').map((l) => [l.id, l.parts.map((p) => p.amount)]));
    expect(parts.income).toEqual(['49829.60']);
    expect(parts.deductions).toEqual(['10247.31', '0.29']);
    expect(parts.tax).toEqual(['6897.00', '0.10']);
    expect(parts.paid).toEqual(['6500.00', '0.20', '300.00']);
  });

  it('shows no amount without a result, without values or when the lines do not add up to the balance', () => {
    const empty = { income: null, deductions: null, taxable: null, tax: null, paid: null };
    expect(amounts(null)).toEqual(empty);
    expect(amounts('96.90', [])).toEqual(empty);
    expect(amounts('96.91')).toEqual(empty);
    expect(amounts('96.90', steps.filter((s) => s.node !== 'church_tax'))).toEqual(empty);
  });
});
