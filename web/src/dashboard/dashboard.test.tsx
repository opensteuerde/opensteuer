import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import example from '../landing/example.json';
import { fromCents, toCents } from '../money';
import { assessment, catalogue, refusal, renderApp, years } from '../test-utils';
import type { Assessment, Result } from '../types';
import { bars, caseState } from './model';
import { partsOf, pathTo } from './trail';
import type { Overview, Step } from './types';

const full = example as Overview;
const empty: Overview = { ...full, steps: [], settlement: null, deductions: [], origins: {}, duty: { state: 'unknown', reasons: [], missing: [], doubt: null }, sections: {} };

const result = (over: Partial<Result>): Result => ({ status: 'complete', balance: null, missing: [], unsupported: [], parameters_unchecked: [], ...over });
const balanced = (total: string) => result({ balance: { income_tax: total, solidarity: '0.00', church_tax: '0.00', total } });

interface Case {
  assessment?: Assessment;
  result: Result | 409;
  facts?: boolean;
  answers?: Record<string, string>;
  overview?: Overview;
}

/** Everything the flow requires of the people in these cases. */
const ANSWERS = { 'tp.p1.birth_date': '1990-04-12', 'tp.p2.birth_date': '1988-01-30' };

function serve(cases: Case[]) {
  const list = cases.map((c, i) => ({ ...(c.assessment ?? assessment), id: i + 1 }));
  vi.stubGlobal('fetch', async (url: string) => {
    const path = url.replace(/^\/api/, '');
    const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
    if (path === '/households') return reply([{ id: 1, name: 'Haushalt' }]);
    if (path === '/households/1/assessments') return reply(list);
    if (path === '/catalogue') return reply(years);
    if (path.startsWith('/catalogue/')) return reply(catalogue);
    const match = /^\/assessments\/(\d+)(\/\w+)?$/.exec(path);
    const at = match ? Number(match[1]) - 1 : -1;
    const found = cases[at];
    if (!match || !found) return reply({ detail: 'unknown' }, 404);
    if (!match[2]) return reply(list[at]);
    if (match[2] === '/facts') return reply(found.facts === false ? [] : Object.entries(found.answers ?? ANSWERS).map(([key, value]) => ({ key, current: { value, origin: 'user' }, conflict: false })));
    if (match[2] === '/result') return found.result === 409 ? reply({ detail: 'x' }, 409) : reply(found.result);
    return reply(found.overview ?? empty);
  });
}

afterEach(() => vi.unstubAllGlobals());

const missingQuestion = {
  ...catalogue.questions[2]!,
  key: 'tp.p1.birth_date',
  text: { label: 'Geburtsdatum', question: 'Wann bist du geboren?', help: '', where_to_find: '', form: '' },
};

describe('dashboard states', () => {
  it('invites to the start check without a case', async () => {
    serve([]);
    renderApp('/uebersicht');
    expect(await screen.findByRole('heading', { name: 'Du hast noch keine Steuererklärung angelegt' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Steuererklärung beginnen' })).toHaveAttribute('href', '/start');
  });

  it('leads from a case without people to a new one', async () => {
    serve([{ result: 409, facts: false }]);
    renderApp('/uebersicht');
    expect(await screen.findByRole('heading', { name: 'Hier steht noch nichts' })).toBeInTheDocument();
    expect(within(screen.getByRole('main')).getAllByRole('link', { name: 'Neue Steuererklärung' }).at(-1)).toHaveAttribute('href', '/start');
    expect(screen.queryByRole('heading', { name: 'Rechenweg' })).not.toBeInTheDocument();
  });

  it('tells who has to file why, and who it cannot tell which answer is missing', async () => {
    const must = { state: 'must' as const, reasons: ['§ 56 Satz 1 Nr. 2 Buchst. a EStDV'], missing: [], doubt: null };
    serve([{ result: balanced('100.00'), overview: { ...full, duty: must, deadline: { ...full.deadline!, mandatory: '2099-08-02' } } }]);
    const { unmount } = renderApp('/uebersicht');
    expect(await screen.findByText('Du musst abgeben, bis 02.08.2099')).toBeInTheDocument();
    expect(screen.getByText(/Deine Einkünfte liegen über dem Grundfreibetrag/)).toBeInTheDocument();
    unmount();
    const open = { state: 'unknown' as const, reasons: [], missing: ['tp.p1.bonus'], doubt: null };
    serve([{ result: balanced('100.00'), overview: { ...full, duty: open, deadline: { ...full.deadline!, mandatory: '2099-08-02' } } }]);
    renderApp('/uebersicht');
    expect(await screen.findByText('Falls du abgeben musst: bis 02.08.2099')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Frage tp.p1.bonus' })).toHaveAttribute('href', '/fall/1/los?frage=tp.p1.bonus');
    expect(screen.queryByText(/Freiwillig/)).not.toBeInTheDocument();
  });

  it('says once that nobody has to file, also beside an amount to pay', async () => {
    serve([{ result: balanced('100.00'), overview: full }]);
    renderApp('/uebersicht');
    expect(await screen.findByText(/musst du nicht abgeben/)).toBeInTheDocument();
    expect(screen.queryByText(/Du musst das nicht abgeben/)).not.toBeInTheDocument();
  });

  it('lists what is missing and links each item to its question', async () => {
    serve([{ result: result({ status: 'incomplete', missing: [missingQuestion] }) }]);
    renderApp('/uebersicht');
    const link = await screen.findByRole('link', { name: /Wann bist du geboren/ });
    expect(link).toHaveAttribute('href', `/fall/1/los?frage=tp.p1.birth_date`);
    expect(screen.getByRole('link', { name: 'Weitermachen' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Noch 1 Angabe bis zum Ergebnis' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Rechenweg' })).not.toBeInTheDocument();
  });

  it('names the reasons of an unsupported case', async () => {
    serve([{ result: result({ status: 'unsupported', unsupported: [refusal()] }) }]);
    renderApp('/uebersicht');
    expect(await screen.findByText('Einzelne Wertpapiere')).toBeInTheDocument();
    expect(screen.getByText('Das fehlt noch.')).toBeInTheDocument();
    expect(screen.getByText('Nutze Mein ELSTER.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Das kann opensteuer noch nicht rechnen' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Zur Angabe/ })).not.toBeInTheDocument();
  });

  it('leads from contradicting answers to the question', async () => {
    serve([{ result: result({ status: 'unsupported', unsupported: [refusal({ kind: 'entries', key: 'tp.p1.birth_date', entity: 'p1' })] }) }]);
    renderApp('/uebersicht');
    expect(await screen.findByRole('heading', { name: 'Bitte prüfe deine Angaben' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Zur Angabe/ })).toHaveAttribute('href', '/fall/1/los?frage=tp.p1.birth_date');
  });

  it('shows a refund with its chain, deadline and deductions', async () => {
    serve([{ result: balanced('-1709.00'), overview: full }]);
    renderApp('/uebersicht');
    expect(await screen.findByRole('heading', { name: 'Voraussichtliche Erstattung' })).toBeInTheDocument();
    expect(screen.getByTestId('result')).toHaveTextContent('1.709,00 €');
    expect(screen.getByText(/Freiwillig, bis 31.12.2030/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Das spart dir am meisten' })).toBeInTheDocument();
    const user = userEvent.setup();
    const line = screen.getByRole('button', { name: /Lohn minus Ausgaben für den Job/ });
    expect(line).toHaveAttribute('aria-expanded', 'false');
    await user.click(line);
    expect(line).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('link', { name: 'Alle Schritte ansehen' })).toHaveAttribute('href', '/fall/1/warum/employment_income?entity=a');
  });

  it('follows an amount down to the answer and back', async () => {
    serve([{ result: balanced('-1709.00'), overview: full }]);
    renderApp('/uebersicht');
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /^Lohn minus Ausgaben für den Job/ }));
    await user.click(screen.getByRole('button', { name: /^\+?Dein Lohn vor den Abzügen/ }));
    // The pressed row is gone, the focus is on the step that replaced it.
    expect(screen.getByRole('heading', { name: 'Dein Lohn vor den Abzügen' })).toHaveFocus();
    await user.click(screen.getByRole('button', { name: /Welcher Betrag steht in Zeile 3/ }));
    expect(screen.getByRole('heading', { name: 'Deine Angabe' })).toHaveFocus();
    expect(screen.getByText(/^Lohnsteuerbescheinigung/)).toBeInTheDocument();
    const way = screen.getByRole('list', { name: 'Weg bis hierher' });
    await user.click(within(way).getByRole('button', { name: /Lohn minus Ausgaben für den Job/ }));
    expect(screen.queryByRole('list', { name: 'Weg bis hierher' })).not.toBeInTheDocument();
  });

  it('calls a result an interim one while steps of the flow are open', async () => {
    serve([{ result: balanced('-1709.00'), overview: full, answers: { 'tp.p1.bonus': '1' } }]);
    renderApp('/uebersicht');
    expect(await screen.findByText(/Zwischenstand, nicht endgültig/)).toBeInTheDocument();
    expect(screen.getByText(/Noch 1 Schritt offen/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Weitermachen' })).toHaveAttribute('href', '/fall/1/los');
    expect(screen.queryByRole('link', { name: 'Formular ausfüllen' })).not.toBeInTheDocument();
  });

  it('says so when the overview cannot be loaded', async () => {
    vi.stubGlobal('fetch', async () => new Response('{}', { status: 500 }));
    renderApp('/uebersicht');
    expect(await screen.findByRole('alert')).toHaveTextContent('konnte nicht geladen werden');
  });

  it('shows a back payment without error colouring', async () => {
    serve([{ result: balanced('548.00'), overview: full }]);
    renderApp('/uebersicht');
    expect(await screen.findByRole('heading', { name: 'Voraussichtliche Nachzahlung' })).toBeInTheDocument();
    const figure = within(screen.getByTestId('result')).getByText('548,00 €');
    expect(figure).not.toHaveClass('ui-money--positive');
  });

  it('shows everybody with their years as soon as there is a choice', async () => {
    const joint: Assessment = {
      ...assessment,
      filing: 'joint',
      year: 2025,
      label: 'Familie Berg',
      entities: [...assessment.entities, { id: 'p2', kind: 'taxpayer', label: 'Ben', taxpayer_id: null, source_kind: null }],
    };
    serve([
      { result: balanced('-5.00'), overview: full },
      { assessment: joint, result: balanced('10.00'), overview: full },
    ]);
    renderApp('/uebersicht');
    expect(await screen.findByRole('heading', { level: 1, name: 'Für wen?' })).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Familie Berg' })).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: /2025.*Fertig.*10,00.€ nachzahlen/ })).toHaveAttribute('href', '/uebersicht?fall=2');
    await userEvent.setup().click(await screen.findByRole('link', { name: /2026.*Fertig.*5,00.€ zurück/ }));
    expect(await screen.findByRole('heading', { level: 1, name: 'Fall' })).toBeInTheDocument();
  });

  it('offers the other years of the same people in the head of a case', async () => {
    const lastYear: Assessment = { ...assessment, year: 2025 };
    const someoneElse: Assessment = { ...assessment, label: 'Ben' };
    serve([{ result: balanced('-5.00') }, { assessment: lastYear, result: balanced('10.00') }, { assessment: someoneElse, result: balanced('1.00') }]);
    renderApp('/uebersicht?fall=1');
    const years = await screen.findByRole('navigation', { name: 'Steuerjahre dieser Person' });
    expect(within(years).getByRole('link', { name: '2026' })).toHaveAttribute('aria-current', 'true');
    expect(within(years).getByRole('link', { name: '2025' })).toHaveAttribute('href', '/uebersicht?fall=2');
  });

  it('leaves somebody with one case alone, apart from the way to people and years', async () => {
    serve([{ result: balanced('-5.00') }]);
    renderApp('/uebersicht');
    expect(await screen.findByRole('heading', { level: 1, name: 'Fall' })).toBeInTheDocument();
    expect(screen.getByText('Steuerjahr 2026')).toBeInTheDocument();
    expect(screen.queryByRole('navigation', { name: 'Steuerjahre dieser Person' })).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('link', { name: 'Personen und Jahre' }));
    expect(await screen.findByRole('link', { name: /^2025 beginnen/ })).toHaveAttribute('href', '/start?von=1&jahr=2025');
  });
});

describe('the sums', () => {
  const value = (step: Step) => toCents(step.amount);

  it('adds every block of the chain up to the cent', () => {
    for (const block of ['income', 'tax', 'balance'] as const) {
      let running = 0n;
      for (const step of full.steps.filter((s) => s.block === block)) {
        if (step.op === 'equals') expect(fromCents(value(step))).toBe(fromCents(running));
        else running += step.op === 'add' ? value(step) : -value(step);
      }
    }
  });

  it('shows signs only where the parts add up, also when a refund is read the other way round', () => {
    for (const origin of Object.values(full.origins)) {
      const signed = partsOf(origin).filter((p) => p.op !== null);
      if (signed.length === 0) continue;
      const total = signed.reduce((sum, p) => sum + (p.op === 'add' ? toCents(p.value) : -toCents(p.value)), 0n);
      const value = toCents(origin.value);
      expect(fromCents(total)).toBe(fromCents(origin.node === 'balance' && value < 0n ? -value : value));
    }
  });

  it('finds the way from the result to an answer', () => {
    expect(pathTo(full.origins, 'balance', 'hh.craftsmen_labour')).toEqual(['balance', 'assessed_income_tax', 'household_reduction', 'key:hh.craftsmen_labour']);
    expect(pathTo(full.origins, 'balance', 'unknown')).toEqual(['balance']);
  });

  it('keeps every bar inside the track', () => {
    for (const bar of bars(full.steps.filter((s) => s.block === 'balance'))) {
      expect(bar.start).toBeGreaterThanOrEqual(0);
      expect(bar.start + bar.width).toBeLessThanOrEqual(100.0001);
    }
  });

  it('reads the state of a case', () => {
    expect(caseState(undefined, [])).toBe('start');
    expect(caseState(result({ status: 'incomplete' }), [])).toBe('start');
    expect(caseState(balanced('0.00'), [])).toBe('even');
  });
});

describe('landing', () => {
  it('shows a refund that follows the taps to a visitor without a case', async () => {
    serve([]);
    renderApp('/');
    expect(await screen.findByRole('heading', { level: 1 })).toHaveTextContent('Mach deine Steuererklärung kostenlos selbst');
    const refund = screen.getByRole('status');
    expect(refund).toHaveTextContent('575,00 €');
    await userEvent.setup().click(screen.getByRole('button', { name: /^Spenden/ }));
    await waitFor(() => expect(refund).toHaveTextContent('642,00 €'));
    expect(screen.getAllByRole('link', { name: 'Jetzt starten' })[0]).toHaveAttribute('href', '/start');
  });

  it('leads to the dashboard once there is a case, and stays at /info', async () => {
    serve([{ result: balanced('-1.00'), overview: full }]);
    const { unmount } = renderApp('/');
    expect(await screen.findByRole('heading', { level: 1, name: 'Fall' })).toBeInTheDocument();
    unmount();
    renderApp('/info');
    expect(await screen.findByRole('link', { name: 'Zur Übersicht' })).toHaveAttribute('href', '/uebersicht');
  });
});
