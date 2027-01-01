import { describe, expect, it } from 'vitest';
import type { Question } from '../types';
import { pickedFrom, sumOf, wallOf, withPicks, yearly, type Picked } from './picks';

const q = (key: string) => ({ key, pattern: key, text: { label: key }, options: [] }) as unknown as Question;
const questions = ['other_insurance', 'extra_private_health', 'disability_insurance'].map((s) => q(`tp.p1.${s}`));
const wall = wallOf('other_insurance', questions, []);

describe('picture walls', () => {
  it('only offers what the year asks for, and what never counts', () => {
    const ids = wall.map((p) => p.id);
    expect(ids).toContain('dental');
    expect(ids).toContain('contents');
    // Its question is not part of this case.
    expect(ids).not.toContain('unemployment');
  });

  it('adds up months and years for one line of the form', () => {
    const picked: Picked = {
      liability: { amount: '89,90', per: 'year' },
      accident: { amount: '12,05', per: 'month' },
      dental: { amount: '20', per: 'month' },
    };
    // 89.90 + 12 x 12.05 = 89.90 + 144.60 = 234.50
    expect(sumOf(wall, picked, 'other_insurance')).toBe('234,50');
    expect(sumOf(wall, picked, 'extra_private_health')).toBe('240,00');
    expect(sumOf(wall, picked, 'disability_insurance')).toBe('');
  });

  it('hands an unreadable amount on, so that the form refuses it', () => {
    expect(yearly({ amount: 'zwölf', per: 'year' })).toBe('error');
    expect(yearly({ amount: '-5', per: 'year' })).toBe('error');
    expect(sumOf(wall, { accident: { amount: 'zwölf', per: 'month' }, liability: { amount: '5', per: 'year' } }, 'other_insurance')).toBe('zwölf');
  });

  it('shows the remembered parts only while they add up to the stored amount', () => {
    const remembered: Picked = { liability: { amount: '100', per: 'year' }, accident: { amount: '10', per: 'month' } };
    expect(pickedFrom(wall, questions, { 'tp.p1.other_insurance': '220' }, remembered)).toEqual(remembered);
    expect(pickedFrom(wall, questions, { 'tp.p1.other_insurance': '300.5' }, remembered)).toEqual({ 'rest:other_insurance': { amount: '300,50', per: 'year' } });
    expect(pickedFrom(wall, questions, {}, remembered)).toEqual({});
  });

  it('keeps what was chosen for the other year, with its amount to be asked again', () => {
    const remembered: Picked = { liability: { amount: '', per: 'year', last: '89,90' }, dental: { amount: '', per: 'month', last: '20' } };
    expect(pickedFrom(wall, questions, {}, remembered, true)).toEqual(remembered);
  });

  it('starts with the account fee until somebody has answered', () => {
    const work = [q('src.s1.account_fee_flat'), q('src.s1.union_fees')];
    const picks = wallOf('work_costs', work, []);
    expect(Object.keys(pickedFrom(picks, work, {}, undefined, true))).toEqual(['account']);
    expect(pickedFrom(picks, work, {}, undefined, false)).toEqual({});
    expect(pickedFrom(picks, work, { 'src.s1.account_fee_flat': false }, undefined, true)).toEqual({});
  });

  it('puts a professional association into the question of its year', () => {
    const before = wallOf('work_costs', [q('src.s1.union_fees')], []);
    expect(before.filter((p) => p.to === 'union_fees').map((p) => p.id)).toEqual(['union', 'association']);
    const now = wallOf('work_costs', [q('src.s1.union_fees'), q('src.s1.association_fees')], []);
    expect(now.filter((p) => p.to === 'union_fees').map((p) => p.id)).toEqual(['union']);
    expect(now.find((p) => p.id === 'association')?.to).toBe('association_fees');
  });

  it('forgets a wall without entries', () => {
    const interview = withPicks({}, 'other_insurance:p1', { liability: { amount: '1', per: 'year' } });
    expect(interview.picks?.['other_insurance:p1']).toBeDefined();
    expect(withPicks(interview, 'other_insurance:p1', {}).picks).toEqual({});
  });
});
