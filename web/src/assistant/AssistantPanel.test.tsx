import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { AnswerEvent, AnswerTurn, Source, Status } from './api';
import { AssistantPanel } from './AssistantPanel';
import { forgetConversation, forgetConversations } from './conversation';
import { texts } from './texts';

const offline: Status = {
  configured: false, source: 'user', editable: true, consent_editable: true, provider: 'off', model: '', url: '', host: null, region: null,
  has_key: false, local: false, case_data: false, sensitive: false, reason: 'off', device: null,
};
const model: Status = {
  ...offline, configured: true, source: 'environment', editable: false, provider: 'ionos', host: 'llm.example.org', model: 'fake-model', region: 'Berlin', reason: null,
};
const source = (over: Partial<Source> = {}): Source => ({ kind: 'question', id: 'k', title: 'Bruttolohn', citation: null, url: null, checked: true, key: 'src.s1.gross_wage', ...over });

const turn = (content = 'Antwort', over: Partial<AnswerTurn> = {}): AnswerTurn => ({ content, case_data: false, sensitive: false, masked: true, mark: 'abc', ...over });

const plain: AnswerEvent[] = [
  { type: 'text', text: '<b>Ant' },
  { type: 'text', text: 'wort</b>' },
  { type: 'sources', items: [source(), source({ kind: 'parameter', id: 'p', title: 'Pauschbetrag', citation: '§ 9a EStG; § 1', url: 'https://example.org/9a', key: null })] },
  { type: 'done', origin: 'model', turn: turn() },
];

/** Answers like the server: one JSON object per line, cut at any place. */
function lines(events: AnswerEvent[]): ReadableStream {
  const bytes = new TextEncoder().encode(events.map((event) => `${JSON.stringify(event)}\n`).join(''));
  return new ReadableStream({
    start(controller) {
      for (let i = 0; i < bytes.length; i += 7) controller.enqueue(bytes.slice(i, i + 7));
      controller.close();
    },
  });
}

function server(initial: Status, answerStatus = 200) {
  const state = { status: initial, events: plain, sent: [] as Record<string, unknown>[], stored: [] as unknown[] };
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (url === '/api/assistant/status') return new Response(JSON.stringify(state.status));
    const body = JSON.parse(init?.body as string) as Record<string, unknown>;
    if (url === '/api/assessments/1/changes') {
      state.stored.push(body.facts);
      return new Response(JSON.stringify({ assessment: {}, facts: [] }));
    }
    state.sent.push(body);
    return answerStatus === 200 ? new Response(lines(state.events)) : new Response('{"detail":"x"}', { status: answerStatus });
  });
  return state;
}

function panel(questionKey?: string, caseId: number | null = 1) {
  return (
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <AssistantPanel year={2026} caseId={caseId} questionKey={questionKey} />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

async function openPanel(questionKey?: string, caseId: number | null = 1) {
  const user = userEvent.setup();
  const view = render(panel(questionKey, caseId));
  await user.click(screen.getByRole('button', { name: texts.open }));
  return Object.assign(user, { view });
}

const field = () => screen.getByLabelText(texts.inputLabel);

afterEach(() => {
  forgetConversations();
  localStorage.clear();
  vi.unstubAllGlobals();
});

describe('AssistantPanel', () => {
  it('writes the answer of the model as plain text with links to its sources', async () => {
    const state = server({ ...model, source: 'user' });
    const user = await openPanel('src.s1.gross_wage');
    await user.click(screen.getByRole('button', { name: 'Was ist gemeint?' }));
    await user.click(await screen.findByRole('button', { name: texts.consent }));
    expect(await screen.findByText('<b>Antwort</b>')).toBeInTheDocument();
    expect(await screen.findByText('KI von IONOS')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Bruttolohn' })).toHaveAttribute('href', '/fall/1/los?frage=src.s1.gross_wage');
    expect(screen.getByRole('link', { name: 'Pauschbetrag' })).toHaveAttribute('href', 'https://example.org/9a');
    expect(screen.getByText('<b>Antwort</b>').closest('[aria-live="polite"]')).not.toBeNull();
    expect(state.sent).toEqual([{ year: 2026, assessment_id: 1, question_key: 'src.s1.gross_wage', message: 'Was ist gemeint?', history: [] }]);
  });

  it('shows passages of the built-in help, the first one open', async () => {
    const state = server(offline);
    state.events = [
      { type: 'passages', items: [{ ...source({ title: 'Erste' }), body: 'Text eins' }, { ...source({ id: 'z', title: 'Zweite' }), body: 'Text zwei' }] },
      { type: 'done', origin: 'catalogue', turn: turn() },
    ];
    const user = await openPanel();
    await user.type(field(), 'Lohn{Enter}');
    expect(await screen.findByText('Text eins')).toBeVisible();
    expect(screen.getByText('Text zwei')).not.toBeVisible();
    expect(await screen.findByText(texts.fromCatalogue)).toBeInTheDocument();
  });

  it('ends an answer on request and keeps what is there', async () => {
    let signal: AbortSignal | null | undefined;
    vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
      if (url === '/api/assistant/status') return new Response(JSON.stringify({ ...model, source: 'user' }));
      signal = init?.signal;
      return new Response(
        new ReadableStream({
          start(controller) {
            controller.enqueue(new TextEncoder().encode(`${JSON.stringify({ type: 'text', text: 'Der Anfang' })}\n`));
            signal?.addEventListener('abort', () => controller.error(signal?.reason));
          },
        }),
      );
    });
    const user = await openPanel();
    await user.type(field(), 'Frage{Enter}');
    await user.click(await screen.findByRole('button', { name: texts.consent }));
    expect(await screen.findByText('Der Anfang')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: texts.stop }));
    expect(await screen.findByText(texts.stopped)).toBeInTheDocument();
    expect(signal?.aborted).toBe(true);
    expect(screen.getByText('Der Anfang')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: texts.stop })).not.toBeInTheDocument();
    expect(screen.queryByText(texts.failed)).not.toBeInTheDocument();
  });

  it('takes back what was written before a look-up', async () => {
    const state = server(offline);
    state.events = [{ type: 'text', text: 'Moment' }, { type: 'restart' }, { type: 'text', text: 'Fertig' }, { type: 'done', origin: 'model', turn: turn() }];
    const user = await openPanel();
    await user.type(field(), 'Frage{Enter}');
    expect(await screen.findByText('Fertig')).toBeInTheDocument();
    expect(screen.queryByText(/Moment/)).toBeNull();
  });

  it('stores a proposed answer only after the click', async () => {
    const state = server(offline);
    state.events = [
      { type: 'text', text: 'Passt das?' },
      { type: 'proposal', key: 'src.s1.commuting_days', value: '217', question: 'An wie vielen Tagen?', shown: '217' },
      { type: 'step', key: 'src.s1.commuting_km', label: 'Wie weit ist es?' },
      { type: 'done', origin: 'model', turn: turn() },
    ];
    const user = await openPanel();
    await user.type(field(), '217 Tage{Enter}');
    const accept = await screen.findByRole('button', { name: texts.accept });
    expect(screen.getByRole('link', { name: 'Wie weit ist es?' })).toHaveAttribute('href', '/fall/1/los?frage=src.s1.commuting_km');
    expect(state.stored).toEqual([]);
    await user.click(accept);
    expect(await screen.findByText(texts.accepted)).toBeInTheDocument();
    expect(state.stored).toEqual([[{ key: 'src.s1.commuting_days', value: '217' }]]);
  });

  it('shows a short sentence above a block and asks the next question from there', async () => {
    const state = server(offline);
    const last = { date: '2027-08-02', days: 3, citation: '§ 149 AO' };
    state.events = [
      { type: 'text', text: 'Der letzte Tag ist der 02.08.2027.', short: 'Du musst abgeben.' },
      { type: 'block', block: { kind: 'deadline', year: 2026, must: true, last } },
      { type: 'block', block: { kind: 'followups', questions: ['Und dann?'] } },
      { type: 'done', origin: 'catalogue', turn: turn() },
    ];
    const user = await openPanel();
    await user.type(field(), 'Bis wann?{Enter}');
    expect(await screen.findByText('Du musst abgeben.')).toBeInTheDocument();
    expect(screen.queryByText(/02\.08\.2027/)).toBeNull();
    state.events = [
      { type: 'text', text: 'Der ganze Satz.', short: 'Kurz.' },
      { type: 'block', block: { kind: 'later' } as never },
      { type: 'done', origin: 'catalogue', turn: turn() },
    ];
    await user.click(await screen.findByRole('button', { name: 'Und dann?' }));
    // A kind this page cannot draw leaves the whole text.
    expect(await screen.findByText('Der ganze Satz.')).toBeInTheDocument();
    expect(state.sent.map((sent) => sent.message)).toEqual(['Bis wann?', 'Und dann?']);
    expect(screen.queryByRole('button', { name: 'Und dann?' })).toBeNull();
  });

  it('keeps the conversation of a case while the pages change', async () => {
    server(offline);
    const user = await openPanel();
    await user.type(field(), 'Meine Frage{Enter}');
    await screen.findByText('<b>Antwort</b>');
    user.view.unmount();
    await openPanel();
    expect(screen.getByText('<b>Antwort</b>')).toBeInTheDocument();
    user.view.unmount();
  });

  it.each([
    ['question', 'src.s1.gross_wage', 1, texts.starters.question],
    ['case', undefined, 1, texts.starters.case],
    ['no case', undefined, null, texts.starters.general],
  ] as const)('offers three questions that fit: %s', async (_, key, caseId, wanted) => {
    server(offline);
    await openPanel(key, caseId);
    expect(screen.getAllByRole('listitem').map((item) => item.textContent)).toEqual(wanted);
  });

  it('asks for consent once per recipient and names provider, host and region', async () => {
    const state = server(model);
    const user = await openPanel();
    await user.type(field(), 'Erste Frage{Enter}');
    const notice = await screen.findByRole('alert');
    expect(notice).toHaveTextContent('IONOS');
    expect(notice).toHaveTextContent('llm.example.org');
    expect(notice).toHaveTextContent('Region Berlin');
    expect(notice).toHaveTextContent('keine persönlichen Daten');
    expect(state.sent).toHaveLength(0);

    await user.click(screen.getByRole('button', { name: texts.consent }));
    expect(await screen.findByText('KI von IONOS')).toBeInTheDocument();
    await user.type(field(), 'Zweite Frage{Enter}');
    await waitFor(() => expect(state.sent).toHaveLength(2));
    expect(screen.queryByRole('alert')).toBeNull();
    expect(state.sent[1]?.history).toHaveLength(2);
  });

  it.each([
    ['provider', { ...model, provider: 'openai' }],
    ['access', { ...model, case_data: true }],
    ['host', { ...model, host: 'other.example.org' }],
    ['model', { ...model, model: 'other-model' }],
  ] as [string, Status][])('asks again when the %s changes and leaves the old chat out', async (_, changed) => {
    const state = server(model);
    const user = await openPanel();
    await user.type(field(), 'Erste Frage{Enter}');
    await user.click(await screen.findByRole('button', { name: texts.consent }));
    await screen.findByText('<b>Antwort</b>');

    state.status = changed;
    await user.type(field(), 'Zweite Frage{Enter}');
    await screen.findByRole('button', { name: texts.consent });
    expect(state.sent).toHaveLength(1);
    await user.click(screen.getByRole('button', { name: texts.consent }));
    await waitFor(() => expect(state.sent).toHaveLength(2));
    expect(state.sent[1]?.history).toEqual([]);
  });

  const chosen: Status = { ...model, source: 'user', editable: true };
  const full = { case_data: true, sensitive: true };
  const local: Status = { ...chosen, ...full, local: true };
  it.each([
    ['a built-in answer', offline, { ...full, masked: false }, chosen, false],
    ['a built-in answer with names', offline, { ...full, masked: false }, { ...chosen, ...full }, false],
    ['a built-in answer', offline, { ...full, masked: false }, local, true],
    ['a built-in answer without a case', offline, {}, chosen, true],
    ['an answer of a local model', local, { ...full, masked: false }, { ...chosen, ...full }, false],
    ['an answer before the consent was withdrawn', { ...chosen, case_data: true }, { case_data: true }, chosen, false],
  ] as [string, Status, Partial<AnswerTurn>, Status, boolean][])('sends %s only to a reader who may see it (%#)', async (_, before, access, after, sent) => {
    const state = server(before);
    const agreeTo = async (status: Status) => {
      if (status.configured && !status.local) await user.click(await screen.findByRole('button', { name: texts.consent }));
    };
    state.events = [{ type: 'text', text: 'Kirchensteuer 654 €' }, { type: 'done', origin: 'catalogue', turn: turn('Kirchensteuer 654 €', access) }];
    const user = await openPanel();
    await user.type(field(), 'Erste Frage{Enter}');
    await agreeTo(before);
    await screen.findByText('Kirchensteuer 654 €');
    state.status = after;
    await user.type(field(), 'Zweite Frage{Enter}');
    await agreeTo(after);
    await waitFor(() => expect(state.sent).toHaveLength(2));
    const history = [{ role: 'user', content: 'Erste Frage' }, { role: 'assistant', content: 'Kirchensteuer 654 €', mark: 'abc' }];
    expect(state.sent[1]?.history).toEqual(sent ? history : []);
  });

  it('forgets the chat of a deleted case', async () => {
    server(offline);
    const user = await openPanel();
    await user.type(field(), 'Erste Frage{Enter}');
    await screen.findByText('<b>Antwort</b>');
    act(() => forgetConversation(1));
    expect(screen.queryByText('<b>Antwort</b>')).toBeNull();
  });

  it('does not ask again after a reload, and asks about a model set up in the app as well', async () => {
    const state = server(chosen);
    const user = await openPanel();
    await user.type(field(), 'Erste Frage{Enter}');
    await user.click(await screen.findByRole('button', { name: texts.consent }));
    await waitFor(() => expect(state.sent).toHaveLength(1));
    act(() => forgetConversations());
    await user.type(field(), 'Zweite Frage{Enter}');
    await waitFor(() => expect(state.sent).toHaveLength(2));
    expect(screen.queryByRole('button', { name: texts.consent })).toBeNull();
  });

  it('sends nothing when the notice is cancelled', async () => {
    const state = server(model);
    const user = await openPanel();
    await user.type(field(), 'Frage{Enter}');
    await user.click(await screen.findByRole('button', { name: texts.cancel }));
    expect(state.sent).toHaveLength(0);
    expect(field()).toHaveFocus();
  });

  it('traps the focus, closes with Escape and returns the focus', async () => {
    server(offline);
    const user = await openPanel();
    const dialog = screen.getByRole('dialog', { name: texts.title });
    expect(field()).toHaveFocus();
    for (let i = 0; i < 6; i++) {
      await user.tab();
      expect(dialog).toContainElement(document.activeElement as HTMLElement);
    }
    await user.tab({ shift: true });
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByRole('button', { name: texts.open })).toHaveFocus();
  });

  it('explains the rate limit', async () => {
    server(offline, 429);
    const user = await openPanel();
    await user.type(field(), 'Frage{Enter}');
    expect(await screen.findByRole('alert')).toHaveTextContent(texts.tooMany);
    expect(field()).toHaveValue('Frage');
  });

  it('invites to tell an answer on a step when the model of the device reads it', async () => {
    const device: Status = { ...offline, configured: true, provider: 'device', local: true, case_data: true, sensitive: true, reason: null, device: { available: true, reason: null } };
    const api = server(device);
    api.events = [
      { type: 'text', text: 'Das habe ich verstanden.' },
      { type: 'proposal', key: 'src.job.commuting_km', value: '24', question: 'Wie viele Kilometer?', shown: '24' },
      { type: 'done', origin: 'model', turn: turn() },
    ];
    const user = await openPanel('src.job.commuting_km');
    await user.type(await screen.findByLabelText(texts.tellLabel), 'Ich fahre 24 Kilometer.');
    expect(screen.getByText(texts.tellIntro)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: texts.sendAny }));
    expect(await screen.findByText('KI auf diesem Gerät')).toBeInTheDocument();
    expect(api.stored).toEqual([]);
    await user.click(screen.getByRole('button', { name: texts.accept }));
    await waitFor(() => expect(api.stored).toEqual([[{ key: 'src.job.commuting_km', value: '24' }]]));
  });

  it('asks for a question everywhere else', async () => {
    server({ ...offline, configured: true, provider: 'device', local: true, reason: null, device: { available: true, reason: null } });
    await openPanel();
    expect(await screen.findByLabelText(texts.inputLabel)).toBeInTheDocument();
    expect(screen.queryByText(texts.tellIntro)).not.toBeInTheDocument();
  });
});
