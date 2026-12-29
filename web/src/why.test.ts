import { describe, expect, it } from 'vitest';
import type { DerivationStep } from './types';
import { findStep, MAIN, trailTo, valueText } from './why';

const step = (node: string, inputs: string[] = [], context = MAIN, entity: string | null = null) =>
  ({ node, entity, context, inputs: inputs.map((i) => ({ node: i.split('@')[0], entity: null, context: i.split('@')[1] ?? context })) }) as unknown as DerivationStep;

describe('valueText', () => {
  it('formats money, flags and grouped values', () => {
    expect(valueText('51266.00')).toBe('51.266,00\u00a0€');
    expect(valueText(true)).toBe('ja');
    expect(valueText({ income_tax: '10.00', total: '-5.00' })).toBe('Einkommensteuer: 10,00\u00a0€ · Insgesamt: −5,00\u00a0€');
    expect(valueText(null)).toBe('noch kein Wert');
  });
});

describe('findStep', () => {
  it('matches only steps without an entity when none is given', () => {
    expect(findStep([step('wages', [], MAIN, 'p1'), step('wages')], 'wages', null)?.entity).toBeNull();
    expect(findStep([step('wages', [], MAIN, 'p1')], 'wages', null)).toBeUndefined();
  });

  it('takes the value that counts, not the one of a side calculation', () => {
    const steps = [step('tax'), step('tax', [], 'surcharge')];
    expect(findStep(steps, 'tax', null)?.context).toBe(MAIN);
    expect(findStep(steps, 'tax', null, 'surcharge')?.context).toBe('surcharge');
  });
});

describe('trailTo', () => {
  const steps = [step('income'), step('tax', ['income']), step('tax', ['income@assessment'], 'surcharge'), step('soli', ['tax@surcharge']), step('balance', ['soli', 'tax'])];
  const names = (trail: DerivationStep[]) => trail.map((s) => `${s.node}@${s.context}`);

  it('lists the shortest way from the balance to a value, without the value', () => {
    expect(names(trailTo(steps, 'income', null))).toEqual(['balance@assessment', 'tax@assessment']);
    expect(names(trailTo(steps, 'tax', null, 'surcharge'))).toEqual(['balance@assessment', 'soli@assessment']);
  });

  it('is empty for the balance itself and for values outside its derivation', () => {
    expect(trailTo(steps, 'balance', null)).toEqual([]);
    expect(trailTo(steps, 'elsewhere', null)).toEqual([]);
  });
});
