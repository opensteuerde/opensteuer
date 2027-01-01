import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';
import { formatMoney } from '../money';
import type { Assessment } from '../types';
import { Balance } from './Balance';
import { areasOf, balanceBars, steps, yearBars, yearChange } from './model';
import { Years } from './Years';

describe('balance', () => {
  it('puts the difference where the smaller amount ends', () => {
    expect(balanceBars('6000', '8000')).toEqual({ refund: true, amount: '2000.00', paid: { start: 0, width: 100 }, tax: { start: 0, width: 75 }, difference: { start: 75, width: 25 } });
    expect(balanceBars('8000', '2000')).toMatchObject({ refund: false, amount: '6000.00', difference: { start: 25, width: 75 } });
  });
  it('draws nothing that would be wrong', () => {
    expect(balanceBars('100', '100.00')).toBeNull();
    expect(balanceBars('-5', '100')).toBeNull();
    expect(balanceBars('0', '0')).toBeNull();
  });
  it('says every amount in words', () => {
    render(<Balance tax="6795.00" paid="8400.00" />);
    expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual([`Schon gezahlt ${formatMoney('8400')}`, `Deine Steuer ${formatMoney('6795')}`, `Zu viel gezahlt ${formatMoney('1605')}`]);
  });
});

it('lays the parts of a total end to end', () => {
  expect(steps(['50', '30', '20'])).toEqual([
    { start: 0, width: 50 },
    { start: 50, width: 30 },
    { start: 80, width: 20 },
  ]);
});

it('counts an area of a couple only when both are done', () => {
  expect(
    areasOf([
      { group: 'job', state: 'done' },
      { group: 'job', state: 'todo' },
      { group: 'home', state: 'done' },
    ]),
  ).toEqual([
    { group: 'job', done: false },
    { group: 'home', done: true },
  ]);
});

describe('years', () => {
  it('shares one zero between refunds and payments', () => {
    expect(yearBars(['-300', '100', undefined])).toEqual({ zero: 25, bars: [{ start: 25, width: 75 }, { start: 0, width: 25 }, null] });
    expect(yearChange('-300', '100')).toEqual({ sign: -1, amount: '400.00' });
  });
  const year = (id: number, y: number, submission?: object) => ({ id, year: y, submission }) as unknown as Assessment;
  const show = (open: number) =>
    render(
      <MemoryRouter>
        <Years
          current={2}
          cases={[year(1, 2024, { balance: '-200.00', reopened: false }), year(2, 2025)]}
          summaries={
            new Map([
              [1, { state: 'refund', open: 0, total: '-999.00' }],
              [2, { state: 'refund', open, total: '-350.00' }],
            ])
          }
        />
      </MemoryRouter>,
    );
  it('compares with the result that was sent', () => {
    show(0);
    expect(screen.getByText('150,00 € mehr für dich als 2024.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^2024 Erstattung 200,00\s€$/ })).toBeInTheDocument();
  });
  it('says nothing about more or less while the year is open', () => {
    show(3);
    expect(screen.queryByText(/mehr für dich/)).toBeNull();
    expect(screen.getByText(/Zwischenstand/)).toBeInTheDocument();
  });
});
