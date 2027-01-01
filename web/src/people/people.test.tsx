import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { arrange } from '../flow/drafts';
import { blockingSteps, CHECK, isOpen, nextStep, planSteps, type Case, type FieldsStep } from '../plan';
import { assessment, catalogue, question, renderApp, years } from '../test-utils';
import type { Assessment, Catalogue, Deadline, Entity, Topic } from '../types';
import { areaChanges, areasOf, confirmation, isEmpty, removal } from './check';
import { dueText } from './due';
import { changeOf, initials, peopleOf, sourceFor, startable } from './model';

const person = (id: string, label: string): Entity => ({ id, kind: 'taxpayer', label, taxpayer_id: null, source_kind: null });
const employer = (id: string, label: string): Entity => ({ id, kind: 'source', label, taxpayer_id: 'p1', source_kind: 'employment' });
const caseOfYear = (id: number, year: number, over: Partial<Assessment> = {}): Assessment => ({ ...assessment, id, year, ...over });

describe('people and their years', () => {
  it('puts the years of the same people into one entry, the newest first', () => {
    const people = peopleOf([caseOfYear(1, 2024), caseOfYear(2, 2025, { label: 'Ben' }), caseOfYear(3, 2026), caseOfYear(4, 2025, { household_id: 2 })]);
    expect(people.map((p) => [p.label, p.cases.map((a) => a.id)])).toEqual([
      ['Fall', [3, 1]],
      ['Ben', [2]],
      ['Fall', [4]],
    ]);
  });

  it('offers the next year and the earlier ones that can still be filed', () => {
    const open = years.deadlines[2025] as Deadline;
    const deadlines = { 2022: { ...open, voluntary_over: true }, 2023: open, 2024: open, 2025: open, 2026: open };
    const [people] = peopleOf([caseOfYear(1, 2025)]);
    expect(startable(people!, [2022, 2023, 2024, 2025, 2026], deadlines)).toEqual({ next: 2026, earlier: [2024, 2023] });
    const [both] = peopleOf([caseOfYear(1, 2024), caseOfYear(2, 2026)]);
    expect(startable(both!, [2024, 2025, 2026], deadlines)).toEqual({ next: null, earlier: [2025] });
    expect(sourceFor(both!, 2025).id).toBe(1);
    expect(sourceFor(both!, 2023).id).toBe(1);
  });

  it('never names the voluntary day without the one for people who have to file', () => {
    const { 2025: past, 2026: running } = years.deadlines as Record<number, Deadline>;
    expect(dueText(2025, past)).toBe('Freiwillig bis 31.12.2029. Wer abgeben muss, hatte bis 31.07.2026 Zeit, mit Steuerberatung bis 01.03.2027.');
    expect(dueText(2026, running)).toBe('2026 läuft noch. Abgeben geht ab Januar 2027.');
    expect(dueText(2026, { ...running!, running: false })).toBe('Abgeben bis 02.08.2027, mit Steuerberatung bis 29.02.2028. Freiwillig hast du bis 31.12.2030 Zeit.');
    expect(dueText(2020, null)).toBeNull();
  });

  it('marks people by their first letters', () => {
    expect(['Jana und Tom', 'Edda', 'Karl Heinz Maria', 'Özlem'].map(initials)).toEqual(['JT', 'E', 'KH', 'Ö']);
  });

  it('tells the server only what changes about the people', () => {
    const single = caseOfYear(1, 2025, { entities: [person('p1', 'Jana')] });
    const joint = caseOfYear(1, 2025, { filing: 'joint', entities: [person('p1', 'Jana'), person('p2', 'Tom')] });
    expect(changeOf(single, 'separate', 'p1', '')).toEqual({ filing: 'separate' });
    expect(changeOf(single, 'joint', undefined, ' Tom ')).toEqual({ filing: 'joint', partner: 'Tom', label: 'Jana und Tom' });
    expect(changeOf(joint, 'joint', undefined, '')).toEqual({ filing: 'joint' });
    expect(changeOf(joint, 'single', 'p2', '')).toEqual({ filing: 'single', person: 'p2', label: 'Tom' });
  });
});

// -- a case that was started from another year ---------------------------------------------------------------

const topic = (id: string, over: Partial<Topic> = {}): Topic => ({
  id, group: 'job', entity: 'taxpayer', icon: 'work', implies: [], requires: null, reuses: null, source: null, confirms: [], unsupported: false, label: `Kachel ${id}`, hint: '', reason: null, ...over,
});

const work: Catalogue = {
  ...catalogue,
  questions: [
    question('tp.{taxpayer}.birth_date', 'about', { type: 'date', required: true, lasting: true }),
    question('src.{source}.wage', 'wage', { entity: 'source', required: true, topic: 'employment' }),
    question('src.{source}.km', 'commute', { entity: 'source', type: 'number', topic: 'commute', lasting: true }),
    question('src.{source}.days', 'commute', { entity: 'source', type: 'number', topic: 'commute' }),
    question('src.{source}.tools', 'commute', { entity: 'source', type: 'number', topic: 'commute', lasting: true }),
    question('src.{source}.tool_{n}_price', 'tool', { entity: 'source', topic: 'commute', lasting: true, repeat: 'tools' }),
    question('hh.gift', 'gifts', { entity: 'household', topic: 'gifts' }),
  ],
  topics: [topic('employment', { source: 'employment' }), topic('commute', { implies: ['employment'] }), topic('gifts', { group: 'provision' })],
  screens: [
    { id: 'about', group: 'about', title: 'Du', title_named: null, short: null },
    { id: 'wage', group: 'job', title: 'Lohn', title_named: null, short: null },
    { id: 'commute', group: 'job', title: 'Weg', title_named: null, short: null },
    { id: 'tool', group: 'job', title: 'Gekauftes', title_named: null, short: null },
    { id: 'gifts', group: 'provision', title: 'Spenden', title_named: null, short: null },
  ],
  groups: { job: { title: 'Arbeit?', title_named: null, short: null }, provision: { title: 'Spenden?', title_named: null, short: null } },
};

function takenOver(): Case {
  return {
    catalogue: work,
    assessment: {
      ...assessment,
      interview: { children: 0, from_year: 2025, topics: { p1: { employment: true, commute: true } } },
      entities: [person('p1', 'Anna'), employer('s1', 'Muster GmbH')],
      previous: { year: 2025, values: { 'src.s1.wage': '50000.00', 'src.s1.days': '190' }, carryforwards: [], complete: true },
    },
    values: { 'tp.p1.birth_date': '1990-04-12', 'src.s1.km': '18', 'src.s1.tools': '2', 'src.s1.tool_1_price': '100.00', 'src.s1.tool_2_price': '200.00' },
  };
}
const after = (c: Case, changes: ReturnType<typeof confirmation>): Case => ({
  ...c,
  assessment: { ...c.assessment, interview: changes.interview ?? c.assessment.interview },
  values: Object.fromEntries(Object.entries({ ...c.values, ...changes.facts }).filter((e): e is [string, string | boolean] => e[1] !== null)),
});

describe('what came along from another year', () => {
  it('is checked first and keeps the case open', () => {
    const c = takenOver();
    const steps = planSteps(c);
    expect(steps[0]).toBe(CHECK);
    expect(nextStep(c, steps, null)).toBe(CHECK);
    expect(blockingSteps(c, steps)).toContain(CHECK);
  });

  it('is listed by area, with employers and entries of lists', () => {
    const c = takenOver();
    const areas = areasOf(c, planSteps(c));
    expect(areas.map((a) => [a.group, a.chosen.map((t) => t.id), a.subjects.map((s) => s.name)])).toEqual([
      ['about', [], [null]],
      ['job', ['employment', 'commute'], ['Muster GmbH', 'Gekauftes 1', 'Gekauftes 2']],
      ['provision', [], []],
    ]);
    expect(areas.filter(isEmpty).map((a) => a.group)).toEqual(['provision']);
  });

  it('leaves only what is new for the year once it is confirmed', () => {
    const c = takenOver();
    const done = after(c, confirmation(c, areasOf(c, planSteps(c))));
    const steps = planSteps(done);
    expect(steps).not.toContain(CHECK);
    expect(done.assessment.interview.topics?.p1).toEqual({ employment: true, commute: true, gifts: false });
    // The wage and the days of the commute; neither the birth date nor the purchases.
    expect(steps.filter((s) => isOpen(done, s)).map((s) => s.id)).toEqual(['f:wage:s1', 'f:commute:s1']);
    // The missing days are optional, but they keep the result from being called final.
    const paid: Case = { ...done, values: { ...done.values, 'src.s1.wage': '51000.00' } };
    expect(blockingSteps(paid, planSteps(paid)).map((s) => s.id)).toEqual(['f:commute:s1']);
  });

  it('changes answers in place and drops those of a tile that no longer applies', () => {
    const c = takenOver();
    const area = areasOf(c, planSteps(c)).find((a) => a.group === 'job')!;
    const drafts = { 'src.s1.km': '20', 'src.s1.tool_1_price': '100,00', 'src.s1.tool_2_price': '200,00' };
    expect(areaChanges(c, area, ['employment', 'commute'], drafts).changes.facts).toEqual({ 'src.s1.km': '20' });
    const without = areaChanges(c, area, ['employment'], drafts).changes;
    expect(without.facts).toEqual({ 'src.s1.km': null, 'src.s1.tools': null, 'src.s1.tool_1_price': null, 'src.s1.tool_2_price': null });
    expect(areaChanges(c, area, ['employment', 'commute'], { ...drafts, 'src.s1.km': 'x' }).errors).toHaveProperty(['src.s1.km']);
  });

  it('removes entries of a list, employers and children', () => {
    const c = takenOver();
    const [work1, tool1] = areasOf(c, planSteps(c)).find((a) => a.group === 'job')!.subjects;
    expect(removal(c, tool1!)).toEqual({ remove_items: [{ key: 'src.s1.tools', n: 1 }] });
    const gone = removal(c, work1!);
    expect(gone.remove).toEqual(['s1']);
    // Without the last employer the tile would ask for a new one.
    expect(gone.interview?.topics?.p1?.employment).toBe(false);
    const two: Case = { ...c, assessment: { ...c.assessment, entities: [...c.assessment.entities, employer('s2', 'Zweite')] } };
    expect(removal(two, work1!)).toEqual({ remove: ['s1'] });
  });

  it('never folds away a question another year had an amount for', () => {
    const c = takenOver();
    const step = planSteps(c).find((s) => s.id === 'f:commute:s1') as FieldsStep;
    const rare = step.questions.map((q) => ({ ...q, rare: true }));
    expect(arrange(rare, c.values, 5, c.assessment.previous?.values).open.map((q) => q.key)).toEqual(['src.s1.days']);
  });
});

// -- the pages --------------------------------------------------------------------------------------------------

function serve(list: Assessment[], c = takenOver()) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const path = url.replace(/^\/api/, '');
    const method = init?.method ?? 'GET';
    const body = init?.body ? JSON.parse(init.body as string) : undefined;
    if (method !== 'GET') calls.push({ method, path, body });
    const reply = (answer: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(answer), { status });
    const facts = () => Object.entries(c.values).map(([key, value]) => ({ key, current: { value, origin: 'previous_year' }, conflict: false }));
    if (path === '/households') return reply([{ id: 1, name: 'Haushalt' }]);
    if (path === '/households/1/assessments') return reply(list);
    if (path === '/catalogue') return reply(years);
    if (path.startsWith('/catalogue/')) return reply(work);
    if (path.endsWith('/years')) return reply({ ...c.assessment, id: 9 }, 201);
    if (path.endsWith('/people')) return method === 'DELETE' ? reply(null, 204) : reply(list[0]);
    if (path.endsWith('/carryforwards') || method === 'DELETE') return reply(null, 204);
    if (path.endsWith('/facts')) return reply(facts());
    if (path.endsWith('/result')) return reply({ status: 'incomplete', balance: null, missing: [], unsupported: [], parameters_unchecked: [] });
    if (path.endsWith('/changes')) {
      c = after(c, { interview: body.interview, facts: Object.fromEntries(body.facts.map((f: { key: string; value: string }) => [f.key, f.value])) });
      return reply({ assessment: c.assessment, facts: facts() });
    }
    if (/^\/assessments\/\d+$/.test(path)) return reply(c.assessment);
    return reply({ detail: 'unknown' }, 404);
  });
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe('the pages', () => {
  it('renames people in all years and deletes only after a second question', async () => {
    const calls = serve([caseOfYear(1, 2025, { label: 'Anna' }), caseOfYear(2, 2026, { label: 'Anna' })]);
    renderApp('/personen');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Anna bearbeiten' }));
    expect(screen.getByRole('button', { name: 'Namen speichern' })).toBeDisabled();
    await user.clear(screen.getByLabelText('Vorname'));
    await user.type(screen.getByLabelText('Vorname'), 'Anne');
    await user.click(screen.getByRole('button', { name: 'Namen speichern' }));
    await waitFor(() => expect(calls).toContainEqual({ method: 'PATCH', path: '/assessments/2/people', body: { label: 'Anne', people: { p1: 'Anne' } } }));
    await user.click(screen.getByRole('button', { name: '2025 löschen' }));
    expect(calls.filter((c) => c.method === 'DELETE')).toEqual([]);
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Ja, löschen' }));
    await waitFor(() => expect(calls.at(-1)).toMatchObject({ method: 'DELETE', path: '/assessments/1' }));
    await user.click(await screen.findByRole('button', { name: 'Anna ganz löschen' }));
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Ja, löschen' }));
    await waitFor(() => expect(calls.at(-1)).toMatchObject({ method: 'DELETE', path: '/assessments/2/people' }));
  });

  it('asks for the people of the new year and for the name of who joins', async () => {
    const calls = serve([caseOfYear(1, 2025, { label: 'Anna' })]);
    renderApp('/start?von=1&jahr=2026');
    const user = userEvent.setup();
    expect(await screen.findByRole('heading', { level: 1, name: 'Deine Steuer 2026' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Nur für Anna/ })).toHaveAttribute('aria-pressed', 'true');
    await user.click(screen.getByRole('button', { name: /^Gemeinsam mit Ehepartner/ }));
    await user.click(screen.getByRole('button', { name: 'Weiter' }));
    expect(await screen.findByText('Bitte einen Namen eingeben.')).toBeInTheDocument();
    await user.type(screen.getByLabelText('Vorname des Partners oder der Partnerin'), 'Tom');
    await user.click(screen.getByRole('button', { name: 'Weiter' }));
    await waitFor(() => expect(calls[0]).toEqual({ method: 'POST', path: '/assessments/1/years', body: { year: 2026, filing: 'joint', partner: 'Tom', label: 'Anna und Tom' } }));
  });

  it('checks everything on one page and stores what is left from last year only when it is confirmed', async () => {
    const c = takenOver();
    const left = { taxpayer_id: 'p1', pot: 'loss_10d', amount: '8200.00' };
    c.assessment.previous!.carryforwards = [left];
    const calls = serve([c.assessment], c);
    renderApp('/fall/1/los');
    const user = userEvent.setup();
    expect(await screen.findByRole('heading', { level: 1, name: 'Stimmt das noch?' })).toBeInTheDocument();
    expect(screen.getByText('8.200,00 €')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Arbeit ändern' }));
    // An open change is neither lost nor stored silently.
    await user.click(screen.getByRole('button', { name: 'Ja, stimmt so' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Übernimm oder verwirf zuerst deine Änderung.');
    const km = screen.getByLabelText(/Frage src\.s1\.km/);
    await user.clear(km);
    await user.type(km, '20');
    await user.click(screen.getByRole('button', { name: 'Übernehmen' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Arbeit ändern' })).toHaveFocus());
    expect(calls[0]!.body).toMatchObject({ facts: [{ key: 'src.s1.km', value: '20' }] });
    await user.click(screen.getByRole('button', { name: 'Ja, stimmt so' }));
    // The next question shows last year beside the empty field; the button fills it in.
    expect(await screen.findByText(/^Voriges Jahr: 50\.000,00/)).toBeInTheDocument();
    expect(calls).toContainEqual({ method: 'PUT', path: '/assessments/1/carryforwards', body: [{ ...left, origin: 'previous_result' }] });
    const wage = screen.getByLabelText(/Frage src/);
    expect(wage).toHaveValue('');
    await user.click(screen.getByRole('button', { name: /: Übernehmen$/ }));
    expect(wage).toHaveValue('50.000,00');
  });
});
