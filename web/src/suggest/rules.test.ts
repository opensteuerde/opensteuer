import { describe, expect, it } from 'vitest';
import { planSteps, type Case } from '../plan';
import { assessment, catalogue, question } from '../test-utils';
import type { Advice, EarlierYear, Entity, Saving, Topic } from '../types';
import { fitting } from '../savings/advice';
import { atStep, best, limitAt, listed, missing, near, openYears, ranked, why } from './rules';

const topic = (id: string, group: string, over: Partial<Topic> = {}): Topic => ({
  id, group, entity: 'taxpayer', icon: id, implies: [], requires: null, reuses: null, source: null, confirms: [], unsupported: false, label: `Kachel ${id}`, hint: '', reason: null, ...over,
});
const tip = (id: string, over: Partial<Advice> = {}): Advice => ({
  id, kind: 'now', worth: 'medium', group: null, filing: [], topic: null, question: null, with: [], without: [], when: [], citation: '§ 9 EStG', source: 'https://example.org', title: id, text: '', depends: null, effect: null, reasons: [], ...over,
});
const person = (id: string): Entity => ({ id, kind: 'taxpayer', label: id, taxpayer_id: null, source_kind: null });
const job = (id: string, owner: string): Entity => ({ id, kind: 'source', label: null, taxpayer_id: owner, source_kind: 'employment' });

const list = [
  tip('plain', { topic: 'craftsmen', worth: 'high', effect: 'tax' }),
  tip('doctor', { topic: 'illness', worth: 'low', effect: 'own_share', reasons: [{ id: 'sick', with: [], without: [], when: [{ of: 'taxpayer', when: 'benefit_sickness', above: '0' }], text: 'Du hast Krankengeld bekommen.' }] }),
  tip('phone', { topic: 'work_costs', question: 'src.{source}.fees', worth: 'low', effect: 'work', reasons: [{ id: 'office', with: [], without: [], when: [{ of: 'source', when: 'home_office_days', above: '0' }], text: 'Du hast an {answer} Tagen zu Hause gearbeitet.' }] }),
  tip('always', { topic: 'craftsmen', worth: 'low', effect: 'tax', reasons: [{ id: 'all', with: [], without: [], when: [], text: 'Das haben alle.' }] }),
  tip('proof', { kind: 'later', group: 'provision', reasons: [{ id: 'donated', with: [], without: [], when: [{ of: 'household', when: 'donations', above: '0' }], text: 'Du hast gespendet.' }] }),
  tip('bundle_health', { kind: 'later', group: 'health' }),
  tip('monthly_allowance', { kind: 'later', group: 'job' }),
  tip('bank_tax', { topic: 'capital' }),
];

function caseWith(values: Case['values'] = {}, interview: Case['assessment']['interview'] = {}): Case {
  return {
    catalogue: {
      ...catalogue,
      questions: [...catalogue.questions, question('src.{source}.fees', 'work', { entity: 'source', topic: 'work_costs' }), question('hh.illness_costs', 'health', { entity: 'household', topic: 'illness' })],
      screens: [...catalogue.screens, { id: 'health', group: 'health', title: 'Gesundheit', title_named: null, short: null }],
      groups: { job: { title: 'Arbeit', title_named: null, short: null }, home: { title: 'Wohnen', title_named: null, short: null }, health: { title: 'Gesundheit', title_named: null, short: null } },
      topics: [topic('employment', 'job', { source: 'employment' }), topic('work_costs', 'job'), topic('craftsmen', 'home', { entity: 'household' }), topic('illness', 'health', { entity: 'household' }), topic('capital', 'job')],
    },
    assessment: { ...assessment, entities: [person('p1'), job('s1', 'p1')], interview },
    values: { 'tp.p1.birth_date': '1990-04-12', ...values },
  };
}
const SICK = { 'tp.p1.benefit_sickness': '900' };
const OFFICE = { 'src.s1.home_office_days': '80' };
const amounts = (over: Partial<Saving> = {}): Saving => ({ worth: {}, work: {}, couple: null, rate: '30.00', burden: null, capital: null, special: null, ...over });
const work = (actual: string, gap: string, saves = '30.00') => ({ work: { p1: { actual, lump_sum: '1230.00', gap, saves } } });
const burden = (costs: string, gap: string, saves = '30.00') => ({ burden: { costs, share: '1000.00', gap, saves } });
const found = (c: Case, id: string) => fitting(c, planSteps(c), list).find((f) => f.advice.id === id)!;

describe('the reason of a tip', () => {
  it('comes from an answer, and is missing without it', () => {
    expect(why(caseWith(SICK), found(caseWith(SICK), 'doctor'))).toBe('Du hast Krankengeld bekommen.');
    expect(why(caseWith(), found(caseWith(), 'doctor'))).toBeNull();
    expect(why(caseWith(OFFICE), found(caseWith(OFFICE), 'phone'))).toBe('Du hast an 80 Tagen zu Hause gearbeitet.');
  });

  it('can be an answer of the household', () => {
    const c = caseWith({ 'hh.donations': '40' });
    expect(why(c, found(c, 'proof'))).toBe('Du hast gespendet.');
    expect(why(caseWith({ 'hh.donations': '0' }), found(caseWith(), 'proof'))).toBeNull();
  });

  it('comes from a calculation where no single answer says it', () => {
    const c = caseWith();
    expect(why(c, found(c, 'bundle_health'), amounts(burden('300.00', '700.00')))).toContain('700\u00a0€');
    expect(why(c, found(c, 'bundle_health'), amounts(burden('1300.00', '0.00')))).toBeNull();
    expect(why(c, found(c, 'monthly_allowance'), amounts(work('1500.00', '0.00')))).toContain('über dem festen Betrag');
    expect(why(c, found(c, 'monthly_allowance'), amounts(work('1000.00', '230.00')))).toBeNull();
    expect(why(c, found(c, 'bank_tax'), amounts({ rate: '20.00' }))).toContain('Steuersatz');
    expect(why(c, found(c, 'bank_tax'), amounts({ rate: '25.00' }))).toBeNull();
    expect(why(c, found(c, 'bank_tax'), amounts({ rate: null }))).toBeNull();
  });

  it('moves a tip up, unless it brings nothing', () => {
    const c = caseWith(SICK);
    const tips = fitting(c, planSteps(c), list).filter((f) => f.to !== null);
    const order = (saving?: Saving) => ranked(c, tips, saving).map((f) => f.advice.id);
    const plain = ranked(caseWith(), tips, undefined).map((f) => f.advice.id);
    expect(order().indexOf('doctor')).toBeLessThan(plain.indexOf('doctor'));
    expect(order(amounts({ worth: { 'doctor@hh': { saves: '0.00', above: null, bound: null } } })).at(-1)).toBe('doctor');
  });
});

describe('limits almost reached', () => {
  const at = (saving: Saving, interview = {}) => near(caseWith({}, interview), planSteps(caseWith()), saving).map((n) => n.key);

  it('says how much is missing from half of the way on', () => {
    const [limit] = near(caseWith(), [], amounts(burden('915.00', '84.20')));
    expect(limit).toMatchObject({ key: 'near_burden@hh', title: 'Dir fehlen noch 85\u00a0€', question: null });
    expect(at(amounts(burden('499.00', '501.00')))).toEqual([]);
    expect(at(amounts(burden('1000.00', '0.00')))).toEqual([]);
    expect(at(amounts(work('1100.00', '130.00')))).toEqual(['near_work@p1']);
    expect(at(amounts(work('600.00', '630.00')))).toEqual([]);
    expect(at(amounts(work('1300.00', '0.00')))).toEqual([]);
  });

  it('says nothing where more costs bring nothing', () => {
    expect(at(amounts(burden('900.00', '100.00', '0.00')))).toEqual([]);
    expect(at(amounts(work('1100.00', '130.00', '0.00')))).toEqual([]);
  });

  it('leads to the question once the tile is chosen', () => {
    const c = caseWith({}, { topics: { hh: { illness: true } } });
    expect(near(c, planSteps(c), amounts(burden('900.00', '100.00')))[0]?.question).toBe('hh.illness_costs');
  });

  it('offers the cheaper tax on interest only while it is not taken and brings something', () => {
    expect(at(amounts({ capital: { claimed: false, saves: '120.00' } }))).toEqual(['capital@hh']);
    expect(at(amounts({ capital: { claimed: true, saves: '120.00' } }))).toEqual([]);
    expect(at(amounts({ capital: { claimed: false, saves: '0.00' } }))).toEqual([]);
  });

  it('puts the smallest gap first', () => {
    expect(at(amounts({ ...burden('900.00', '100.00'), ...work('1200.00', '30.00') }))).toEqual(['near_work@p1', 'near_burden@hh']);
  });

  it('stays away once it is put away', () => {
    expect(at(amounts({ ...burden('900.00', '100.00'), ...work('1100.00', '130.00'), capital: { claimed: false, saves: '9.00' } }), { advice_hidden: ['near_burden@hh', 'capital@hh'] })).toEqual(['near_work@p1']);
  });
});

describe('the one suggestion of the overview', () => {
  const of = (c: Case, saving?: Saving) => {
    const one = best(c, planSteps(c), list, saving);
    return one && ('near' in one ? one.near.key : one.tip.key);
  };

  it('is a limit first, then the best tip', () => {
    expect(of(caseWith(), amounts(burden('900.00', '100.00')))).toBe('near_burden@hh');
    expect(of(caseWith())).toBe('plain@hh');
  });

  it('is never one that was put away', () => {
    expect(of(caseWith({}, { advice_hidden: ['near_burden@hh', 'plain@hh'] }), amounts(burden('900.00', '100.00')))).not.toMatch(/near_burden|plain/);
    const all = fitting(caseWith(), planSteps(caseWith()), list).map((f) => f.key);
    expect(of(caseWith({}, { advice_hidden: all }))).toBeNull();
  });

  it('leaves out what lowers an income without tax', () => {
    const c = caseWith({}, { advice_hidden: ['plain@hh', 'always@hh', 'bank_tax@p1'] });
    expect(of(c, amounts({ rate: '30.00' }))).not.toBeNull();
    expect(of(c, amounts({ rate: '0.00' }))).toBeNull();
  });
});

describe('the suggestion beside a step', () => {
  const at = (c: Case, group: string) => {
    const steps = planSteps(c);
    return atStep(c, steps, steps.find((s) => s.kind === 'group' && s.group === group)!, list)?.text ?? null;
  };

  it('names the tile that fits an answer given before', () => {
    expect(at(caseWith(SICK), 'health')).toBe('Du hast Krankengeld bekommen. Schau dir „Kachel illness“ an.');
    expect(at(caseWith(), 'health')).toBeNull();
    expect(at(caseWith(SICK, { advice_hidden: ['doctor@hh'] }), 'health')).toBeNull();
    expect(at(caseWith(SICK, { topics: { hh: { illness: true } } }), 'health')).toBeNull();
  });

  it('leaves out what is true for everybody', () => expect(at(caseWith(), 'home')).toBeNull());

  it('names the question that is still open', () => {
    const c = caseWith(OFFICE, { topics: { p1: { work_costs: true } } });
    const steps = planSteps(c);
    const step = steps.find((s) => s.kind === 'fields' && s.questions.some((q) => q.key === 'src.s1.fees'))!;
    expect(atStep(c, steps, step, list)?.text).toBe('Du hast an 80 Tagen zu Hause gearbeitet. Denk auch an „phone“.');
    expect(limitAt(step)).toEqual({ kind: 'work', owner: 'p1' });
  });

  it('knows where costs of illness are asked for', () => {
    const steps = planSteps(caseWith({}, { topics: { hh: { illness: true } } }));
    expect(steps.map(limitAt).filter(Boolean)).toEqual([{ kind: 'burden', owner: 'hh' }]);
  });
});

it('lists the years that are neither filed nor over', () => {
  const year = (y: number, over: Partial<EarlierYear> = {}) => ({ year: y, voluntary_over: false, filed: null, ...over }) as EarlierYear;
  expect(openYears([year(2025), year(2024, { filed: true }), year(2023, { filed: false }), year(2022, { voluntary_over: true })]).map((y) => y.year)).toEqual([2025, 2023]);
  expect(listed([2025, 2023, 2024])).toBe('2023, 2024 und 2025');
  expect(listed([2025])).toBe('2025');
});

it('never says that less is missing than there is', () => expect([missing('84.01'), missing('84.00')]).toEqual(['85\u00a0€', '84\u00a0€']));
