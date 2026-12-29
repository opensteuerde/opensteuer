import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Drafts } from '../flow/drafts';
import type { Question } from '../types';
import { readCorrection } from './area';
import { askQuestion } from './asks';
import { isDoubtful } from './doubt';
import { isIncomplete, merge, think, type Asked, type Told } from './thinking';
import { understand } from './understand';

const ask = (name: string, type: Question['type'], label: string, question: string): Question => ({
  key: `src.s1.${name}`, pattern: name, type, section: 's', entity: 'source', required: false, default: null, whole: type === 'number', min: '0', max: null, options: [], screen: 's', topic: null, problem: null,
  text: { label, question, help: '', where_to_find: '', form: '' },
});
const km = ask('commuting_km', 'number', 'Kilometer (eine Strecke)', 'Wie viele Kilometer sind es von zu Hause zur Arbeit?');
const days = ask('commuting_days', 'number', 'Fahrtage im Jahr', 'An wie vielen Tagen im Jahr bist du zur Arbeit gefahren?');
const car = ask('commuting_own_car', 'yes_no', 'Mit dem eigenen Auto', 'Bist du mit dem eigenen Auto gefahren?');
const home = ask('home_office_days', 'number', 'Homeoffice-Tage', 'An wie vielen Tagen im Jahr hast du zu Hause gearbeitet?');
const courses = ask('training_costs', 'amount', 'Kurse und Seminare', 'Wie viel hast du für Kurse, Prüfungen oder Fachbücher bezahlt?');

const commute: Asked = { id: 1, question: km, screen: [km, days, car], area: [home] };
const read = (q: Question, text: string) => understand(q, commute.screen.filter((x) => x !== q), text, 2025);
const told = (...answers: Told['answers']): Told => ({ understood: true, answers, unused: [] });

afterEach(() => vi.unstubAllGlobals());

/** Asked was the first question; what counts at once without any model has to be in the second column. */
const RULES: [Question, string, Drafts][] = [
  [km, '20', { [km.key]: '20' }],
  [km, 'Zwanzig Kilometer.', { [km.key]: '20' }],
  [km, 'Äh, so zwanzig Kilometer halt, gell.', { [km.key]: '20' }],
  [km, '24 Kilometer und 190 Tage', { [km.key]: '24', [days.key]: '190' }],
  [km, 'Meine Frau fährt 30 Kilometer.', {}],
  [km, 'Mein Kollege fährt 50 Kilometer.', {}],
  [km, 'Er fährt 50 Kilometer.', {}],
  [km, 'Wir fahren 50 Kilometer.', {}],
  [km, 'Früher waren es 30 Kilometer.', {}],
  [km, 'Vorher 30 Kilometer', {}],
  [km, 'Seit Juni 35 Kilometer', {}],
  [km, 'Vielleicht 35 Kilometer', {}],
  [km, 'Ich glaube 35 Kilometer', {}],
  [km, 'Wenn ich fahre, 35 Kilometer', {}],
  [km, 'Zwischen 20 und 30 Kilometer', {}],
  [km, '20 bis 30 Kilometer', {}],
  [km, '30, nein, 20 Kilometer', {}],
  [km, 'Nicht 20, sondern 23 Kilometer', { [km.key]: '23' }],
  [km, 'Hin und zurück 40 Kilometer', {}],
  [km, 'Nicht 20 Kilometer', {}],
  [days, 'Drei Tage pro Woche', {}],
  [days, 'Vier Tage die Woche', {}],
  [days, 'Letztes Jahr 200 Tage', {}],
  [days, 'Fast 200 Tage', {}],
  [days, 'Mindestens 200 Tage', {}],
  [courses, '50 Euro im Monat', {}],
  [courses, 'Mein Chef hat 300 Euro bezahlt', {}],
  [courses, 'Über 300 Euro', {}],
  [car, 'Nein, 20 Kilometer', {}],
  [car, 'Ja', { [car.key]: true }],
];

describe('without a model', () => {
  it.each(RULES)('%#: %o', (question, text, right) => {
    const reading = read(question, text);
    const counts = reading.kind === 'answer' && !isDoubtful(question, text) ? reading.answer : {};
    expect(counts).toEqual(right);
  });
});

describe('when a model is asked', () => {
  it.each([
    ['20', false],
    ['zwanzig Kilometer', false],
    ['Ich fahre ungefähr 20 Kilometer zur Arbeit', false],
    ['50 Kilometer hin und zurück', false],
    ['weiß ich nicht', false],
    ['Mit dem Bus und dann ein Stück zu Fuß', true],
    ['20 Kilometer, das zahlt aber teilweise die Firma', true],
    ['Meine Frau fährt 30 Kilometer', true],
  ])('%s: %s', (text, expected) => {
    expect(isIncomplete(commute, text, read(km, text))).toBe(expected);
  });

  it('is asked about every answer to an open invitation', () => {
    expect(isIncomplete({ ...commute, question: null }, 'zwanzig', { kind: 'unclear', say: '' })).toBe(true);
  });
});

describe('both readings together', () => {
  const both = (rules: Drafts, answer: Told | null, text = '20 Kilometer') => merge(rules, answer, commute, text);

  it('counts what both read, and what the server is sure of', () => {
    expect(both({ [km.key]: '20' }, told({ key: km.key, value: '20', sure: false }, { key: home.key, value: '30', sure: true }))).toEqual({ sure: { [km.key]: '20', [home.key]: '30' }, unsure: null });
  });

  it('asks when they differ, when only one read it, and when the sentence is doubtful', () => {
    expect(both({ [km.key]: '20' }, told({ key: km.key, value: '30', sure: true }))).toEqual({ sure: null, unsure: { [km.key]: '30' } });
    expect(both({ [km.key]: '20' }, told())).toEqual({ sure: null, unsure: { [km.key]: '20' } });
    expect(both({ [km.key]: '30' }, told({ key: km.key, value: '30', sure: false }), 'Meine Frau fährt 30 Kilometer')).toEqual({ sure: null, unsure: { [km.key]: '30' } });
  });

  it('takes nothing for a question that was not asked, and nothing that cannot be', () => {
    expect(both({}, told({ key: 'src.s1.gross_wage', value: '99999', sure: true }, { key: days.key, value: 'viele', sure: true }))).toBeNull();
    expect(both({}, { understood: false, answers: [{ key: km.key, value: '9', sure: true }], unused: [] })).toBeNull();
  });
});

describe('asking', () => {
  const story = 'Ich fahre mit dem Rad zum Bahnhof und dann mit dem Zug, zusammen 24 Kilometer zur Firma';
  const reading = { kind: 'unclear', say: '' } as const;

  it('sends the sentence and the keys, never the values', async () => {
    const sent = vi.fn(async (_url: string, _init?: RequestInit) => Response.json(told({ key: km.key, value: '24', sure: false })));
    vi.stubGlobal('fetch', sent);
    const thought = await think(commute, story, reading, false, new AbortController().signal);
    expect(thought).toEqual({ sure: null, unsure: { [km.key]: '24' } });
    expect(JSON.parse(sent.mock.calls[0]?.[1]?.body as string)).toEqual({ assessment_id: 1, sentence: story, screen: [km.key, days.key, car.key], area: [home.key], asked: km.key });
  });

  it('counts nothing at once that was badly heard', async () => {
    vi.stubGlobal('fetch', async () => Response.json(told({ key: km.key, value: '24', sure: true })));
    expect(await think(commute, story, reading, true, new AbortController().signal)).toEqual({ sure: null, unsure: { [km.key]: '24' } });
  });

  it('leaves the sentence to the rules when the model fails, and goes on after an invitation', async () => {
    vi.stubGlobal('fetch', async () => Promise.reject(new Error('offline')));
    const { signal } = new AbortController();
    expect(await think(commute, story, reading, false, signal)).toBeNull();
    expect(await think({ ...commute, question: null }, story, reading, false, signal)).toEqual({ sure: null, unsure: null });
  });
});

describe('a correction after the next question has begun', () => {
  const correct = (recent: Question[], current: Question, text: string) => readCorrection(recent, current, text, 2025);

  it('changes the answer before', () => {
    expect(correct([km], days, '20 Kilometer')).toEqual({ [km.key]: '20' });
    expect(correct([km], car, '20 Kilometer')).toEqual({ [km.key]: '20' });
    expect(correct([km], days, '20')).toEqual({ [km.key]: '20' });
    expect(correct([km, days], car, '180 Tage')).toEqual({ [days.key]: '180' });
  });

  it('is none when it could be about something else', () => {
    expect(correct([km], days, '180 Tage')).toBeNull();
    expect(correct([km], car, 'mit der Bahn')).toBeNull();
    expect(correct([km, days], car, '20')).toBeNull();
    expect(correct([days, home], car, '30 Tage')).toBeNull();
    expect(correct([km], days, 'meine Frau 30 Kilometer')).toBeNull();
    expect(correct([], days, '20 Kilometer')).toBeNull();
  });
});

describe('while a value of another question waits for its yes', () => {
  const wishes = { onAnswer: () => undefined, onCommand: () => undefined };
  const asked = askQuestion(km, commute.screen, {}, 2025, wishes);

  it('a bare number is about that value, and a wish stays a wish', () => {
    expect(asked.understand('180', { [days.key]: '190' })).toEqual({ kind: 'answer', answer: { [days.key]: '180' } });
    expect(asked.understand('180', { [days.key]: '190', [car.key]: true }).kind).toBe('unclear');
    expect(asked.understand('Pause', { [days.key]: '190', [car.key]: true })).toEqual({ kind: 'command', command: 'pause' });
  });
});
