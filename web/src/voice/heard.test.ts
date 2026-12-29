// Invented answers, spoken by a machine voice and written down by a real recogniser (docs/app/e5h-voice.md). The texts are
// kept as they came back; what matters most is that no value is taken that was not meant.

import { describe, expect, it } from 'vitest';
import type { Question } from '../types';
import heard from './heard.json';
import { understand } from './understand';

const ask = (key: string, type: Question['type'], question: string, label: string, over: Partial<Question> = {}): Question => ({
  key, pattern: key, type, section: 's', entity: 'source', required: true, default: null, whole: false, min: null, max: null, options: [], screen: 's', topic: null, problem: null,
  text: { label, question, help: '', hint: null, where_to_find: '', form: '' }, ...over,
});
const options = (...pairs: [string, string][]) => ({ options: pairs.map(([value, label]) => ({ value, label })) });

const QUESTIONS: Record<string, Question> = {
  wage: ask('src.s1.gross_wage', 'amount', 'Wie viel hast du brutto verdient?', 'Bruttolohn'),
  tax: ask('src.s1.wage_tax', 'amount', 'Wie viel Lohnsteuer wurde abgezogen?', 'Lohnsteuer'),
  km: ask('src.s1.commuting_km', 'number', 'Wie viele Kilometer sind es von zu Hause zur Arbeit?', 'Weg zur Arbeit', { whole: true, min: '0', max: '1000' }),
  days: ask('src.s1.commuting_days', 'number', 'An wie vielen Tagen im Jahr bist du zur Arbeit gefahren?', 'Tage im Büro', { whole: true, min: '0', max: '366' }),
  car: ask('src.s1.own_car', 'yes_no', 'Fährst du mit dem eigenen Auto?', 'Eigenes Auto'),
  born: ask('tp.p1.birth_date', 'date', 'Wann bist du geboren?', 'Geburtsdatum', { entity: 'taxpayer' }),
  state: ask('tp.p1.state', 'choice', 'In welchem Bundesland wohnst du?', 'Bundesland', options(['NW', 'Nordrhein-Westfalen'], ['NI', 'Niedersachsen'], ['SN', 'Sachsen'], ['ST', 'Sachsen-Anhalt'])),
  class: ask('src.s1.tax_class', 'choice', 'Welche Steuerklasse hattest du?', 'Steuerklasse', options(['1', 'Klasse 1'], ['3', 'Klasse 3'], ['4', 'Klasse 4'], ['4f', 'Klasse 4 mit Faktor'])),
  church: ask('tp.p1.church', 'choice', 'Welche Kirche?', 'Kirche', options(['ev', 'Evangelisch'], ['rk', 'Römisch-katholisch'])),
};
/** Answers may name the second value of their pair. */
const OTHERS: Record<string, string[]> = { wage: ['tax'], km: ['days'], days: ['km'] };

function outcome(name: string, text: string): unknown {
  const reading = understand(QUESTIONS[name] as Question, (OTHERS[name] ?? []).map((n) => QUESTIONS[n] as Question), text, 2025, new Date(2026, 11, 23));
  if (reading.kind === 'unclear') return null;
  if (reading.kind === 'command') return reading.command;
  return Object.fromEntries(Object.entries(reading.answer).map(([key, value]) => [Object.keys(QUESTIONS).find((n) => QUESTIONS[n]?.key === key), value]));
}

describe('what a recogniser wrote down', () => {
  it.each(heard)('$ask: $heard', ({ ask: name, heard: text, want }) => expect(outcome(name, text)).toEqual(want));
});
