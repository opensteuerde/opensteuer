import { expect, it } from 'vitest';
import { FORMS } from './Calculator';
import { compute, formatCents, type CalculatorName, type Inputs } from './calculators';
import { samples, YEARS } from './figures';

const inputs: Record<CalculatorName, (row: string[], year: string) => Inputs> = {
  commute: ([km, days, by], year) => ({ year, km, days, by }) as Inputs,
  home_office: ([days]) => ({ days }) as Inputs,
  laundry: ([loads, fill, weeks, household, dryer]) => ({ loads, fill, weeks, household, dryer }) as Inputs,
  travel: ([km, partial, full]) => ({ km, partial, full }) as Inputs,
  household: ([craftsmen, services]) => ({ craftsmen, services }) as Inputs,
  childcare: ([costs]) => ({ costs, children: '1' }) as Inputs,
  illness: ([income, family, costs]) => ({ income: (income as string).replace('.00', ''), family: family === 'none' ? 'no_children_basic' : 'one_or_two_children', costs }) as Inputs,
};

it.each(Object.keys(inputs) as CalculatorName[])('gives what the engine gives: %s', (name) => {
  const params = FORMS[name].params();
  for (const year of YEARS) {
    const rows = samples[year][name] as string[][];
    expect(rows.length).toBeGreaterThan(4);
    for (const row of rows) {
      const wanted = (row.at(-1) as string).replace('.', '');
      expect(String(compute(name, inputs[name](row, year), params)).padStart(3, '0'), `${year} ${row.join(' ')}`).toBe(wanted);
    }
  }
});

it('writes amounts the German way', () => {
  expect([0, 7, 100, 212800, 123456789].map(formatCents)).toEqual(['0,00\u00a0€', '0,07\u00a0€', '1,00\u00a0€', '2.128,00\u00a0€', '1.234.567,89\u00a0€']);
});

it('treats an empty or odd field as nothing', () => {
  const params = FORMS.household.params();
  expect(compute('household', { craftsmen: '', services: '-5' }, params)).toBe(0);
});
