import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assessment, catalogue, question } from '../../test-utils';
import type { Catalogue } from '../../types';
import { texts } from '../texts';
import { Blocks } from './Blocks';
import { turnsOf } from './queue';
import { b } from './texts';
import { canShow, type Block, type DeadlineBlock, type ResultBlock, type TryBlock } from './types';

const result: ResultBlock = {
  kind: 'result', year: 2026, balance: '-548.00', tax: '10000.00', paid: '10548.00',
  deductions: [{ label: 'Werbungskosten', amount: '2000.00' }, { label: 'Sonderausgaben', amount: '500.00' }],
};
const tryOut: TryBlock = {
  kind: 'try', key: 'src.s1.home_office_days', question: 'Homeoffice-Tage', type: 'number', unit: 'Tage', whole: true,
  min: '0', max: '366', end: '210', step: '1', value: '20', start: '20', now: '548.00',
};

function show(blocks: Block[], answer: (path: string, body: unknown, init?: RequestInit) => unknown = () => ({}), onAsk?: (question: string) => void, patterns: Partial<Catalogue> = {}) {
  const calls: { path: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const path = url.replace('/api', '');
    const body: unknown = init?.body ? JSON.parse(init.body as string) : undefined;
    calls.push({ path, body });
    const said = await answer(path, body, init);
    return said instanceof Response ? said : new Response(JSON.stringify(said));
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  if (blocks[0]?.kind !== 'questions') {
    // A case without open questions, as the pages around the chat have it.
    client.setQueryData(['assessment', 1], assessment);
    client.setQueryData(['catalogue', 2026], { ...catalogue, questions: [], ...patterns });
    client.setQueryData(['facts', 1], []);
    client.setQueryData(['result', 1], { missing: [], unsupported: [] });
  }
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <Blocks blocks={blocks} caseId={1} onLeave={() => {}} onAsk={onAsk} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe('blocks to look at', () => {
  it('shows the result with its deductions as text', () => {
    show([result]);
    const block = screen.getByRole('region', { name: 'Erstattung für 2026' });
    expect(block).toHaveTextContent('548 €');
    expect(within(block).getByText('Werbungskosten').nextElementSibling).toHaveTextContent('2.000 €');
    expect(block.querySelectorAll<HTMLElement>('.block-bar > span')[1]?.style.width).toBe('25%');
    expect(within(block).getByRole('link', { name: b.result.open })).toHaveAttribute('href', '/uebersicht?fall=1');
  });

  it('holds the amount back while the pages do, because the wage certificate has gaps', () => {
    const gap = question('tp.{taxpayer}.wage', 'cert_a', { required: true });
    show([result], undefined, undefined, { questions: [gap], screens: [{ id: 'cert_a', group: 'job', title: 'Lohnsteuerbescheinigung', title_named: null, short: null }] });
    expect(screen.queryByText(/548/)).toBeNull();
    expect(screen.getByRole('region', { name: b.unsettled.title })).toHaveTextContent(b.unsettled.certificate);
    expect(screen.getByRole('link', { name: b.unsettled.goOn })).toHaveAttribute('href', '/fall/1/los');
  });

  it('adds up a sum with signs that are read out', () => {
    show([{
      kind: 'breakdown', label: 'Einkünfte', amount: '3000.00', balance: false, hidden: true, explanation: 'Lohn ohne Kosten.', citation: '§ 19 EStG',
      parts: [{ label: 'Lohn', op: 'add', amount: '4000.00', text: '4.000 €' }, { label: 'Kosten', op: 'subtract', amount: '1000.00', text: '1.000 €' }],
      rules: [{ label: 'Pauschbetrag', text: '1.230 €', citation: '§ 9a EStG' }],
    }]);
    expect(screen.getByText('Kosten').nextElementSibling).toHaveTextContent('minus − 1.000 €');
    expect(screen.getByText('Lohn').nextElementSibling).toHaveTextContent(/^4.000 €$/);
    expect(screen.getByText(b.breakdown.hidden)).toBeVisible();
    expect(screen.getByText('§ 19 EStG')).not.toBeVisible();
  });

  it.each([
    [32, null, 'Noch 32 Tage'],
    [1, true, 'Das ist morgen'],
    [0, true, 'Das ist heute'],
    [-1, false, 'Seit gestern vorbei'],
    [-12, true, 'Seit 12 Tagen vorbei'],
    [90, true, 'Noch 90 Tage'],
    [91, true, 'Noch fast 3 Monate'],
    [1103, false, 'Noch gut 3 Jahre'],
    [1280, false, 'Noch über 3 Jahre'],
    [-146, true, 'Seit fast 5 Monaten vorbei'],
  ] as const)('says how far away the deadline is: %s', (days, must, words) => {
    const last = { date: '2027-08-02', days, citation: '§ 149 AO' };
    const block: DeadlineBlock = { kind: 'deadline', year: 2026, must, last, ...(must === null && { voluntary: { date: '2030-12-31', days: 1000, citation: '§ 169 AO' } }) };
    show([block]);
    expect(screen.getByText('2. August 2027')).toBeVisible();
    expect(screen.getByText(words)).toBeVisible();
    expect(screen.queryByText('31. Dezember 2030') !== null).toBe(must === null);
  });

  it('stores all assumed answers of a comparison after one tap', async () => {
    const calls = show(
      [{
        kind: 'compare', now: '548.00', then: '-120.00', difference: '668.00',
        changes: [{ key: 'a', value: '210', question: 'Homeoffice-Tage', shown: '210' }, { key: 'b', value: true, question: 'Eigenes Auto', shown: 'ja' }],
      }],
      () => ({ assessment, facts: [] }),
    );
    expect(screen.getByText('Nachzahlung 548 €')).toBeVisible();
    expect(screen.getByText('Erstattung 120 €')).toBeVisible();
    expect(calls).toEqual([]);
    await userEvent.click(screen.getByRole('button', { name: texts.accept }));
    expect(await screen.findByText(texts.accepted)).toBeVisible();
    expect(calls[0]).toEqual({ path: '/assessments/1/changes', body: { facts: [{ key: 'a', value: '210' }, { key: 'b', value: true }] } });
  });

  it('shows the parts of a question with their sum and the law folded below', () => {
    const law = { citation: '§ 9 Abs. 1 EStG', url: 'https://www.gesetze-im-internet.de/estg/__9.html', title: 'Werbungskosten', text: 'Der Wortlaut.', note: null };
    show([
      {
        kind: 'topics',
        topics: [
          { title: 'Deine Rechnung', text: 'Nur der Hinweg zählt.', rows: [{ label: 'Weg', how: '10 Tage', amount: '60 €' }], total: { label: 'Zusammen', how: '', amount: '60 €' }, steps: null, form: 'Anlage N', law: [law] },
          { title: 'Danach', text: '', rows: [], total: null, steps: { title: 'So geht es weiter', ordered: true, items: ['Warten'] }, form: null, law: [{ ...law, title: null, text: null }] },
        ],
        missing: 'Wie viele Tage?',
      },
    ]);
    expect(screen.getByRole('heading', { name: 'Deine Rechnung' })).toBeVisible();
    expect(screen.getByText('Zusammen').nextElementSibling).toHaveTextContent('60 €');
    expect(screen.getByText('Der Wortlaut.')).not.toBeVisible();
    fireEvent.click(screen.getAllByText(b.topics.law)[0]!);
    expect(screen.getByText('Der Wortlaut.')).toBeVisible();
    expect(screen.getAllByText(b.topics.read)[0]).toHaveAttribute('href', law.url);
    expect(screen.getByRole('heading', { name: 'So geht es weiter' })).toBeVisible();
    expect(screen.getByText('Wie viele Tage?')).toBeVisible();
  });

  it('ignores a kind it does not know', () => {
    expect(canShow({ kind: 'hologram' } as unknown as Block, 1)).toBe(false);
    expect(canShow(result, null)).toBe(false);
  });

  it('asks the next question', async () => {
    const onAsk = vi.fn();
    show([{ kind: 'followups', questions: ['Was fehlt noch?'] }], undefined, onAsk);
    await userEvent.click(screen.getByRole('button', { name: 'Was fehlt noch?' }));
    expect(onAsk).toHaveBeenCalledWith('Was fehlt noch?');
  });
});

describe('trying a number', () => {
  it('computes the value the slider rests on and stores only on request', async () => {
    const calls = show([tryOut], (path) => (path === '/assistant/try' ? { then: '-52.00', difference: '600.00' } : { assessment, facts: [] }));
    expect(screen.getByRole('button', { name: texts.accept })).toBeDisabled();
    const slider = screen.getByRole('slider');
    fireEvent.change(slider, { target: { value: '50' } });
    fireEvent.change(slider, { target: { value: '100' } });
    expect(await screen.findByText('mehr für dich')).toBeVisible();
    expect(screen.getByText(/Erstattung 52 €/)).toBeVisible();
    expect(screen.getByRole('textbox', { name: 'Homeoffice-Tage' })).toHaveValue('100');
    expect(calls).toEqual([{ path: '/assistant/try', body: { assessment_id: 1, key: tryOut.key, value: '100' } }]);
    await userEvent.click(screen.getByRole('button', { name: texts.accept }));
    expect(await screen.findByText(texts.accepted)).toBeVisible();
    expect(calls.find((call) => call.path === '/assessments/1/changes')?.body).toEqual({ facts: [{ key: tryOut.key, value: '100' }] });
  });

  it('lets the last value win over a slower answer', async () => {
    let first = (_: unknown) => {};
    show([tryOut], (_, body) => {
      const { value } = body as { value: string };
      return value === '20' ? new Promise((resolve) => (first = resolve)) : { then: '100.00', difference: '448.00' };
    });
    await waitFor(() => expect(first.length).toBe(1));
    fireEvent.change(screen.getByRole('slider'), { target: { value: '30' } });
    expect(await screen.findByText(/Nachzahlung 100 €/)).toBeVisible();
    first({ then: '548.00', difference: '0.00' });
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(screen.getByText(/Nachzahlung 100 €/)).toBeVisible();
  });

  it('refuses what the question does not take', async () => {
    const calls = show([tryOut], () => ({ then: null, difference: null }));
    fireEvent.change(screen.getByRole('textbox'), { target: { value: '400' } });
    expect(screen.getByRole('alert')).toHaveTextContent('366');
    expect(screen.getByRole('button', { name: texts.accept })).toBeDisabled();
    fireEvent.change(screen.getByRole('textbox'), { target: { value: '40' } });
    expect(await screen.findByText(b.try.incomplete)).toBeVisible();
    expect(calls).toHaveLength(1);
  });
});

describe('open questions', () => {
  const patterns: Catalogue = {
    ...catalogue,
    questions: [
      question('tp.{taxpayer}.birth_date', 'family', { type: 'date', required: true }),
      question('tp.{taxpayer}.church_member', 'family', { type: 'yes_no', required: true }),
      question('src.{source}.gross_wage', 'cert_a', { entity: 'source' }),
      question('src.{source}.wage_tax', 'cert_a', { entity: 'source' }),
      question('src.{source}.items', 'work', { entity: 'source', type: 'number' }),
      question('src.{source}.item_{n}_price', 'work', { entity: 'source', repeat: 'items' }),
    ],
    screens: [{ id: 'cert_a', group: 'job', title: 'Lohnsteuerbescheinigung', title_named: null, short: null }],
  };
  const keys = ['tp.p1.birth_date', 'tp.p1.church_member', 'src.s1.gross_wage', 'src.s1.wage_tax'];

  function serve(stored: string[], refuse = false) {
    return (path: string, body: unknown) => {
      if (path === '/assessments/1') return assessment;
      if (path === '/catalogue/2026') return patterns;
      if (path === '/assessments/1/changes') {
        if (refuse) return new Response('{"detail":"x"}', { status: 409 });
        stored.push(...(body as { facts: { key: string }[] }).facts.map((fact) => fact.key));
        return { assessment, facts: [] };
      }
      if (path === '/assessments/1/result') return { missing: keys.slice(0, 2).filter((key) => !stored.includes(key)).map((key) => ({ key })), unsupported: [] };
      if (path === '/assessments/1/facts') return [];
      return { block: result };
    };
  }

  it('leaves tables and papers to their own page, one turn per page', () => {
    const turns = turnsOf(patterns, assessment, [...keys, 'src.s1.items', 'src.s1.item_1_price']);
    expect(turns.map((turn) => [turn.key, turn.question !== null, turn.keys.length])).toEqual([
      ['tp.p1.birth_date', true, 1],
      ['tp.p1.church_member', true, 1],
      ['src.s1.gross_wage', false, 2],
      ['src.s1.items', false, 2],
    ]);
    expect(turns[2]?.title).toBe('Lohnsteuerbescheinigung');
  });

  it('asks one after the other and ends with the result', async () => {
    const stored: string[] = [];
    show([{ kind: 'questions', keys: keys.slice(0, 2) }], serve(stored));
    const user = userEvent.setup();
    const birth = await screen.findByRole('textbox', { name: /birth_date/ });
    expect(screen.getByText('1 von 2')).toBeVisible();
    await user.click(screen.getByRole('button', { name: b.questions.next }));
    expect(screen.getByRole('alert')).toBeVisible();
    await user.type(birth, '99.99.1990{Enter}');
    expect(screen.getByRole('alert')).toBeVisible();
    expect(stored).toEqual([]);
    await user.clear(birth);
    await user.type(birth, '01.02.1990{Enter}');
    await user.click(await screen.findByRole('button', { name: 'Nein' }));
    expect(await screen.findByRole('region', { name: 'Erstattung für 2026' })).toBeVisible();
    expect(stored).toEqual(keys.slice(0, 2));
  });

  it('keeps the question when it cannot be stored', async () => {
    show([{ kind: 'questions', keys: keys.slice(1, 2) }], serve(['tp.p1.birth_date'], true));
    await userEvent.click(await screen.findByRole('button', { name: 'Ja' }));
    expect(await screen.findByRole('alert')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Nein' })).toBeEnabled();
  });

  it('puts a question off and offers it again', async () => {
    show([{ kind: 'questions', keys: keys.slice(0, 1) }], serve(['tp.p1.church_member']));
    await userEvent.click(await screen.findByRole('button', { name: b.questions.later }));
    expect(screen.getByText(b.questions.skipped(1))).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: b.questions.again }));
    expect(screen.getByRole('textbox', { name: /birth_date/ })).toBeVisible();
  });
});
