import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { mockApi, newServer, renderApp, type Server } from '../test-utils';
import type { OfficialForm } from '../types';
import { f } from './texts';
import type { Filing, Submission } from './types';

const form = (id: string, name: string): OfficialForm => ({
  id, name, instance: null,
  lines: [{ id: `${id}:5`, line: '5', kz: '110', label: `Feld ${name}`, person: null, value: '48.250 €', copy: '48250', edata: false, note: null, problem: null }],
});

const sent: Submission = {
  sent_on: '2026-11-02', route: 'online', reopened: false, notice: null,
  figures: { taxable_income: '35644.00', assessed_income_tax: '5963.00', solidarity_surcharge: '0.00', church_tax: '0.00', balance: '-850.00' },
  steps: [{ label: 'Einkommen, das versteuert wird', entity: null, block: 'income', op: 'equals', amount: '35644.00' }],
};

function serve(filing: Partial<Filing> = {}): Server {
  const server = newServer();
  server.assessment.entities = [{ id: 'p1', kind: 'taxpayer', label: 'Mara', taxpayer_id: null, source_kind: null }];
  server.forms = { year: 2025, available: true, forms: [form('est1a:', 'Hauptvordruck'), form('employment:p1', 'Anlage N'), form('cash:s1', 'Anlage EÜR')], sources: [] };
  server.filing = {
    year: 2025, balance: '-850.00', forms_available: true, open_lines: 0, paper_forms: 'https://www.formulare-bfinv.de/x', must_online: false, duty: { state: 'must', reasons: ['§ 56 Satz 1 Nr. 2 Buchst. a EStDV'], missing: [], doubt: null },
    deadline: { mandatory: '2026-07-31', mandatory_citation: '§ 149 AO', voluntary: '2029-12-31', voluntary_citation: '§ 169 AO' },
    documents: [{ id: 'proof', action: 'send', label: 'Nachweis der Behinderung', when: 'Nur beim ersten Mal.', citation: '§ 65 Abs. 3 EStDV', source: 'https://www.gesetze-im-internet.de/' }],
    submission: null, ...filing,
  };
  mockApi(server);
  return server;
}

beforeEach(() => vi.useFakeTimers({ now: new Date(2026, 11, 22, 0, 30), toFake: ['Date'] }));
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it('offers both ways and names the result and the deadline', async () => {
  serve();
  renderApp('/fall/1/abgeben');
  expect(await screen.findByRole('heading', { name: 'Wie willst du abgeben?' })).toBeInTheDocument();
  expect(screen.getByText('850,00 €')).toBeInTheDocument();
  expect(screen.getByText('Die Frist war am 31.07.2026. Gib so bald wie möglich ab.')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: /Online mit Mein ELSTER/ })).toHaveAttribute('href', '/fall/1/abgeben?schritt=konto');
  expect(screen.getByRole('link', { name: /Auf Papier/ })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: /Alle Werte als PDF/ })).toHaveAttribute('href', '/api/assessments/1/filing.pdf?route=paper');
});

it('leaves only the way online to those who have to take it', async () => {
  serve({ must_online: true });
  renderApp('/fall/1/abgeben?schritt=post');
  expect(await screen.findByRole('heading', { name: 'Jetzt online abgeben' })).toBeInTheDocument();
  expect(screen.queryByRole('link', { name: /Auf Papier/ })).not.toBeInTheDocument();
  expect(screen.getByText(/geht es nur online/)).toBeInTheDocument();
});

it('does not start before there is a result or the forms of the year', async () => {
  serve({ balance: null });
  const { unmount } = renderApp('/fall/1/abgeben?schritt=senden');
  expect(await screen.findByRole('heading', { name: 'Es fehlt noch etwas' })).toBeInTheDocument();
  unmount();
  serve({ forms_available: false, year: 2026 });
  renderApp('/fall/1/abgeben');
  expect(await screen.findByRole('heading', { name: 'Die Zeilen für 2026 fehlen noch' })).toBeInTheDocument();
});

it('explains how to get an account and remembers the answer', async () => {
  const user = userEvent.setup();
  const server = serve();
  renderApp('/fall/1/abgeben?schritt=konto');
  await user.click(await screen.findByRole('button', { name: 'Noch nicht' }));
  expect(await screen.findByText(/oft ein bis zwei Wochen/)).toBeInTheDocument();
  expect(server.assessment.interview.elster_account).toBe(false);
  await user.click(screen.getByRole('button', { name: 'Ja' }));
  expect(await screen.findByRole('link', { name: 'Weiter' })).toHaveAttribute('href', '/fall/1/abgeben?schritt=formular');
});

it('names the annexes of the case and the forms that are sent on their own', async () => {
  serve();
  renderApp('/fall/1/abgeben?schritt=formular');
  const list = (name: string) => within(screen.getByRole('heading', { name }).closest('section')!).getAllByRole('listitem').map((li) => li.textContent);
  expect(await screen.findByText(/unbeschränkte Steuerpflicht/)).toBeInTheDocument();
  expect(list('Diese Anlagen brauchst du')).toEqual(['Anlage N']);
  expect(list('Eigene Formulare')).toEqual(['Anlage EÜR']);
});

it('goes through the forms one by one, starting where something is open', async () => {
  const user = userEvent.setup();
  const server = serve();
  server.assessment.interview = { form_done: { 'est1a::5': '48250' } };
  renderApp('/fall/1/abgeben?schritt=werte');
  expect(await screen.findByRole('heading', { name: 'Anlage N' })).toBeInTheDocument();
  expect(screen.getByText(/Formular 2 von 3/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: /eingetragen$/ }));
  // Ticking the last line does not turn the page by itself.
  expect(screen.getByRole('heading', { name: 'Anlage N' })).toBeInTheDocument();
  expect(screen.getAllByText('1 von 1 eingetragen').length).toBeGreaterThan(0);
  await user.click(screen.getByRole('link', { name: 'Weiter: Anlage EÜR' }));
  expect(await screen.findByRole('heading', { name: 'Anlage EÜR' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Alles eingetragen' })).toBeInTheDocument();
});

it('stores the day of sending, today at first, never one in the future', async () => {
  const user = userEvent.setup();
  const server = serve();
  renderApp('/fall/1/abgeben?schritt=senden');
  const day = await screen.findByLabelText('Abgeschickt am');
  expect(day).toHaveValue('2026-12-22');
  await user.clear(day);
  await user.type(day, '2026-12-23');
  await user.click(screen.getByRole('button', { name: 'Ja, abgeschickt' }));
  expect(screen.getByRole('alert')).toHaveTextContent('nicht in der Zukunft');
  await user.clear(day);
  await user.type(day, '2026-12-21');
  await user.click(screen.getByRole('button', { name: 'Ja, abgeschickt' }));
  await waitFor(() => expect(server.calls.find((c) => c.path === '/assessments/1/submission')?.body).toEqual({ sent_on: '2026-12-21', route: 'online' }));
});

it('shows what was sent and what comes next', async () => {
  serve({ submission: sent });
  renderApp('/fall/1/abgeben');
  expect(await screen.findByRole('heading', { name: 'Geschafft, Mara' })).toBeInTheDocument();
  expect(screen.getByText('Am 02.11.2026 online abgegeben')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Bescheid ist da' })).toBeInTheDocument();
});

it('takes the figures of the notice as they are printed', async () => {
  const user = userEvent.setup();
  const server = serve({ submission: sent });
  renderApp('/fall/1/abgeben?schritt=bescheid');
  await user.type(await screen.findByLabelText('Datum des Bescheids'), '2026-12-14');
  await user.click(screen.getByRole('button', { name: 'Vergleichen' }));
  expect(await screen.findByText(/zum Beispiel 812,33/)).toBeInTheDocument();
  await user.type(screen.getByLabelText('Betrag'), '687');
  await user.type(screen.getByLabelText('Zu versteuerndes Einkommen'), '36.144');
  await user.click(screen.getByRole('button', { name: 'Vergleichen' }));
  await waitFor(() => expect(server.calls.find((c) => c.path === '/assessments/1/notice')?.body).toEqual({ dated: '2026-12-14', figures: { balance: '-687', taxable_income: '36144' } }));
  // No surcharge was expected, so none is asked for.
  expect(screen.queryByLabelText('Festgesetzter Solidaritätszuschlag')).not.toBeInTheDocument();
});

it('names the differences and the last day, without an opinion', async () => {
  serve({
    submission: {
      ...sent,
      notice: {
        dated: '2026-12-14', figures: { assessed_income_tax: '6126.00', balance: '-687.00' },
        rows: [
          { figure: 'assessed_income_tax', ours: '5963.00', notice: '6126.00', delta: '163.00', same: false, citation: '§ 2 Abs. 6 EStG' },
          { figure: 'balance', ours: '-850.00', notice: '-687.00', delta: '163.00', same: false, citation: null },
        ],
        deadline: { announced: '2026-12-18', announced_citation: '§ 122 AO', objection: '2027-01-18', objection_citation: '§ 355 Abs. 1 AO' },
      },
    },
  });
  renderApp('/fall/1/abgeben?schritt=vergleich');
  expect(await screen.findByRole('heading', { name: '2 Zahlen sind anders' })).toBeInTheDocument();
  expect(screen.getByText('Unterm Strich 163,00 € weniger für dich.')).toBeInTheDocument();
  expect(screen.getByText(/Im Bescheid ist die Steuer 163,00 € höher/)).toBeInTheDocument();
  expect(screen.getByText('Einspruch ist bis 18.01.2027 möglich.')).toBeInTheDocument();
  expect(document.body.textContent).not.toMatch(/rechtswidrig|irrt|zu Unrecht|du solltest/i);
});

it('asks before answers of a sent return change', async () => {
  const user = userEvent.setup();
  const server = serve();
  server.assessment.submission = { sent_on: '2026-11-02', route: 'online', balance: '-850.00', reopened: false };
  renderApp('/fall/1/los');
  expect(await screen.findByRole('heading', { name: 'Schon abgegeben' })).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Trotzdem ändern' }));
  await waitFor(() => expect(server.calls.some((c) => c.method === 'POST' && c.path === '/assessments/1/submission/reopen')).toBe(true));
});

it('says that it is voluntary only when the server says so', async () => {
  serve({ duty: { state: 'need_not', reasons: [], missing: [], doubt: null } });
  renderApp('/fall/1/abgeben');
  expect(await screen.findByText('Du gibst freiwillig ab. Zeit hast du bis 31.12.2029.')).toBeInTheDocument();
  expect(screen.queryByText(/31\.07\.2026/)).not.toBeInTheDocument();
});

it('names the day of those who have to file and the doubt when it cannot tell', async () => {
  serve({ duty: { state: 'unknown', reasons: [], missing: [], doubt: 'no_wage_tax' } });
  renderApp('/fall/1/abgeben');
  expect(await screen.findByText('Wer abgeben muss, hatte bis 31.07.2026 Zeit.')).toBeInTheDocument();
  expect(screen.getByText(/Von deinem Lohn ging keine Lohnsteuer ab/)).toBeInTheDocument();
  expect(screen.queryByText(/freiwillig/)).not.toBeInTheDocument();
});

it('has words for every section the core can name', () => {
  const numbers = ['1', '2', '3', '3a', '4', '4a', '5', '5a', '6', '7'].map((number) => `§ 46 Abs. 2 Nr. ${number} EStG`);
  const others = ['§ 32d Abs. 3 EStG', '§ 56 Satz 1 Nr. 1 Buchst. a EStDV', '§ 56 Satz 1 Nr. 2 Buchst. a EStDV', '§ 56 Satz 2 EStDV'];
  expect(Object.keys(f.duty.reasons).sort()).toEqual([...numbers, ...others].sort());
});
