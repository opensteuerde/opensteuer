import { render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { refusal } from '../test-utils';
import type { CarLine, CarView } from './api';
import { CarPanel } from './CarPanel';

const line: CarLine = { first: 1, last: 12, private: '4800.00', commute: '2880.00', trips: 80, by_trips: '1280.00', paid: '0.00', deducted: '0.00', taxed: '7680.00', right: '6080.00' };
const view: CarView = { reduction: '1600.00', saving: '558.00', lines: [line], refusal: null, holidays: [], rates: { month_percent: '0.03', trip_percent: '0.002', trips_per_month: '15', max_trips: '180' } };
const show = (over: Partial<CarView> = {}, props: Partial<Parameters<typeof CarPanel>[0]> = {}) =>
  render(<CarPanel says="result" view={{ ...view, ...over }} settled failed={false} waits={false} disabled={false} onProof={vi.fn()} {...props} />);

it('names the tax saved and why', () => {
  show();
  expect(screen.getByText(/Das spart dir/)).toHaveTextContent(/558,00/);
  expect(screen.getByText(/Dein Lohn sinkt um/)).toHaveTextContent('Deine Firma hat mit 180 Fahrten gerechnet. Es waren 80.');
});

it('claims no saving without a result, and none where there is none', () => {
  const { unmount } = show({ saving: null });
  expect(screen.queryByText(/Das spart dir/)).not.toBeInTheDocument();
  expect(screen.getByText(/siehst du am Ende/)).toBeInTheDocument();
  unmount();
  show({ reduction: '0.00', saving: '0.00', lines: [{ ...line, trips: null, by_trips: null }] });
  expect(screen.getByText('Hier ändert sich nichts')).toBeInTheDocument();
});

it('a tip and a refusal show no amount', () => {
  const { container, unmount } = show({}, { says: 'payslips' });
  expect(container).not.toHaveTextContent(/€/);
  unmount();
  show({ refusal: refusal({ title: 'Die Monate passen nicht' }) });
  expect(screen.getByText('Die Monate passen nicht')).toBeInTheDocument();
  expect(screen.queryByText(/spart dir/)).not.toBeInTheDocument();
});
