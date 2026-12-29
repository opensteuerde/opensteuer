import { describe, expect, it } from 'vitest';
import { fromInput, toInput } from './answers';
import type { Question } from './types';

const amount: Question = {
  key: 'tp.a.gross', pattern: null, type: 'amount', section: 'work', entity: 'taxpayer', required: true,
  default: null, whole: false, min: null, max: null, options: [],
  text: { label: 'Feld', question: 'Wie hoch ist dein Brutto?', help: 'Erklärung', where_to_find: 'Lohnsteuerbescheinigung', form: '' }, topic: null, screen: 'work', problem: null,
};

describe('answer helpers', () => {
  it('converts amounts without numbers', () => {
    expect(toInput(amount, '1234.5')).toBe('1.234,50');
    expect(fromInput(amount, '1.234,50')).toEqual({ value: '1234.5' });
    expect(fromInput(amount, '1,234')).toHaveProperty('error');
    expect(fromInput({ ...amount, type: 'number', whole: true }, '2,5')).toHaveProperty('error');
  });

  it('converts dates both ways and rejects impossible ones', () => {
    expect(toInput({ ...amount, type: 'date' }, '1990-03-15')).toBe('15.03.1990');
    expect(fromInput({ ...amount, type: 'date' }, '15.03.1990')).toEqual({ value: '1990-03-15' });
    expect(fromInput({ ...amount, type: 'date' }, '31.02.1990')).toHaveProperty('error');
  });
});
