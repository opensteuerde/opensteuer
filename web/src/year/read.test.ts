import { expect, test } from 'vitest';
import { readYear } from './read';

const ALL = ['employment', 'commute', 'home_office', 'work_costs', 'travel', 'donations', 'craftsmen', 'services', 'illness', 'childcare', 'capital', 'funds', 'private_sales', 'rental', 'benefits', 'pension_received', 'riester', 'moving_costs', 'other_insurance'].map((id) => ({ id }));
const yes = (text: string) => readYear(ALL, text).yes.sort();

test.each([
  ['Ich pendle jeden Tag 18 km, war oft im Homeoffice und habe gespendet.', ['commute', 'donations', 'home_office']],
  ['Neue Brille, Handwerker im Bad, die Kita und ein Riester-Vertrag', ['childcare', 'craftsmen', 'illness', 'riester']],
  ['Ich hatte eine Dienstreise, einen neuen Laptop und Elterngeld', ['benefits', 'travel', 'work_costs']],
  ['Ich bin umgezogen und habe ein paar ETFs und Bitcoin', ['funds', 'moving_costs', 'private_sales']],
  ['Ich bin angestellt, habe eine Haftpflicht und vermiete eine Wohnung', ['employment', 'other_insurance', 'rental']],
  ['Das Wetter war schön', []],
])('%s', (text, topics) => {
  expect(yes(text)).toEqual(topics);
});

test('what is denied is not ticked', () => {
  expect(readYear(ALL, 'Ich pendle, aber ich war nie im Homeoffice')).toEqual({ yes: ['commute'], no: ['home_office'] });
  expect(readYear(ALL, 'Keine Spenden und Handwerker, aber eine Brille')).toEqual({ yes: ['illness'], no: ['donations', 'craftsmen'] });
  expect(readYear(ALL, 'Ich habe nicht gespendet und war im Homeoffice')).toEqual({ yes: ['home_office'], no: ['donations'] });
});

test('only tiles this case has are ticked', () => {
  expect(readYear([{ id: 'donations' }], 'Ich pendle und spende')).toEqual({ yes: ['donations'], no: [] });
});
