import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Start } from '../pages/Start';

const deadline = { mandatory: '2026-07-31', mandatory_over: true, adviser: '2027-03-01', voluntary: '2029-12-31', voluntary_over: false, running: false };
const years = { years: [2024, 2025], usual: 2025, deadlines: { 2024: deadline, 2025: deadline } };
const question = (suffix: string, type: string, label: string) => ({
  key: `tp.{taxpayer}.${suffix}`, pattern: `tp.{taxpayer}.${suffix}`, type, options: [], section: 'about', entity: 'taxpayer', required: false, default: null, whole: false, min: null, max: null, screen: 'about', topic: null, problem: null,
  text: { label, question: label, help: '', where_to_find: '', form: '' },
});
const catalogue = { year: 2025, questions: [question('birth_date', 'date', 'Wann bist du geboren?'), question('church_member', 'yes_no', 'Bist du in der Kirche?')], groups: [], terms: [] };
const earlier = { closed: 2022, years: [{ year: 2024, voluntary: '2028-12-31', voluntary_over: false, case: null, filed: null }] };

afterEach(() => vi.unstubAllGlobals());

function open(cases: unknown[] = []) {
  const sent: { path: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (path: string, init?: RequestInit) => {
    const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
    if (init?.method && init.method !== 'GET') {
      sent.push({ path: String(path), body: init.body ? JSON.parse(String(init.body)) : null });
      return json({ id: 7 });
    }
    return json(String(path).includes('earlier-years') ? earlier : {});
  }));
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
  client.setQueryData(['years'], years);
  client.setQueryData(['cases'], cases);
  for (const year of years.years) client.setQueryData(['catalogue', year], { ...catalogue, year });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/start']}>
        <Routes>
          <Route path="/start" element={<Start />} />
          <Route path="*" element={<p>the case</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return sent;
}

describe('the first questions', () => {
  it('asks one thing at a time and keeps what was said about earlier years', async () => {
    const sent = open();
    const user = userEvent.setup();
    const tap = async (name: RegExp) => user.click(await screen.findByRole('button', { name }));
    await tap(/^2025/);
    await tap(/^Ich allein/);
    expect(await screen.findByRole('heading', { level: 1, name: 'Wie heißt du?' })).toBeInTheDocument();
    await user.type(screen.getByLabelText('Wie heißt du?'), 'Mara');
    await tap(/^Weiter$/);
    await user.type(await screen.findByLabelText('Wann bist du geboren?'), '15.03.1990');
    await tap(/^Weiter$/);
    await tap(/^0/);
    await tap(/^Nein/);
    await tap(/^Noch keins davon/);
    expect(screen.getByText(/verpflichtet dich zu nichts/)).toBeInTheDocument();
    expect(screen.getByText(/^Für 2024 geht es auch noch/)).toBeInTheDocument();
    await tap(/^Anfangen/);
    await screen.findByText('the case');
    expect(JSON.stringify(sent)).toContain('"filed_years":{"2024":false}');
  });

  it('goes back to the question before', async () => {
    open();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /^2025/ }));
    await user.click(await screen.findByRole('button', { name: 'Zurück' }));
    expect(screen.getByRole('heading', { level: 1, name: 'Für welches Jahr?' })).toBeInTheDocument();
  });

  it('offers the people of this device first', async () => {
    open([{ id: 3, household_id: 1, label: 'Anna', year: 2024, filing: 'single', entities: [{ id: 'p1', kind: 'taxpayer', label: 'Anna' }] }]);
    expect(await screen.findByRole('link', { name: /Anna.*2025 mit den Angaben aus 2024/ })).toHaveAttribute('href', '/start?von=3&jahr=2025');
  });
});
