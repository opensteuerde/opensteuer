import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router';
import { expect, it, vi } from 'vitest';
import type { Assessment, EarlierYears as Years } from '../types';
import { DutyNote } from './Duty';
import { EarlierYears } from './EarlierYears';
import { BurdenMeter, CapitalChoice } from './Suggestions';

const YEARS: Years = {
  closed: 2022,
  years: [2025, 2024].map((year) => ({
    year, voluntary: `${year + 4}-12-31`, voluntary_over: false, days_left: year === 2024 ? 20 : 400, mandatory: `${year + 1}-07-31`, mandatory_over: true, mandatory_last: `${year + 7}-12-31`, late_fee_month: '25', case: year === 2024 ? 7 : null, filed: null,
  })),
};

/** Answers every request with the years; the calls are kept. */
function show(node: ReactNode, years: Years = YEARS) {
  const calls: [string, string, unknown][] = [];
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    calls.push([init?.method ?? 'GET', url, init?.body ? JSON.parse(init.body as string) : undefined]);
    return new Response(init?.method === 'PUT' || init?.method === 'DELETE' ? null : JSON.stringify(years), { status: init?.method === 'PUT' || init?.method === 'DELETE' ? 204 : 200 });
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(['assessment', 1], CASE);
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{node}</MemoryRouter>
    </QueryClientProvider>,
  );
  return calls;
}
const CASE = { id: 1, year: 2026, interview: {} } as Assessment;

it('says that nobody has to file only when that is certain', () => {
  const { rerender } = render(<DutyNote duty={{ state: 'need_not', reasons: [], missing: [], doubt: null }} />);
  expect(screen.getByRole('heading')).toHaveTextContent('Du musst das nicht abgeben');
  expect(screen.getByText(/aufgefordert/)).toBeInTheDocument();
  rerender(<DutyNote duty={{ state: 'must', reasons: ['§ 46 Abs. 2 Nr. 1 EStG'], missing: [], doubt: null }} />);
  expect(screen.getByRole('heading')).toHaveTextContent('Diese Erklärung musst du abgeben');
  expect(screen.getByText(/Nr. 1 EStG/)).toBeInTheDocument();
  rerender(<DutyNote duty={{ state: 'unknown', reasons: [], missing: [], doubt: null }} />);
  expect(screen.getByText(/nicht sicher sagen/)).toBeInTheDocument();
});

it('leads to the years that are not filed and remembers the others', async () => {
  const calls = show(<EarlierYears assessment={CASE} balance="-812.40" />);
  expect(await screen.findByRole('link', { name: '2025 nachholen' })).toHaveAttribute('href', '/start?von=1&jahr=2025');
  expect(screen.getByRole('link', { name: '2024 weitermachen' })).toHaveAttribute('href', '/fall/7/los');
  expect(screen.getByText(/Möglich bis 31\.12\.2028\. Noch 20 Tage/)).toBeInTheDocument();
  expect(screen.getByText('Möglich bis 31.12.2029')).toBeInTheDocument();
  expect(screen.getByText(/Für 2026 bekommst du/)).toBeInTheDocument();
  expect(screen.getByText(/mindestens 25\s€/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: '2025 schon abgegeben' }));
  await waitFor(() => expect(calls).toContainEqual(['PATCH', '/api/assessments/1', { interview: { filed_years: { 2025: true } } }]));
});

it('promises nothing for earlier years from a year with a payment', async () => {
  show(<EarlierYears assessment={CASE} balance="300.00" />);
  await screen.findByRole('link', { name: '2025 nachholen' });
  expect(screen.queryByText(/bekommst du/)).toBeNull();
});

it('asks about no year once all are filed or over', async () => {
  show(<EarlierYears assessment={{ ...CASE, interview: { filed_years: { 2025: true, 2024: true } } }} balance={undefined} />);
  expect(await screen.findByText(/Schon abgegeben: 2024 und 2025/)).toBeInTheDocument();
  expect(screen.queryByRole('link')).toBeNull();
});

it('asks for the cheaper tax on interest with one tap and takes it back', async () => {
  const calls = show(<CapitalChoice id={1} capital={{ claimed: false, saves: '120.00' }} />);
  await userEvent.click(screen.getByRole('button', { name: 'So rechnen' }));
  expect(calls[0]?.slice(0, 2)).toEqual(['PUT', '/api/assessments/1/claims/capital_tariff_check']);
  const back = show(<CapitalChoice id={1} capital={{ claimed: true, saves: '120.00' }} />);
  await userEvent.click(screen.getByRole('button', { name: 'Zurücknehmen' }));
  expect(back[0]?.slice(0, 2)).toEqual(['DELETE', '/api/assessments/1/claims/capital_tariff_check']);
});

it('offers nothing where the rate of the bank is lower', () => {
  show(<CapitalChoice id={1} capital={{ claimed: false, saves: '0.00' }} />);
  expect(screen.queryByRole('button')).toBeNull();
});

it('says how much is missing and where receipts can be found', () => {
  render(<BurdenMeter year={2026} burden={{ costs: '915.00', share: '999.20', gap: '84.20', saves: '30.00' }} />);
  expect(screen.getByText(/Dir fehlen noch 85\s€/)).toBeInTheDocument();
  expect(screen.getByText(/^Apotheke/)).toBeInTheDocument();
  expect(screen.getByText(/2026 bezahlt und nicht erstattet/)).toBeInTheDocument();
});
