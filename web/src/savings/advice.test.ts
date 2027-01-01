import { describe, expect, it } from 'vitest';
import { planSteps, type Case } from '../plan';
import { assessment, catalogue, question } from '../test-utils';
import type { Advice, Entity, Topic } from '../types';
import { byWorth, fitting } from './advice';

const topic = (id: string, group: string, over: Partial<Topic> = {}): Topic => ({
  id, group, entity: 'taxpayer', icon: id, implies: [], requires: null, reuses: null, source: null, confirms: [], unsupported: false, label: id, hint: '', reason: null, ...over,
});
const tip = (id: string, over: Partial<Advice> = {}): Advice => ({
  id, kind: 'now', worth: 'medium', group: null, filing: [], topic: null, question: null, with: [], without: [], when: [], citation: '§ 9 EStG', source: 'https://example.org', title: id, text: '', depends: null, effect: null, reasons: [], ...over,
});
const person = (id: string, label: string): Entity => ({ id, kind: 'taxpayer', label, taxpayer_id: null, source_kind: null });
const job = (id: string, owner: string): Entity => ({ id, kind: 'source', label: null, taxpayer_id: owner, source_kind: 'employment' });

const list = [
  tip('repairs', { topic: 'craftsmen', worth: 'low' }),
  tip('laptop', { topic: 'work_costs', with: ['employment'], worth: 'high' }),
  tip('fees', { topic: 'work_costs', question: 'src.{source}.fees', with: ['employment'] }),
  tip('young', { topic: 'craftsmen', when: [{ of: 'taxpayer', when: 'birth_date', since: '2000-01-01' }] }),
  tip('couples', { kind: 'later', group: 'job', filing: ['joint'] }),
];

function caseWith(over: Partial<Case['assessment']> = {}, values: Case['values'] = {}): Case {
  return {
    catalogue: {
      ...catalogue,
      questions: [...catalogue.questions, question('src.{source}.fees', 'work', { entity: 'source', topic: 'work_costs' }), question('src.{source}.tools', 'work', { entity: 'source', topic: 'work_costs' })],
      groups: { job: { title: 'Arbeit', title_named: null, short: null }, home: { title: 'Wohnen', title_named: null, short: null } },
      topics: [topic('employment', 'job', { source: 'employment' }), topic('work_costs', 'job'), topic('craftsmen', 'home', { entity: 'household' })],
    },
    assessment: { ...assessment, entities: [person('p1', 'Anna'), job('s1', 'p1')], ...over },
    values: { 'tp.p1.birth_date': '1990-04-12', ...values },
  };
}
const found = (c: Case) => fitting(c, planSteps(c), list);

describe('saving tips', () => {
  it('chooses what fits the answers and leads to the tile that is still free', () => {
    expect(found(caseWith()).map(({ key, to, about }) => [key, to, about])).toEqual([
      ['laptop@p1', '/fall/1/los?s=g%3Ajob%3Ap1&add=work_costs', null],
      ['fees@p1', '/fall/1/los?s=g%3Ajob%3Ap1&add=work_costs', null],
      ['repairs@hh', '/fall/1/los?s=g%3Ahome%3Ahh&add=craftsmen', null],
    ]);
  });

  it('leads to the open question once the tile is chosen, and nowhere once it is answered', () => {
    const interview = { topics: { p1: { work_costs: true } } };
    const open = found(caseWith({ interview }));
    expect(open.map((f) => f.key)).toEqual(['fees@p1', 'repairs@hh']);
    expect(open[0]?.to).toBe('/fall/1/los?frage=src.s1.fees');
    expect(found(caseWith({ interview }, { 'src.s1.fees': '120' })).map((f) => f.key)).toEqual(['repairs@hh']);
  });

  it('asks both people of a joint return by name, one of them first', () => {
    const c = caseWith({ filing: 'joint', entities: [person('p1', 'Jana'), person('p2', 'Tom'), job('s1', 'p1'), job('s2', 'p2')] });
    const tips = found(c);
    expect(tips.filter((f) => f.advice.id === 'laptop').map((f) => f.about)).toEqual(['Jana', 'Tom']);
    expect(tips.find((f) => f.advice.id === 'couples')?.to).toBeNull();
    expect(byWorth(tips.filter((f) => f.to), null).map((f) => f.key)).toEqual(['laptop@p1', 'fees@p1', 'repairs@hh', 'laptop@p2', 'fees@p2']);
  });

  it('puts last what changes nothing at the moment', () => {
    const worth = (saves: string, above: string | null = null) => ({ saves, above, bound: null });
    const sorted = byWorth(found(caseWith()), { worth: { 'laptop@p1': worth('0.00'), 'fees@p1': worth('30.00', '430.00'), 'repairs@hh': worth('20.00') }, work: {}, couple: null, rate: null, burden: null, capital: null, special: null });
    expect(sorted.map((f) => f.advice.id)).toEqual(['fees', 'repairs', 'laptop']);
  });
});
