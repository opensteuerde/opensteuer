import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { catalogue, mockApi, newServer, question, renderApp, type Server } from '../test-utils';
import type { Filing, ReviewItem } from './types';

const item = (key: string, value: string, over: Partial<ReviewItem> = {}): ReviewItem => ({ key, value, origin: 'user', via: null, sum: false, reasons: [], previous: null, ...over });

function serve(items: ReviewItem[], interview: Server['assessment']['interview'] = {}, over: Partial<Filing> = {}): Server {
  const server = newServer();
  server.assessment.interview = interview;
  server.assessment.entities = [
    { id: 'p1', kind: 'taxpayer', label: 'Mara', taxpayer_id: null, source_kind: null },
    { id: 's1', kind: 'source', label: 'Muster GmbH', taxpayer_id: 'p1', source_kind: 'employment' },
  ];
  const text = (label: string, where: string) => ({ text: { label, question: `Frage ${label}`, help: '', where_to_find: where, form: '' } });
  server.catalogue = {
    ...catalogue,
    questions: [
      question('src.{source}.gross_wage', 'work', { entity: 'source', ...text('Bruttoarbeitslohn (Nr. 3)', 'Lohnsteuerbescheinigung Nr. 3') }),
      question('src.{source}.wage_tax', 'work', { entity: 'source', ...text('Lohnsteuer (Nr. 4)', 'Lohnsteuerbescheinigung Nr. 4') }),
      question('tp.{taxpayer}.bonus', 'work', text('Spenden', 'Spendenquittung')),
    ],
  };
  server.forms = { year: 2026, available: true, forms: [], sources: [] };
  server.filing = {
    year: 2026, balance: '-850.00', forms_available: true, open_lines: 0, paper_forms: 'https://www.formulare-bfinv.de/x', must_online: false, duty: { state: 'must', reasons: ['§ 56 Satz 1 Nr. 2 Buchst. a EStDV'], missing: [], doubt: null },
    deadline: { mandatory: '2027-08-02', mandatory_citation: '§ 149 AO', voluntary: '2030-12-31', voluntary_citation: '§ 169 AO' },
    documents: [], submission: null, review: { items, previous_year: 2025, others: 0 }, ...over,
  };
  mockApi(server);
  return server;
}

const WAGE = item('src.s1.gross_wage', '48250.60', { via: 'certificate', previous: '46800.00' });
const TAX = item('src.s1.wage_tax', '681.23', { reasons: [{ code: 'wage_and_tax' }] });

afterEach(() => vi.unstubAllGlobals());

it('looks at the values one by one before the way begins', async () => {
  const user = userEvent.setup();
  const server = serve([WAGE, TAX]);
  renderApp('/fall/1/abgeben');
  expect(await screen.findByRole('heading', { name: 'Erst noch ein Blick auf 2 Zahlen' })).toBeInTheDocument();
  expect(screen.getByText('Eine Zahl sieht ungewöhnlich aus.')).toBeInTheDocument();
  expect(screen.getAllByText('Lohnsteuerbescheinigung')).toHaveLength(1);
  await user.click(screen.getByRole('link', { name: 'Zahlen ansehen' }));

  expect(await screen.findByRole('heading', { name: 'Bruttoarbeitslohn' })).toBeInTheDocument();
  expect(screen.getByText('48.250,60 €')).toBeInTheDocument();
  expect(screen.getByText('Lohnsteuerbescheinigung Nr. 3')).toBeInTheDocument();
  expect(screen.getByText('aus der Lohnsteuerbescheinigung gelesen')).toBeInTheDocument();
  expect(screen.getByText('46.800,00 €')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Stimmt' }));

  expect(await screen.findByRole('heading', { name: 'Lohnsteuer' })).toBeInTheDocument();
  expect(screen.getByText(/passen kaum zusammen/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Stimmt' }));
  expect(await screen.findByRole('heading', { name: 'Alles verglichen' })).toBeInTheDocument();
  await waitFor(() => expect(server.assessment.interview.checked).toEqual({ 'src.s1.gross_wage': '48250.60', 'src.s1.wage_tax': '681.23' }));
  await user.click(screen.getByRole('link', { name: 'Weiter zum Abgeben' }));
  expect(await screen.findByRole('heading', { name: 'Wie willst du abgeben?' })).toBeInTheDocument();
  expect(screen.getByText('2 wichtige Zahlen verglichen')).toBeInTheDocument();
});

it('corrects a value right there, which counts as looked at', async () => {
  const user = userEvent.setup();
  const server = serve([TAX]);
  renderApp('/fall/1/abgeben?schritt=pruefen&zahl=src.s1.wage_tax');
  await user.click(await screen.findByRole('button', { name: 'Ändern' }));
  const field = screen.getByLabelText('Richtiger Wert');
  expect(field).toHaveFocus();
  await user.clear(field);
  await user.type(field, 'abc');
  await user.click(screen.getByRole('button', { name: 'Speichern' }));
  expect(field).toHaveAttribute('aria-invalid', 'true');
  const stored = () => server.calls.find((call) => call.path === '/assessments/1/changes')?.body;
  expect(stored()).toBeUndefined();
  await user.clear(field);
  await user.type(field, '6.812,33');
  await user.click(screen.getByRole('button', { name: 'Speichern' }));
  // The value and the word about it are stored together.
  await waitFor(() => expect(stored()).toMatchObject({ facts: [{ key: 'src.s1.wage_tax', value: '6812.33' }], interview: { checked: { 'src.s1.wage_tax': '6812.33' } } }));
});

it('asks again only for the value that has changed since', async () => {
  serve([WAGE, TAX], { checked: { 'src.s1.gross_wage': '48250.6', 'src.s1.wage_tax': '6812.33' } });
  renderApp('/fall/1/abgeben');
  expect(await screen.findByRole('heading', { name: 'Erst noch ein Blick auf eine Zahl' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Weiter ansehen' })).toHaveAttribute('href', '/fall/1/abgeben?schritt=pruefen&zahl=src.s1.wage_tax');
});

it('can be left out, and says so on the way', async () => {
  const user = userEvent.setup();
  const server = serve([WAGE]);
  renderApp('/fall/1/abgeben');
  expect(await screen.findByText('Steht irgendwo eine falsche Zahl, rechnet das Finanzamt damit.')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Ohne Vergleich weiter' }));
  expect(await screen.findByRole('heading', { name: 'Wie willst du abgeben?' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: /Eine Zahl ist noch nicht verglichen/ })).toHaveAttribute('href', '/fall/1/abgeben?schritt=pruefen');
  await waitFor(() => expect(server.assessment.interview.check_skipped).toBe(true));
});

it('never calls an estimate right', async () => {
  const user = userEvent.setup();
  serve([item('tp.p1.bonus', '120.00', { origin: 'estimate' })]);
  renderApp('/fall/1/abgeben?schritt=pruefen&zahl=tp.p1.bonus');
  expect(await screen.findByRole('button', { name: 'Schätzung so lassen' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Stimmt' })).not.toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Schätzung so lassen' }));
  expect(within((await screen.findByText('Spenden')).closest('li')!).getByText('geschätzt')).toBeInTheDocument();
});

it('changes a sum where its parts are', async () => {
  serve([item('tp.p1.bonus', '120.00', { sum: true })]);
  renderApp('/fall/1/abgeben?schritt=pruefen&zahl=tp.p1.bonus');
  expect(await screen.findByRole('link', { name: 'Ändern' })).toHaveAttribute('href', expect.stringContaining('/fall/1/'));
  expect(screen.queryByRole('button', { name: 'Ändern' })).not.toBeInTheDocument();
});

it('goes straight on when there is nothing to look at', async () => {
  serve([], {}, { review: null });
  renderApp('/fall/1/abgeben');
  expect(await screen.findByRole('heading', { name: 'Wie willst du abgeben?' })).toBeInTheDocument();
});
