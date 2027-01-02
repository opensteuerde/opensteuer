// The flow against the real catalogue: which steps a case gets and how many.

import { execFileSync } from 'node:child_process';
import { describe, expect, it } from 'vitest';
import { need } from './conditions';
import { arrange } from './flow/drafts';
import { isChosen, isOpen, MAX_FIELDS, nextStep, planSteps, topicsOf, type Case, type FieldsStep, type Step } from './plan';
import { entryName } from './questions';
import { droppedTopics, groupChanges, withSeen, withTopics } from './save';
import { t } from './texts';
import type { Assessment, Catalogue, Entity } from './types';

// Vitest runs in web/; the catalogue belongs to the Python package next to it, which joins the base and the year.
const LOAD = 'import json,sys;from opensteuer_app.catalogue import load_catalogue;print(json.dumps(load_catalogue(int(sys.argv[1])).as_payload()))';
const realCatalogue = (year: number) =>
  JSON.parse(execFileSync('uv', ['run', '--locked', 'python', '-c', LOAD, String(year)], { encoding: 'utf8', maxBuffer: 2 ** 26 })) as Catalogue;

const catalogue = realCatalogue(2026);

/** A case as the start screen leaves it. */
function newCase(filing: Assessment['filing'] = 'single', children = 0): Case {
  const person = (id: string, label: string): Entity => ({ id, kind: 'taxpayer', label, taxpayer_id: null, source_kind: null });
  return {
    catalogue,
    values: {},
    assessment: {
      id: 1,
      household_id: 1,
      year: 2026,
      filing,
      label: 'Fall',
      interview: { children, seen: ['f:about:p1'] },
      entities: filing === 'joint' ? [person('p1', 'Anna'), person('p2', 'Ben')] : [person('p1', 'Anna')],
      child_links: [],
    },
  };
}

const fieldSteps = (c: Case) => planSteps(c).filter((s): s is FieldsStep => s.kind === 'fields');
const keys = (c: Case) => fieldSteps(c).flatMap((s) => s.questions.map((q) => q.key));

/** Answers what the step asks, the way the screens save it. */
function answer(c: Case, step: Step, chosen: string[]): Case {
  if (step.kind === 'summary' || step.kind === 'check') return c;
  if (step.kind === 'group') {
    const picked = step.topics.filter((t) => chosen.includes(t.id)).map((t) => t.id);
    return { ...c, assessment: { ...c.assessment, interview: withTopics(c.assessment.interview, step, picked, c.catalogue.topics) } };
  }
  const entities = [...c.assessment.entities];
  if (step.newSource) {
    const { id, owner, kind } = step.newSource;
    entities.push({ id, kind: 'source', label: 'Muster GmbH', taxpayer_id: owner, source_kind: kind });
  }
  const values = { ...c.values };
  for (const q of step.questions) values[q.key] = q.type === 'yes_no' ? false : q.type === 'checks' ? 'none' : q.type === 'choice' ? (q.options[0]?.value ?? '') : '1';
  return { ...c, values, assessment: { ...c.assessment, entities, interview: withSeen(c.assessment.interview, step.id) } };
}

function walk(start: Case, chosen: string[]) {
  let c = start;
  const visited: Step[] = [];
  let step = nextStep(c, planSteps(c), null);
  while (step.kind !== 'summary' && visited.length < 80) {
    visited.push(step);
    c = answer(c, step, chosen);
    step = nextStep(c, planSteps(c), step.id);
  }
  return { c, visited };
}

describe('step budget', () => {
  // The start screen with name, filing and children is the first step and not part of the plan.
  const START = 1;

  it('needs at most 12 steps for one employee with a certificate and a way to work', () => {
    const { visited } = walk(newCase(), ['employment', 'commute']);
    expect(START + visited.length).toBeLessThanOrEqual(12);
    expect(visited.map((s) => s.id)).toContain('f:commute:s1');
  });

  it('needs at most 11 steps when nothing special happened, one of them for the company car', () => {
    const { visited } = walk(newCase(), ['employment']);
    expect(START + visited.length).toBeLessThanOrEqual(11);
  });
});

describe('topic selection', () => {
  it('asks only the always-asked questions when nothing is chosen', () => {
    const { c } = walk(newCase(), []);
    expect(fieldSteps(c).flatMap((s) => s.questions).filter((q) => q.topic)).toEqual([]);
  });

  it('adds the questions of a chosen topic and of the topics it implies', () => {
    const { c } = walk(newCase(), ['commute']);
    expect(keys(c)).toContain('src.s1.commuting_km');
    expect(keys(c)).toContain('src.s1.gross_wage');
    expect(keys(c)).not.toContain('src.s1.home_office_days');
  });

  it('selects the topic of an imported fact', () => {
    const c = newCase();
    const fact = catalogue.questions.find((q) => q.topic === 'craftsmen' && q.entity === 'household')!;
    c.values = { [fact.key]: '500.00' };
    const topic = catalogue.topics.find((t) => t.id === 'craftsmen')!;
    expect(isChosen(c, topic, 'hh')).toBe(true);
    expect(keys(c)).toContain(fact.key);
  });

  it('names the stored facts and employers a deselected topic would delete', () => {
    const { c } = walk(newCase(), ['employment', 'commute']);
    const job = planSteps(c).find((s) => s.id === 'g:job:p1');
    if (job?.kind !== 'group') throw new Error('no job step');
    const dropped = droppedTopics(c, job, []);
    expect(dropped.find((d) => d.topic.id === 'employment')?.sources).toEqual(['s1']);
    expect(dropped.find((d) => d.topic.id === 'commute')?.keys).toContain('src.s1.commuting_km');
    expect(droppedTopics(c, job, ['employment', 'commute'])).toEqual([]);
  });

  it('still asks about the way to work after a certificate, and only if it is chosen', () => {
    const { c } = walk(newCase(), ['employment']);
    const commute = catalogue.topics.find((t) => t.id === 'commute')!;
    const read = (line18: string): Case => ({ ...c, values: { ...c.values, 'src.s1.commuting_tax_free_reimbursement': '0.00', 'src.s1.commuting_flat_taxed_reimbursement': line18 } });
    expect(isChosen(read('0.00'), commute, 'p1')).toBe(false);
    const paid = read('240.00');
    expect(isChosen(paid, commute, 'p1')).toBe(true);
    const step = planSteps(paid).find((s) => s.id === 'f:commute:s1')!;
    expect(isOpen(paid, step)).toBe(true);
  });

  it('offers the tiles for children only with a child', () => {
    const ids = (c: Case) => topicsOf(c, 'family', 'hh').map((t) => t.id);
    expect(ids(newCase())).not.toContain('childcare');
    expect(ids(newCase('single', 1))).toContain('childcare');
  });
});

describe('rental', () => {
  it('creates a property inside the flow and asks what the tiles say about it', () => {
    const { c, visited } = walk(newCase(), ['rental', 'rental_reduced']);
    const first = visited.find((s): s is FieldsStep => s.kind === 'fields' && s.screen === 'rental_object')!;
    expect(first.newSource).toEqual({ id: 's1', owner: 'p1', kind: 'rental' });
    expect(keys(c)).toContain('src.s1.rental_rent');
    expect(keys(c)).toContain('src.s1.rental_rent_monthly');
    expect(keys(c)).not.toContain('src.s1.gross_wage');
    expect(keys(c)).not.toContain('src.s1.rental_pv_kwp');
  });

  it('offers its tiles only to a landlord', () => {
    expect(walk(newCase(), []).visited.map((s) => s.id)).not.toContain('g:rental:p1');
    expect(walk(newCase(), ['rental']).visited.map((s) => s.id)).toContain('g:rental:p1');
  });

  it('needs at most 16 steps for one rented flat and nothing else', () => {
    expect(1 + walk(newCase(), ['rental']).visited.length).toBeLessThanOrEqual(16);
  });
});

describe('step grouping', () => {
  it('asks for the expenses of a business only when the app works out the profit', () => {
    const business = (values: Case['values']): Case => {
      const c = newCase();
      const entities = [...c.assessment.entities, { id: 's1', kind: 'source' as const, label: 'Laden', taxpayer_id: 'p1', source_kind: 'business' as const }];
      const interview = { ...c.assessment.interview, topics: { p1: { business: true, business_mobility: true, business_home_office: true } } };
      return { ...c, values, assessment: { ...c.assessment, entities, interview } };
    };
    const profit = business({ 'src.s1.cash_accounting': false });
    expect(topicsOf(profit, 'business', 'p1')).toEqual([]);
    expect(keys(profit)).toContain('src.s1.profit');
    const cash = business({ 'src.s1.cash_accounting': true, 'src.s1.eur_vehicle': 'business', 'src.s1.eur_vehicle_private_use': true, 'src.s1.eur_cars': '1' });
    expect(topicsOf(cash, 'business', 'p1').length).toBeGreaterThan(0);
    expect(keys(cash)).toContain('src.s1.home_office_days');
    const cars = fieldSteps(cash).filter((s) => s.screen.startsWith('business_car')).map((s) => s.screen);
    expect(cars).toEqual(['business_cars', 'business_car', 'business_car_costs', 'business_car_use', 'business_car_km']);
    const electric = { ...cash, values: { ...cash.values, 'src.s1.eur_car_1_fuel': 'electric' } };
    expect(fieldSteps(electric).map((s) => s.screen)).toContain('business_car_electric');
  });

  it('offers the tiles about other countries behind one tile and drops them together with it', () => {
    let c = newCase();
    expect(topicsOf(c, 'abroad', 'hh')).toEqual([]);
    const special = () => planSteps(c).find((s) => s.id === 'g:special:hh') as Step;
    c = answer(c, special(), ['abroad']);
    c = answer(c, planSteps(c).find((s) => s.id === 'g:abroad:hh') as Step, ['abroad_income']);
    c = { ...c, values: { 'tp.p1.abroad_items': '2', 'tp.p1.abroad_1_type': 'wages', 'tp.p1.abroad_1_method': 'exempt' } };
    const items = fieldSteps(c).filter((s) => s.screen.startsWith('abroad_item'));
    expect(items.map((s) => s.id)).toEqual(['f:abroad_item:p1:1', 'f:abroad_item_rules:p1:1', 'f:abroad_item:p1:2']);
    expect(items[2]?.removable?.keys).toContain('tp.p1.abroad_2_proof');
    expect(droppedTopics(c, special() as never, []).map((d) => d.topic.id)).toEqual(['abroad_income']);
    c = answer({ ...c, values: {} }, special(), []);
    expect(topicsOf(c, 'abroad', 'hh')).toEqual([]);
  });

  it('names entries by their country or place instead of a number', () => {
    let c = newCase();
    c = answer(c, planSteps(c).find((s) => s.id === 'g:special:hh') as Step, ['abroad']);
    c = answer(c, planSteps(c).find((s) => s.id === 'g:abroad:hh') as Step, ['abroad_income']);
    const values = { 'tp.p1.abroad_items': '4', 'tp.p1.abroad_1_state': 'schweiz', 'tp.p1.abroad_2_state': 'italien', 'tp.p1.abroad_3_state': 'schweiz' };
    const items = fieldSteps({ ...c, values }).filter((s) => s.screen === 'abroad_item');
    expect(items.map((s) => s.about)).toEqual(['Schweiz (1)', 'Italien', 'Schweiz (3)', 'Eintrag 4']);
    const texts = items[1]?.questions.map((q) => q.text?.question);
    expect(texts).toContain('Wofür hast du das Geld bei Eintrag „Italien“ bekommen?');
    // The question about the country itself keeps the number.
    expect(texts).toContain('Aus welchem Land kam das Geld bei Eintrag 2?');
    expect(items[1]?.questions.map((q) => q.key)).toContain('tp.p1.abroad_2_type');
  });

  it('names a trip by the city, or by the country for its other places', () => {
    const at = (n: number, place: string) => entryName(catalogue.questions, `src.s1.trip_abroad_${n}_days_full`, { [`src.s1.trip_abroad_${n}_place`]: place });
    expect(at(1, 'frankreich__paris')).toBe('Paris');
    expect(at(2, 'frankreich__im_uebrigen')).toBe('Frankreich');
    expect(at(3, 'luxemburg')).toBe('Luxemburg');
    expect(at(4, 'not_listed')).toBeNull();
  });

  it('asks for the tax paid abroad also when nobody knows whether Germany taxes the income', () => {
    let c = newCase();
    c = answer(c, planSteps(c).find((s) => s.id === 'g:special:hh') as Step, ['abroad']);
    c = answer(c, planSteps(c).find((s) => s.id === 'g:abroad:hh') as Step, ['abroad_income']);
    const asked = (method: string) =>
      fieldSteps({ ...c, values: { 'tp.p1.abroad_items': '1', 'tp.p1.abroad_1_type': 'other', 'tp.p1.abroad_1_method': method }, result: undefined })
        .flatMap((s) => s.questions.filter((q) => need(q, { 'tp.p1.abroad_1_type': 'other', 'tp.p1.abroad_1_method': method, 'tp.p1.abroad_items': '1' }) === 'required'))
        .map((q) => q.key.replace('tp.p1.abroad_', ''));
    expect(asked('unknown')).toEqual(asked('credit'));
    expect(asked('unknown')).toContain('1_tax_paid');
    expect(asked('unknown')).toContain('rare_cases');
  });

  it('keeps a step open while the number of its entries is missing', () => {
    const c = answer(newCase(), planSteps(newCase()).find((s) => s.id === 'g:job:p1') as Step, ['employment', 'travel']);
    const entities = [...c.assessment.entities, { id: 's1', kind: 'source' as const, label: 'Muster GmbH', taxpayer_id: 'p1', source_kind: 'employment' as const }];
    const trip: Case = { ...c, values: { 'src.s1.travel_abroad': true }, assessment: { ...c.assessment, entities } };
    const count = (x: Case) => fieldSteps(x).find((s) => s.screen === 'trip_abroad')?.lists[0];
    expect(count(trip)).toMatchObject({ screen: 'trip_abroad_item', count: 0, open: true });
    expect(count({ ...trip, values: { ...trip.values, 'src.s1.trip_abroad_items': '0' } })?.open).toBe(false);
  });

  it('names what the button for another entry adds', () => {
    const first = new Map<string, string>();
    const typed = catalogue.questions.filter((q) => q.typed_count).map((q) => q.key.split('.').pop());
    for (const q of catalogue.questions) if (q.repeat && !typed.includes(q.repeat) && !first.has(q.repeat)) first.set(q.repeat, q.screen);
    expect([...first.values()].filter((screen) => !t.step.addItem[screen])).toEqual([]);
  });

  it('creates the employer on the first certificate step and offers another after the last step', () => {
    const c = newCase();
    const job = planSteps(c).find((s) => s.id === 'g:job:p1')!;
    const chosen = answer(c, job, ['employment']);
    const first = fieldSteps(chosen).find((s) => s.unit === 's1')!;
    expect(first.newSource).toEqual({ id: 's1', owner: 'p1', kind: 'employment' });
    const saved = answer(chosen, first, []);
    expect(fieldSteps(saved).every((s) => s.newSource === null)).toBe(true);
    expect(fieldSteps(saved).filter((s) => s.addSource).map((s) => s.unit)).toEqual(['s1']);
  });

  it('opens at most five inputs on a step; the contributions also ask for sick pay and the subsidy', () => {
    const everything = catalogue.topics.filter((t) => !t.unsupported).map((t) => t.id);
    const { c } = walk(newCase('joint', 2), everything);
    for (const step of fieldSteps(c)) {
      const inputs = arrange(step.questions, c.values, step.newSource ? MAX_FIELDS - 1 : MAX_FIELDS).open.length;
      const limit = step.screen === 'cert_b' ? MAX_FIELDS + 2 : MAX_FIELDS;
      expect.soft(inputs, step.id).toBeLessThanOrEqual(limit);
    }
  });

  it('finishes one person before the other in a joint filing', () => {
    const { visited } = walk(newCase('joint'), ['employment']);
    const owners = visited.filter((s) => 'owner' in s && s.owner !== 'hh').map((s) => (s as FieldsStep).owner);
    expect(owners.lastIndexOf('p1')).toBeLessThan(owners.indexOf('p2'));
  });
});

describe('rare subjects', () => {
  const withSource = (kind: string, values: Case['values'], topics: string[]): Case => {
    const c = newCase();
    const entities = [...c.assessment.entities, { id: 's1', kind: 'source' as const, label: 'Hof', taxpayer_id: 'p1', source_kind: kind }];
    const interview = { ...c.assessment.interview, topics: { p1: Object.fromEntries(topics.map((id) => [id, true])) } };
    return { ...c, values, assessment: { ...c.assessment, entities, interview } };
  };
  const shown = (c: Case) => fieldSteps(c).flatMap((s) => [...arrange(s.questions, c.values).open, ...arrange(s.questions, c.values).more].map((q) => `${s.id} ${q.key}`));
  const tiles = (c: Case, group: string, owner = 'p1') => topicsOf(c, group, owner).map((t) => t.id);

  it('asks a farm for its financial years and offers the tiles that fit the method', () => {
    const base = { 'src.s1.cash_accounting': false, 'src.s1.farm_average_rate': true, 'src.s1.farm_financial_year': 'july', 'src.s1.farm_years': '2' };
    const farm = withSource('agriculture', base, ['agriculture', 'farm_forest']);
    expect(tiles(farm, 'farm')).toEqual(['farm_special_uses', 'farm_forest', 'farm_other_receipts', 'damaged_wood', 'farm_smoothing']);
    expect(shown(farm)).toContain('f:farm_year:s1:2 src.s1.farm_year_2_area');
    expect(shown(farm)).toContain('f:farm_forest:s1:1 src.s1.farm_year_1_wood_felled');
    expect(shown(farm).filter((k) => /_profit$|_months$|\.profit$|trade_tax/.test(k))).toEqual([]);
    // The number of years is typed in, so no year can be removed from its own step.
    expect(fieldSteps(farm).filter((s) => s.screen === 'farm_year').map((s) => s.removable)).toEqual([null, null]);

    const accounts = withSource('agriculture', { ...base, 'src.s1.farm_average_rate': false, 'src.s1.farm_financial_year': 'other' }, ['agriculture']);
    expect(tiles(accounts, 'farm')).toEqual(['damaged_wood', 'farm_smoothing']);
    expect(shown(accounts).filter((k) => k.startsWith('f:farm_year:s1:1')).map((k) => k.split('farm_year_1_')[1])).toEqual(['months', 'months_in_year', 'profit']);

    const cash = withSource('agriculture', { 'src.s1.cash_accounting': true }, ['agriculture', 'business_mobility']);
    expect(shown(cash)).not.toContain('f:farm:s1 src.s1.farm_average_rate');
    expect(tiles(cash, 'business')).toContain('business_mobility');
    expect(shown(cash)).toContain('f:business_mobility:s1 src.s1.eur_vehicle');
  });

  it('keeps farm questions away from a business and business tiles away from a farm', () => {
    const shop = withSource('business', { 'src.s1.cash_accounting': false }, ['business']);
    expect(shown(shop).filter((k) => /farm_|wood_/.test(k))).toEqual([]);
    expect(tiles(shop, 'farm')).toEqual([]);
  });

  it('asks about the tax-free wages of pensioners only near the retirement age', () => {
    const born = (day: string) => shown(withSource('employment', { 'tp.p1.birth_date': day }, ['employment'])).filter((k) => k.includes('active_pension'));
    expect(born('1961-01-01')).toEqual([]);
    expect(born('1960-12-31')).toHaveLength(4);
  });

  it('asks church questions only of members, and about one member of a couple without a tile', () => {
    const single = (member: boolean): Case => ({ ...newCase(), values: { 'tp.p1.church_member': member } });
    expect(tiles(single(false), 'special', 'hh')).not.toContain('church_change');
    expect(tiles(single(true), 'special', 'hh')).toContain('church_change');
    expect(shown(single(true)).filter((k) => k.includes('church_share'))).toEqual([]);
    // The form prints the denomination of every member.
    const denominations = (c: Case) => shown(c).filter((k) => k.includes('church_denomination'));
    expect([denominations(single(false)), denominations(single(true))]).toEqual([[], ['f:about:p1 tp.p1.church_denomination']]);
    const couple = (other: boolean): Case => ({ ...newCase('joint'), values: { 'tp.p1.church_member': false, 'tp.p2.church_member': other } });
    expect(shown(couple(false)).filter((k) => k.includes('church_share'))).toEqual([]);
    expect(shown(couple(true)).filter((k) => k.includes('church_share'))).toEqual(['f:church_share:hh hh.church_fee_special_case']);
  });

  it('offers the rarer capital income behind one tile and drops it together with it', () => {
    const { c } = walk(newCase(), ['capital_other', 'insurance_payout']);
    const money = planSteps(c).find((s) => s.id === 'g:money:p1');
    if (money?.kind !== 'group') throw new Error('no money step');
    expect(tiles(c, 'capital')).toContain('insurance_payout');
    expect(tiles(newCase(), 'capital')).toEqual([]);
    const without = withTopics(c.assessment.interview, money, [], catalogue.topics);
    expect(without.topics?.p1?.insurance_payout).toBe(false);
  });

  it('asks an insurance contract by the rules of its year', () => {
    const contract = (day: string) => shown({ ...withSource('employment', { 'tp.p1.insurance_items': '1', 'tp.p1.insurance_1_contract_date': day }, ['insurance_payout']) }).filter((k) => k.includes('insurance_1_')).map((k) => k.split('insurance_1_')[1]);
    expect(contract('2004-12-31')).toEqual(['contract_date', 'old_tax_free', 'bought_or_managed']);
    expect(contract('2005-01-01')).toEqual(['contract_date', 'bought_or_managed', 'payment_date', 'payout', 'premiums', 'fund_part']);
  });

  it('asks about the own net income only where it limits the maintenance', () => {
    const base = newCase('single', 1);
    const asked = (relation: string, business = false) => {
      const entities = business ? [...base.assessment.entities, { id: 's1', kind: 'source' as const, label: 'A', taxpayer_id: 'p1', source_kind: 'business' }] : base.assessment.entities;
      const values = { 'hh.support_paid': '100', 'hh.support_persons': '1', 'hh.support_1_relation': relation };
      return fieldSteps({ ...base, values, assessment: { ...base.assessment, entities } }).map((s) => s.screen).filter((s) => s.startsWith('support'));
    };
    expect(asked('spouse')).toEqual(['support', 'support_person']);
    expect(asked('other')).toEqual(['support', 'support_person', 'support_net', 'support_tax_free']);
    expect(asked('other', true)).toEqual(['support', 'support_person', 'support_net', 'support_profit', 'support_tax_free']);
    expect(asked('household')).toEqual(['support', 'support_person', 'support_net', 'support_tax_free', 'support_children']);
  });

  it('stores what a household tile says about the only employer and asks with several', () => {
    const one = { ...withSource('employment', {}, ['employment']) };
    const home = planSteps(one).find((s) => s.id === 'g:home:hh');
    if (home?.kind !== 'group') throw new Error('no home step');
    expect(groupChanges(one, home, ['moving_costs']).facts).toEqual({ 'src.s1.moving': true });
    expect(groupChanges(one, home, []).facts).toEqual({});
    const second = { id: 's2', kind: 'source' as const, label: 'B', taxpayer_id: 'p1', source_kind: 'employment' };
    const interview = { ...one.assessment.interview, topics: { ...one.assessment.interview.topics, hh: { moving_costs: true } } };
    const two: Case = { ...one, assessment: { ...one.assessment, interview, entities: [...one.assessment.entities, second] } };
    expect(groupChanges(two, home, ['moving_costs']).facts).toEqual({});
    expect(shown(two)).toContain('f:moving:s2 src.s2.moving');
    // The button for another employer stays with the certificates.
    expect(fieldSteps(two).filter((s) => s.addSource).every((s) => s.group === 'job')).toBe(true);
  });
});

describe('business trips', () => {
  const traveller = (kind: string, topic: string[], values: Case['values'] = {}, way?: 'trips' | 'totals'): Case => {
    const c = newCase();
    const entities = [...c.assessment.entities, { id: 's1', kind: 'source' as const, label: 'Muster', taxpayer_id: 'p1', source_kind: kind }];
    const interview = { ...c.assessment.interview, topics: { p1: Object.fromEntries(topic.map((id) => [id, true])) } };
    return { ...c, values: { 'src.s1.business_travel': true, ...values }, assessment: { ...c.assessment, entities, interview, ...(way ? { trips: { s1: way } } : {}) } };
  };
  const asked = (c: Case) => fieldSteps(c).filter((s) => s.unit === 's1').flatMap((s) => s.questions).filter((q) => /\.(travel|trip_abroad)_/.test(q.key));

  it('asks a business nothing about an employer, unless an old answer has to be taken back', () => {
    const business = asked(traveller('self_employed', ['self_employed', 'business_trips'], { 'src.s1.cash_accounting': true }));
    expect(business.map((q) => q.key.slice(7))).toContain('travel_days_full');
    expect(business.filter((q) => /reimbursement|_(breakfast|lunch|dinner|meal)|car_km/.test(q.key))).toEqual([]);
    const old = asked(traveller('self_employed', ['self_employed', 'business_trips'], { 'src.s1.cash_accounting': true, 'src.s1.travel_reimbursement': '80' }));
    expect(old.map((q) => q.key)).toContain('src.s1.travel_reimbursement');
    expect(asked(traveller('employment', ['employment', 'travel'])).map((q) => q.key)).toContain('src.s1.travel_reimbursement');
  });

  it('speaks to employees without naming a business of their own', () => {
    const texts = asked(traveller('employment', ['employment', 'travel'])).map((q) => JSON.stringify([q.text?.question, q.text?.hint, q.text?.help]));
    expect(texts.filter((text) => /eigenen Betrieb|trag 0 ein|davon/.test(text))).toEqual([]);
  });

  it('has one step for the list of trips, which holds every yearly question', () => {
    const values = { 'src.s1.travel_abroad': true, 'src.s1.trip_abroad_items': '1' };
    const screens = (way: 'trips' | 'totals') => [...new Set(fieldSteps(traveller('employment', ['employment', 'travel'], values, way)).map((s) => s.screen).filter((s) => /^(travel|trip_)/.test(s)))];
    expect(screens('trips')).toEqual(['travel']);
    expect(screens('totals').length).toBeGreaterThan(2);
  });
});
