import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { expect, test } from 'vitest';
import { TextInput } from './Field';
import { groupedAmount, typedDate } from './typing';

const type = (keys: string) => [...keys].reduce((text, key) => typedDate(text, text + key), '');

test('a date needs only its digits', () => {
  expect(type('15031990')).toBe('15.03.1990');
  expect(typedDate('', '15031990')).toBe('15.03.1990');
});

test('a date typed with dots stays as it is', () => {
  expect(type('5.3.1990')).toBe('5.3.1990');
  expect(type('15.03.1990')).toBe('15.03.1990');
});

test('dots can be taken back', () => {
  expect(typedDate('15.', '15')).toBe('15');
  expect(typedDate('15', '150')).toBe('15.0');
});

test('an amount stands as on paper', () => {
  expect(groupedAmount('51266,5')).toBe('51.266,50');
  expect(groupedAmount('1234567')).toBe('1.234.567');
  expect(groupedAmount('-1200')).toBe('-1.200');
  expect(groupedAmount('120')).toBeNull();
  expect(groupedAmount('12,345')).toBeNull();
  expect(groupedAmount('')).toBeNull();
});

test('a field for euros sorts its amount when it is left', () => {
  function Example() {
    const [value, setValue] = useState('');
    return <TextInput unit="€" aria-label="Lohn" value={value} onChange={(e) => setValue(e.target.value)} />;
  }
  render(<Example />);
  const field = screen.getByLabelText('Lohn');
  fireEvent.change(field, { target: { value: '51266' } });
  fireEvent.blur(field);
  expect((field as HTMLInputElement).value).toBe('51.266');
});
