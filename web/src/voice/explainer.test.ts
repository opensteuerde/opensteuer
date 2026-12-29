import { afterEach, describe, expect, it, vi } from 'vitest';
import { cancelPending, exchangeAfter, submit } from '../assistant/conversation';
import type { Question } from '../types';
import { explain, isQuestion, readDoubt, shortened } from './explainer';
import { phrases } from './phrases';
import { say } from './texts';

vi.mock('../assistant/conversation', () => ({ submit: vi.fn(() => Promise.resolve()), exchangeAfter: vi.fn(() => null), cancelPending: vi.fn() }));
afterEach(() => vi.clearAllMocks());

const question = { key: 'src.s1.commuting_km', text: { label: 'Entfernung', question: 'Wie weit?', help: 'Es zählt der kürzeste Weg.', where_to_find: '', form: '' } } as unknown as Question;
const known = { year: 2025, id: 1, terms: [] };

describe('a question instead of an answer', () => {
  it.each([['Warum fragst du das?', 'why'], ['Äh, wozu brauchst du das?', 'why'], ['Was heißt das?', 'meaning'], ['was ist eine Pauschale', 'meaning'], ['Was ich gefahren bin? 18 Kilometer', null], ['achtzehn Kilometer', null], ['ja', null]])('%s is %s', (text, doubt) => {
    expect(readDoubt(text)).toBe(doubt);
  });

  it('knows other questions, but not every sentence', () => {
    expect(['Zählt auch das Fahrrad?', 'gilt das auch für Umwege'].map(isQuestion)).toEqual([true, true]);
    expect(['achtzehn', 'mit dem Fahrrad'].map(isQuestion)).toEqual([false, false]);
  });

  it('is answered by the texts of the app, without a model', async () => {
    expect(await explain('why', 'Warum?', question, known)).toBe('Es zählt der kürzeste Weg.');
    expect(await explain('meaning', 'Was heißt das?', question, known)).toBe('Es zählt der kürzeste Weg.');
    expect(await explain('why', 'Warum?', null, known)).toBe(say.noHelp);
    expect(submit).not.toHaveBeenCalled();
  });

  it('goes to the assistant otherwise, and never past its own yes', async () => {
    expect(await explain('other', 'Zählt das Fahrrad?', question, known)).toBe(phrases.askThere);
    expect(cancelPending).toHaveBeenCalledWith(1);
    vi.mocked(exchangeAfter).mockReturnValue({ text: 'Ja, das zählt.[1]', passages: [] } as never);
    expect(await explain('other', 'Zählt das Fahrrad?', question, known)).toBe('Ja, das zählt.');
  });
});

it('reads only the beginning of a long text', () => {
  const long = 'Das ist ein Satz mit genau neun Wörtern hier. '.repeat(10);
  expect(shortened(long).split(' ').length).toBeLessThan(60);
  expect(shortened(long).endsWith(phrases.more)).toBe(true);
  expect(shortened('Bis 30 Kilometer. Danach mehr.')).toBe('Bis 30 Kilometer. Danach mehr.');
});
