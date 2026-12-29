import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it } from 'vitest';
import { DayPicker } from './DayPicker';

function Page({ start = '' }: { start?: string }) {
  const [value, setValue] = useState(start);
  return (
    <>
      <DayPicker year={2025} months={[4, 5]} holidays={['2025-04-21']} value={value} disabled={false} onChange={setValue} />
      <output data-testid="value">{value}</output>
    </>
  );
}
const value = () => screen.getByTestId('value').textContent;
const press = (name: string | RegExp) => userEvent.click(screen.getByRole('button', { name }));

it('fills a weekday in the months of the car and takes single days away', async () => {
  render(<Page />);
  await press('Mo (Montag)');
  expect(value()).toBe('2025-04-07,2025-04-14,2025-04-28,2025-05-05,2025-05-12,2025-05-19,2025-05-26');
  expect(screen.getByRole('button', { name: 'Apr 3 Tage' })).toHaveAttribute('aria-pressed', 'true');
  await press('Montag, 14. April');
  expect(screen.getByText('6 Tage im Jahr')).toBeInTheDocument();
  // One day of leave does not undo the weekday, so the next tap takes all of them away.
  await press('Mo (Montag)');
  expect(value()).toBe('');
});

it('offers only the months of the car, but a day outside of them can be taken away', async () => {
  render(<Page start="2025-07-01" />);
  expect(screen.getByRole('button', { name: 'Jun –' })).toBeDisabled();
  await press('Jul 1 Tag');
  expect(screen.getByRole('button', { name: 'Mittwoch, 2. Juli' })).toBeDisabled();
  await press('Dienstag, 1. Juli');
  expect(value()).toBe('');
});

it('says "on no day" only on purpose', async () => {
  render(<Page />);
  await press('An keinem Tag');
  expect(value()).toBe('none');
  await press('Montag, 7. April');
  expect(value()).toBe('2025-04-07');
  expect(screen.queryByRole('button', { name: 'An keinem Tag' })).not.toBeInTheDocument();
});
