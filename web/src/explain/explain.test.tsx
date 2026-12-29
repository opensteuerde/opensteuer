import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DisclaimerGate } from '../disclaimer/Disclaimer';
import { mockApi, newServer, renderApp } from '../test-utils';
import type { Explanations, Term } from './api';
import { piecesOf, searchTerms, termOfNode, termOfQuestion } from './match';

const term = (id: string, name: string, over: Partial<Term> = {}): Term => ({
  id, term: name, plain: `Kurz ${id}`, also: '', words: [name], what: 'Ein Satz.', example: 'Das sind 10 €.', you: 'Noch ein Satz.', law: '§ 1 EStG', nodes: [], asks: [], figure: null, ...over,
});

const terms = [
  term('wage_tax', 'Lohnsteuer', { nodes: ['wage_tax'] }),
  term('certificate', 'Lohnsteuerbescheinigung', { asks: ['src.{source}.gross_wage'] }),
  term('lump', 'Pauschbetrag', { figure: 'flat', words: ['Pauschbetrag', 'Pauschbeträge'], also: 'fester Betrag' }),
  term('work', 'Werbungskosten', { asks: ['work'], what: 'Mehr als der Pauschbetrag zählt extra. Der Pauschbetrag gilt für alle.' }),
  term('steps', 'Zu versteuerndes Einkommen', { figure: 'steps' }),
  term('hundred', 'Grenzsteuersatz', { figure: 'hundred' }),
];

const explanations: Explanations = {
  year: 2025,
  terms,
  figures: {
    steps: {
      basic: '10.00',
      cases: ['100.00', '200.00', '300.00'].map((wages) => ({ wages, work_expenses: '10.00', special_expenses: '20.00', taxable_income: '70.00', tariff_tax: '7.50' })),
    },
    hundred: [
      { income: '10000.00', back: '0.00', rest: '100.00' },
      { income: '12000.00', back: '30.00', rest: '70.00' },
    ],
    flat: {
      amount: '100.00',
      points: [
        { spent: '0.00', extra: '0.00', missing: '100.00' },
        { spent: '100.00', extra: '0.00', missing: '0.00' },
        { spent: '250.00', extra: '150.00', missing: '0.00' },
      ],
    },
  },
};

/** The usual server of the tests plus the explanations and the disclaimer. */
function serve(confirmed = true) {
  mockApi(newServer());
  const others = fetch;
  const posted: unknown[] = [];
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (url.startsWith('/api/explanations/')) return new Response(JSON.stringify(explanations));
    if (url === '/api/disclaimer') {
      if (init?.method === 'POST') posted.push(JSON.parse(init.body as string));
      return new Response(JSON.stringify({ version: 3, text: 'Prüfe die Werte.', points: [{ icon: 'find', text: 'Prüfe die Werte.' }], confirmed: confirmed || posted.length > 0 }));
    }
    return others(url, init);
  });
  return posted;
}

describe('matching', () => {
  it('marks whole words, the longest first and each entry once', () => {
    expect(piecesOf('Die Lohnsteuerbescheinigung nennt Lohnsteuer, Lohnsteuer und Lohnsteuerhilfe.', terms)).toEqual([
      'Die ', { word: 'Lohnsteuerbescheinigung', id: 'certificate' }, ' nennt ', { word: 'Lohnsteuer', id: 'wage_tax' }, ', Lohnsteuer und Lohnsteuerhilfe.',
    ]);
    expect(piecesOf('Pauschbetrag', terms, 'lump')).toEqual(['Pauschbetrag']);
    expect(piecesOf('Behinderten-Pauschbetrag', terms)).toEqual(['Behinderten-Pauschbetrag']);
    expect(piecesOf('Text', [])).toEqual(['Text']);
  });

  it('finds the entry of a line and of a question, the question before its screen', () => {
    expect(termOfNode(terms, 'wage_tax')?.id).toBe('wage_tax');
    expect(termOfNode(terms, 'other')).toBeUndefined();
    expect(termOfQuestion(terms, { pattern: 'src.{source}.gross_wage', screen: 'work', topic: null })?.id).toBe('certificate');
    expect(termOfQuestion(terms, { pattern: 'x', screen: 'work', topic: null })?.id).toBe('work');
    expect(termOfQuestion(terms, { pattern: null, screen: null, topic: null })).toBeUndefined();
  });

  it('searches names first, without regard to umlauts and capitals', () => {
    expect(searchTerms(terms, 'PAUSCHBETRAGE').map((t) => t.id)).toEqual(['lump']);
    expect(searchTerms(terms, 'pauschbetrag').map((t) => t.id)).toEqual(['lump', 'work']);
    expect(searchTerms(terms, 'fester betrag').map((t) => t.id)).toEqual(['lump']);
    expect(searchTerms(terms, 'xyz')).toEqual([]);
    expect(searchTerms(terms, ' ')).toHaveLength(terms.length);
  });
});

describe('page of the terms', () => {
  beforeEach(() => void serve());

  it('lists, searches and offers the assistant when nothing fits', async () => {
    renderApp('/begriffe');
    const input = await screen.findByLabelText('Wort suchen');
    expect(screen.getByRole('link', { name: /Werbungskosten/ })).toHaveAttribute('href', '/begriffe?wort=work');
    fireEvent.change(input, { target: { value: 'lohnsteuer' } });
    expect(screen.queryByRole('link', { name: /Werbungskosten/ })).not.toBeInTheDocument();
    expect(screen.getByText('2 Begriffe gefunden')).toBeInTheDocument();
    fireEvent.change(input, { target: { value: 'xyz' } });
    expect(screen.getByRole('button', { name: 'Batzi fragen' })).toBeInTheDocument();
  });

  it('shows one entry and follows its words', async () => {
    renderApp('/begriffe?wort=work');
    fireEvent.click(await screen.findByRole('button', { name: 'Pauschbetrag' }));
    expect(await screen.findByRole('heading', { name: 'Pauschbetrag' })).toHaveFocus();
    expect(await screen.findByRole('link', { name: 'Alle Begriffe' })).toBeInTheDocument();
  });

  it('says what is deducted at each place of the slider', async () => {
    renderApp('/begriffe?wort=lump');
    const slider = await screen.findByRole('slider');
    expect(screen.getByText(/Abgezogen werden 100\s€.*Erst nach weiteren 100\s€/)).toBeInTheDocument();
    fireEvent.change(slider, { target: { value: '1' } });
    expect(screen.getByText(/genau so hoch/)).toBeInTheDocument();
    fireEvent.change(slider, { target: { value: '2' } });
    expect(screen.getByText(/Abgezogen werden 250\s€. Das sind 150\s€ mehr/)).toBeInTheDocument();
    expect(slider).toHaveAttribute('aria-valuetext', '250\u00a0€');
  });

  it('shows what comes back of 100 euros and the way from wage to tax', async () => {
    const { unmount } = renderApp('/begriffe?wort=hundred');
    const slider = await screen.findByRole('slider');
    expect(screen.getByText(/zahlst du keine Steuer/)).toBeInTheDocument();
    fireEvent.change(slider, { target: { value: '1' } });
    expect(screen.getByText(/etwa 30\s€ zurück/)).toBeInTheDocument();
    unmount();
    renderApp('/begriffe?wort=steps');
    const figure = await screen.findByRole('figure', { name: 'Vom Lohn zur Steuer' });
    fireEvent.click(within(figure).getByRole('button', { name: /300/ }));
    expect(within(figure).getAllByText(/^300\s€$/)).toHaveLength(2);
    expect(within(figure).getByText(/^7,50\s€$/)).toBeInTheDocument();
  });
});

describe('disclaimer', () => {
  const gate = (route: string) =>
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={[route]}>
          <DisclaimerGate>
            <p>App</p>
          </DisclaimerGate>
        </MemoryRouter>
      </QueryClientProvider>,
    );

  it('is confirmed once with the version that was read', async () => {
    const posted = serve(false);
    gate('/uebersicht');
    expect(await screen.findByText('Prüfe die Werte.')).toBeInTheDocument();
    expect(screen.queryByText('App')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Verstanden, weiter' }));
    await waitFor(() => expect(screen.getByText('App')).toBeInTheDocument());
    expect(posted).toEqual([{ version: 3 }]);
  });

  it('leaves the landing page open and does not ask again', async () => {
    serve(false);
    gate('/').unmount();
    serve(true);
    gate('/uebersicht');
    expect(await screen.findByText('App')).toBeInTheDocument();
  });
});
