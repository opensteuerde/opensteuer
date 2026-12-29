import { describe, expect, it } from 'vitest';
import { formValue, groupRows, isWorthShowing, type FormRow } from './form';
import { question } from './test-utils';

const withForm = (key: string, form: string, over = {}) => ({ ...question(key, 'work', over), text: { label: key, question: key, help: '', where_to_find: '', form } });

describe('formValue', () => {
  it('names every ticked point of a check list', () => {
    const q = question('a', 'work', { type: 'checks', options: [{ value: 'x', label: 'Erstens' }, { value: 'y', label: 'Zweitens' }, { value: 'none', label: 'Nichts davon' }] });
    expect(formValue(q, 'x,y').shown).toBe('Erstens, Zweitens');
    expect(formValue(q, 'none').shown).toBe('Nichts davon');
  });
  it('formats amounts German without euro sign and dates as TT.MM.JJJJ', () => {
    expect(formValue(question('a', 'work'), '51266.00').copy).toBe('51.266,00');
    expect(formValue(question('a', 'work', { type: 'date' }), '1990-03-15').copy).toBe('15.03.1990');
  });
  it('shows yes/no in German', () => {
    expect(formValue(question('a', 'work', { type: 'yes_no' }), true)).toEqual({ shown: 'ja', copy: 'Ja' });
  });
  it('copies the raw option for choices but shows its label', () => {
    const q = question('a', 'work', { type: 'choice', options: [{ value: '4f', label: 'Klasse 4 mit Faktor' }] });
    expect(formValue(q, '4f')).toEqual({ shown: 'Klasse 4 mit Faktor', copy: '4f' });
  });
});

describe('isWorthShowing', () => {
  it('hides non-user facts equal to the default, shows explicit ones', () => {
    const q = question('a', 'work', { default: '0' });
    expect(isWorthShowing(q, { key: 'a', value: '0', origin: 'default' })).toBe(false);
    expect(isWorthShowing(q, { key: 'a', value: '0', origin: 'user' })).toBe(true);
    expect(isWorthShowing(q, { key: 'a', value: '5', origin: 'prefill' })).toBe(true);
  });
});

describe('groupRows', () => {
  it('groups by annex, then label, and sorts', () => {
    const row = (key: string, form: string): FormRow => ({ key, label: key, value: '1', copy: '1', question: withForm(key, form) });
    const groups = groupRows([row('x', 'Anlage N, Steuerklasse'), row('y', 'Anlage Kind, Geburtsdatum'), row('z', 'Anlage N, Steuerklasse')]);
    expect(groups.map((g) => `${g.annex}|${g.title}|${g.rows.length}`)).toEqual(['Anlage Kind|Geburtsdatum|1', 'Anlage N|Steuerklasse|2']);
  });
});

describe('isWorthShowing with differently written defaults', () => {
  it('compares amounts canonically', () => {
    const q = { ...question('a', 'work'), type: 'amount' as const, default: '0' };
    expect(isWorthShowing(q, { key: 'a', value: '0.00', origin: 'default' })).toBe(false);
    expect(isWorthShowing(q, { key: 'a', value: '00.50', origin: 'prefill' })).toBe(true);
  });
});
