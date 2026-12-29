// The Python counterpart of the flow (pakete/app/src/opensteuer_app/interview_plan.py, for other people's assistants)
// has to plan exactly what the app plans. Both get the same invented cases, at every step of the way.

import { execFileSync } from 'node:child_process';
import { describe, expect, it } from 'vitest';
import { isOpen, missingIn, planSteps, type Case, type GroupStep, type Step } from './plan';
import { matchKey } from './questions';
import { groupChanges, sourceChanges, withSeen } from './save';
import { fitting } from './savings/advice';
import type { Advice, Assessment, Catalogue, Changes, Entity } from './types';

const python = (code: string, input: string): string =>
  execFileSync('uv', ['run', '--locked', 'python', '-c', code], { input, encoding: 'utf8', maxBuffer: 2 ** 28 });

const YEAR = 2025;
const { catalogue, advice } = JSON.parse(
  python(
    'import json,sys;from opensteuer_app import advice,catalogue;y=int(sys.stdin.read());print(json.dumps({"catalogue":catalogue.load_catalogue(y).as_payload(),"advice":advice.as_payload(y)}))',
    String(YEAR),
  ),
) as { catalogue: Catalogue; advice: Advice[] };

const PLAN = `
import json, sys
from opensteuer_app import interview_plan as plan
from opensteuer_app.catalogue import load_catalogue

def shown(case, step):
    base = {"id": step.id, "title": step.title, "open": plan.is_open(case, step), "owner": step.owner}
    if step.kind == "group":
        return {**base, "topics": [t.id for t in step.topics]}
    return {
        **base,
        "questions": [q.key for q in step.questions],
        "asked": [q.texts(case.catalogue)["question"] for q in step.questions if "n" not in q.ids],
        "help": [q.texts(case.catalogue)["help"] for q in step.questions if "n" not in q.ids],
        "missing": [q.key for q in plan.missing_in(case, step)],
        "lists": [[l.key, l.count, l.open] for l in step.lists],
        "child": step.new_child,
        "source": step.new_source and step.new_source.id,
    }

results = []
for given in json.load(sys.stdin):
    case = plan.Case(load_catalogue(given["assessment"]["year"]), given["assessment"], given["values"], given["missing"])
    steps = plan.plan_steps(case)
    groups = [step for step in steps if step.kind == "group"]
    new = [step.new_source for step in steps if step.kind == "fields" and step.new_source]
    results.append({
        "steps": [shown(case, step) for step in steps],
        "changes": [plan.group_changes(case, step, given["chosen"]) for step in groups],
        "sources": [plan.source_facts(case, one) for one in new],
        "advice": [[advice.id, owner] for advice, owner, _ in plan.fitting_advice(case, steps)],
    })
print(json.dumps(results))
`;

interface Given {
  c: Case;
  /** Tiles that the changes of a page are worked out with. */
  chosen: string[];
}

function shown(c: Case, step: Step) {
  if (step.kind === 'summary' || step.kind === 'check') throw new Error('not a step with questions');
  const base = { id: step.id, title: step.title, open: isOpen(c, step), owner: step.owner };
  if (step.kind === 'group') return { ...base, topics: step.topics.map((t) => t.id) };
  const single = step.questions.filter((q) => !q.repeat);
  return {
    ...base,
    questions: step.questions.map((q) => q.key),
    asked: single.map((q) => q.text?.question),
    help: single.map((q) => q.text?.help),
    missing: missingIn(c, step).map((q) => q.key),
    lists: step.lists.map((l) => [l.countKey, l.count, l.open]),
    child: step.newChild,
    source: step.newSource?.id ?? null,
  };
}

function expected({ c, chosen }: Given) {
  const steps = planSteps(c);
  const groups = steps.filter((s): s is GroupStep => s.kind === 'group');
  return {
    steps: steps.filter((s) => s.kind !== 'summary' && s.kind !== 'check').map((s) => shown(c, s)),
    changes: groups.map((s) => {
      const { facts, remove, interview } = groupChanges(c, s, chosen);
      return { facts, remove, interview };
    }),
    sources: steps.flatMap((s) => (s.kind === 'fields' && s.newSource ? [sourceChanges(c, s.newSource, 'X').facts] : [])),
    advice: fitting(c, steps, advice).map((tip) => [tip.advice.id, tip.owner]),
  };
}

const person = (id: string, label: string): Entity => ({ id, kind: 'taxpayer', label, taxpayer_id: null, source_kind: null });

function start(people: string[], children = 0, more: Partial<Assessment> = {}): Case {
  return {
    catalogue,
    values: {},
    assessment: {
      id: 1,
      household_id: 1,
      year: YEAR,
      filing: people.length > 1 ? 'joint' : 'single',
      label: people.join(' und '),
      interview: { children },
      entities: people.map((name, i) => person(`p${i + 1}`, name)),
      child_links: [],
      ...more,
    },
  };
}

function apply(c: Case, changes: Changes): Case {
  const values = { ...c.values };
  for (const [key, value] of Object.entries(changes.facts ?? {})) {
    if (value === null) delete values[key];
    else values[key] = value;
  }
  const added = (changes.add ?? []).map((e) => ({ id: e.id, kind: e.kind, label: e.label ?? null, taxpayer_id: e.taxpayer_id ?? null, source_kind: e.source_kind ?? null })) as Entity[];
  const links = (changes.add ?? []).flatMap((e) => (e.links ?? []).map((l) => ({ child_id: e.id, taxpayer_id: l.taxpayer_id, relation: l.relation })));
  const entities = [...c.assessment.entities.filter((e) => !changes.remove?.includes(e.id)), ...added];
  return { ...c, values, assessment: { ...c.assessment, interview: changes.interview ?? c.assessment.interview, entities, child_links: [...c.assessment.child_links, ...links] } };
}

/** The case after one step was answered. `say` answers instead of the usual value, `i` varies the usual ones. */
function answer(c: Case, at: Step, chosen: string[], say: Record<string, boolean | string>, i: number): Case {
  if (at.kind === 'group') return apply(c, groupChanges(c, at, chosen));
  if (at.kind !== 'fields') return c;
  if (at.newSource) c = apply(c, sourceChanges(c, at.newSource, `Quelle ${at.newSource.id}`));
  if (at.newChild) {
    const links = c.assessment.entities.filter((e) => e.kind === 'taxpayer').map((p) => ({ taxpayer_id: p.id, relation: 'own' }));
    c = apply(c, { add: [{ kind: 'child', id: at.newChild, label: `Kind ${at.newChild}`, links }] });
  }
  const usual = (type: string, options: { value: string }[]) => {
    const fixed: Record<string, boolean | string> = { yes_no: i % 2 === 0, checks: 'none', days: 'none', date: '1985-04-03', text: 'Beispiel' };
    return type === 'choice' ? (options[i % options.length]?.value ?? '') : (fixed[type] ?? '12');
  };
  const facts: Record<string, boolean | string> = {};
  for (const q of at.questions) facts[q.key] = say[q.key.split('.').pop() as string] ?? usual(q.type, q.options);
  for (const l of at.lists) facts[l.countKey] = say[l.countKey.split('.').pop() as string] ?? '2';
  return apply(c, { facts, interview: withSeen(c.assessment.interview, at.id) });
}

/** Goes through the case like a person and keeps every state on the way; `wide` answers all open steps at once, with yes. */
function walk(first: Case, chosen: string[], say: Record<string, boolean | string> = {}, wide = false): Given[] {
  const states: Given[] = [{ c: first, chosen }];
  let c = first;
  for (let i = 0; i < 60; i++) {
    const open = planSteps(c).filter((s) => (s.kind === 'group' || s.kind === 'fields') && isOpen(c, s) && !c.assessment.interview.seen?.includes(s.id));
    if (!open.length) break;
    for (const at of wide ? open : open.slice(0, 1)) c = answer(c, at, chosen, say, wide ? 2 * i : i);
    states.push({ c, chosen });
  }
  // The calculation misses what was answered: it has to be asked for again, on its step or at the end.
  const gone = Object.keys(c.values).filter((_, i) => i % 7 === 0);
  const values = Object.fromEntries(Object.entries(c.values).filter(([key]) => !gone.includes(key)));
  states.push({ c: { ...c, values, result: { missing: gone.map((key) => ({ key })) } as unknown as Case['result'] }, chosen });
  // Fewer tiles than before: what would be deleted.
  states.push({ c, chosen: chosen.slice(1) });
  return states;
}

const all = (groups: string[]) => catalogue.topics.filter((t) => groups.includes(t.group)).map((t) => t.id);
const source = (id: string, owner: string, source_kind: string): Entity => ({ id, kind: 'source', label: null, taxpayer_id: owner, source_kind });

const CASES: Record<string, () => Given[]> = {
  'an employee': () => walk(start(['Anna']), ['employment', 'commute', 'home_office', 'work_costs', 'travel', 'donations'], { church_member: true }),
  'a couple with children': () => walk(start(['Anna', 'Ben'], 2), ['employment', 'commute', 'childcare', 'child_education', 'child_transfer', 'child_disability', 'craftsmen', 'services', 'disability', 'church_change'], { church_member: true }),
  'a couple of which one is in a church': () => {
    const c = start(['Anna', 'Ben']);
    return walk({ ...c, values: { 'tp.p1.church_member': true, 'tp.p2.church_member': false } }, ['employment', 'church_other', 'marriage']);
  },
  'a pensioner': () => walk(start(['Karl']), ['pension_received', 'illness', 'other_burdens', 'services', 'basis_pension', 'capital'], { birth_date: '1950-02-01' }),
  'a landlord': () => walk(start(['Lea']), ['employment', ...all(['rental']), 'rental', 'monument', 'loss']),
  'somebody self-employed': () => walk(start(['Mia']), ['business', ...all(['business'])], { cash_accounting: true }),
  'a farmer': () => walk(start(['Ole']), ['agriculture', ...all(['farm'])], { farm_average_rate: true }),
  'investments and other countries': () => walk(start(['Pia'], 1), ['employment', 'capital', 'funds', 'capital_other', ...all(['capital']), 'abroad', ...all(['abroad'])]),
  'support and everything of the family': () => walk(start(['Jan', 'Eva'], 1), ['business', ...all(['family', 'special'])], { support_persons: '2', cash_accounting: true }),
  // Every tile there is, so that the walks together meet most questions of the catalogue.
  'somebody with everything': () => walk(start(['Kim'], 1), catalogue.topics.map((t) => t.id), { support_persons: '2', energy_objects: '1' }, true),
  'a couple with everything': () => walk(start(['Kim', 'Toni'], 1), catalogue.topics.map((t) => t.id), { birth_date: '1950-02-01' }, true),
  'two employers and trips one by one': () => {
    const c = start(['Anna']);
    const entities = [...c.assessment.entities, source('s1', 'p1', 'employment'), source('s2', 'p1', 'employment')];
    const values = { 'src.s1.business_travel': true, 'src.s1.travel_days_partial': '3', 'src.s1.commuting_tax_free_reimbursement': '0.00' };
    return walk({ ...c, values, assessment: { ...c.assessment, entities, trips: { s1: 'trips' } } }, ['employment', 'travel', 'commute', 'home_office']);
  },
  'a case started from the year before': () => {
    const c = start(['Anna']);
    const entities = [...c.assessment.entities, source('s1', 'p1', 'employment')];
    const interview = { children: 0, from_year: YEAR - 1, topics: { p1: { employment: true, commute: true } } };
    const previous = { year: YEAR - 1, values: { 'src.s1.other_work_expenses': '120.00' }, carryforwards: [], complete: true };
    return walk({ ...c, values: { 'tp.p1.birth_date': '1985-04-03', 'src.s1.commuting_km': '18' }, assessment: { ...c.assessment, entities, interview, previous } as Assessment }, ['employment', 'commute', 'work_costs']);
  },
};

describe('the flow in Python', () => {
  const states = Object.entries(CASES).map(([name, make]) => ({ name, given: make() }));
  const answers = JSON.parse(
    python(PLAN, JSON.stringify(states.flatMap(({ given }) => given.map(({ c, chosen }) => ({ assessment: c.assessment, values: c.values, chosen, missing: (c.result?.missing ?? []).map((m) => m.key) }))))),
  ) as ReturnType<typeof expected>[];
  let from = 0;
  it.each(states.map(({ name, given }) => ({ name, given, at: (from += given.length) - given.length })))('plans $name like the app, at every step', ({ given, at }) => {
    expect(given.length).toBeGreaterThan(5);
    given.forEach((one, i) => {
      // As JSON, like the answer of the other side: without what is undefined.
      expect(answers[at + i]).toEqual(JSON.parse(JSON.stringify(expected(one))));
    });
  });

  it('meets most questions of the catalogue on the way', () => {
    const planned = new Set(answers.flatMap((a) => a.steps.flatMap((s) => ('questions' in s ? [...(s.questions ?? []), ...(s.lists ?? []).map((l) => l[0] as string)] : []))));
    const met = new Set([...planned].map((key) => matchKey(catalogue.questions, key)?.pattern.key));
    // The rest hangs on rare combinations; each of them is held back by the same kinds of conditions.
    expect(met.size).toBeGreaterThan(catalogue.questions.length * 0.85);
  });
});
