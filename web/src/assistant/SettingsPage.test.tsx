import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { LocalHelp } from '../browser/LocalHelp';
import { EditionContext, type Edition } from '../edition';
import type { Status } from './api';
import { SettingsPage } from './SettingsPage';
import { texts } from './texts';

const s = texts.setup;
const off: Status = {
  configured: false, source: 'user', editable: true, consent_editable: true, provider: 'off', model: '', url: '', host: null, region: null,
  has_key: false, local: false, case_data: false, sensitive: false, reason: 'off', device: null,
};
const openai: Status = { ...off, configured: true, provider: 'openai', model: 'm1', host: 'api.openai.com', has_key: true, reason: null };

/** Answers by "METHOD path"; every call is kept. */
function server(answers: Record<string, unknown>) {
  const calls: { call: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const call = `${init?.method ?? 'GET'} ${url.replace('/api/assistant', '')}`;
    calls.push({ call, body: init?.body ? JSON.parse(init.body as string) : undefined });
    const answer = answers[call];
    return typeof answer === 'string' ? new Response(JSON.stringify({ detail: answer }), { status: 422 }) : new Response(JSON.stringify(answer));
  });
  return { calls, last: (call: string) => calls.filter((c) => c.call === call).at(-1)?.body };
}

const browser: Edition = { device: null, reminder: null, localHelp: <LocalHelp />, onPhone: false };

function open(edition: Edition | null = null) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <EditionContext value={edition}>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </EditionContext>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

const button = (name: string | RegExp) => screen.findByRole('button', { name });

afterEach(() => vi.unstubAllGlobals());

describe('SettingsPage', () => {
  it('leads from a model of the own to a provider on a phone, without commands for a computer', async () => {
    server({ 'GET /status': off });
    const user = open({ ...browser, onPhone: true });
    await user.click(await button(/^Ein Modell auf meinem Computer/));
    await user.click(await button(s.next));
    expect(await screen.findByRole('heading', { name: s.inBrowser.phoneTitle })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: s.search })).toBeNull();
    await user.click(await button(s.inBrowser.phoneAction));
    expect(await button(/^OpenAI/)).toBeInTheDocument();
  });

  it('leads from the provider over the key to the model', async () => {
    const api = server({ 'GET /status': off, 'POST /models': { models: [{ id: 'm1', name: 'M1' }, { id: 'm2', name: 'M2' }], error: null }, 'PUT /settings': openai });
    const user = open();
    await user.click(await button(/^OpenAI/));
    await user.click(await button(s.next));
    expect(screen.getByRole('link', { name: 'Schlüssel bei OpenAI anlegen' })).toHaveAttribute('href', expect.stringMatching(/^https:/));
    await user.click(await button(s.next));
    expect(screen.getByRole('alert')).toHaveTextContent(s.keyRequired);
    await user.type(screen.getByLabelText(s.keyLabel), ' test-key ');
    await user.click(await button(s.next));
    await user.selectOptions(await screen.findByLabelText(s.modelLabel), 'M2');
    await user.click(await button(s.save));
    expect(await screen.findByRole('heading', { name: s.readyTitle })).toBeInTheDocument();
    expect(api.last('PUT /settings')).toEqual({ provider: 'openai', url: '', key: 'test-key', model: 'm2' });
  });

  it('explains a refused key in plain words', async () => {
    server({ 'GET /status': off, 'POST /models': { models: [], error: 'invalid_key' } });
    const user = open();
    await user.click(await button(/^Anthropic/));
    await user.click(await button(s.next));
    await user.type(screen.getByLabelText(s.keyLabel), 'wrong');
    await user.click(await button(s.next));
    expect(await screen.findByRole('alert')).toHaveTextContent(s.errors.invalid_key!);
  });

  it('finds the models of the own computer only when asked', async () => {
    const local = { ...openai, provider: 'local', local: true, has_key: false, case_data: true, sensitive: true };
    const found = { found: true, url: 'http://localhost:11434', models: [{ id: 'llama', name: 'llama (8B)' }] };
    const api = server({ 'GET /status': off, 'POST /detect': found, 'PUT /settings': local });
    const user = open();
    await user.click(await button(/^Ein Modell auf meinem Computer/));
    await user.click(await button(s.next));
    expect(api.calls.map((c) => c.call)).toEqual(['GET /status']);
    await user.click(await button(s.search));
    // A single model needs no choice.
    expect(await screen.findByLabelText(s.modelLabel)).toHaveValue('llama');
    await user.click(await button(s.save));
    expect(await screen.findByText(s.seesLocal)).toBeInTheDocument();
    expect(api.last('PUT /settings')).toEqual({ provider: 'local', url: 'http://localhost:11434', model: 'llama' });
  });

  it('says what to do without Ollama', async () => {
    server({ 'GET /status': off, 'POST /detect': { found: false, url: '', models: [] } });
    const user = open();
    await user.click(await button(/^Ein Modell auf meinem Computer/));
    await user.click(await button(s.next));
    await user.click(await button(s.search));
    expect(await screen.findByRole('alert')).toHaveTextContent(s.localMissing);
    expect(screen.getByRole('link', { name: s.localLink })).toBeInTheDocument();
  });

  it('asks for health and religion only after a yes to the case', async () => {
    const api = server({ 'GET /status': openai, 'PUT /consent': { ...openai, case_data: true } });
    const user = open();
    const first = await screen.findByRole('group', { name: s.caseData('OpenAI') });
    expect(first.querySelector('[aria-pressed="true"]')).toHaveTextContent(s.no);
    expect(screen.queryByRole('group', { name: s.sensitive })).toBeNull();
    await user.click(await button(s.yes));
    expect(await screen.findByRole('group', { name: s.sensitive })).toBeInTheDocument();
    expect(api.last('PUT /consent')).toEqual({ case_data: true, sensitive: false });
  });

  it('checks the connection', async () => {
    const answers: Record<string, unknown> = { 'GET /status': openai, 'POST /check': { ok: false, error: 'limit', tools: false } };
    server(answers);
    const user = open();
    await user.click(await button(s.check));
    expect(await screen.findByRole('alert')).toHaveTextContent(s.errors.limit!);
    answers['POST /check'] = { ok: true, error: null, tools: true };
    await user.click(await button(s.check));
    expect(await screen.findByText(s.works)).toBeInTheDocument();
  });

  it('switches off and says that the key goes too', async () => {
    const api = server({ 'GET /status': openai, 'PUT /settings': off });
    const user = open();
    await user.click(await button(s.turnOffWithKey));
    expect(await screen.findByRole('heading', { name: s.title })).toBeInTheDocument();
    expect(api.calls.map((c) => c.call)).toContain('PUT /settings');
  });

  it('offers nothing where the operator decides', async () => {
    server({ 'GET /status': { ...openai, source: 'environment', editable: false, consent_editable: false } });
    open();
    expect(await screen.findByText(s.byOperator)).toBeInTheDocument();
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('says so where nothing can be set up', async () => {
    server({ 'GET /status': { ...off, editable: false, consent_editable: false } });
    open();
    expect(await screen.findByText(s.operatorOnly)).toBeInTheDocument();
  });

  describe('in the browser edition', () => {
    it('says where the key is kept, and names a provider that refuses pages', async () => {
      server({ 'GET /status': off, 'POST /models': { models: [], error: 'browser_refused' } });
      const user = open(browser);
      await user.click(await button(/^Anthropic/));
      await user.click(await button(s.next));
      expect(screen.getByText(s.inBrowser.keyHint)).toBeInTheDocument();
      expect(screen.getByText(s.inBrowser.keyRisk)).toBeInTheDocument();
      expect(screen.queryByText(s.keyHint)).not.toBeInTheDocument();
      await user.type(screen.getByLabelText(s.keyLabel), 'test-key');
      await user.click(await button(s.next));
      expect(await screen.findByRole('alert')).toHaveTextContent(s.inBrowser.errors.browser_refused!);
    });

    it('shows for each system how Ollama lets this page ask', async () => {
      server({ 'GET /status': off, 'POST /detect': { found: false, url: '', models: [] } });
      const user = open(browser);
      await user.click(await button(/^Ein Modell auf meinem Computer/));
      await user.click(await button(s.next));
      await user.click(await button(s.search));
      const help = await screen.findByRole('alert');
      for (const [system, command] of [
        ['Windows', `setx OLLAMA_ORIGINS "${location.origin}"`],
        ['Mac', `launchctl setenv OLLAMA_ORIGINS "${location.origin}"`],
        ['Linux', `Environment="OLLAMA_ORIGINS=${location.origin}"`],
      ] as const) {
        await user.click(screen.getByRole('button', { name: system }));
        expect(help).toHaveTextContent(command);
      }
    });
  });

  it('offers the model of the device first and needs nothing else for it', async () => {
    const there: Status = { ...off, device: { available: true, reason: null } };
    const chosen: Status = { ...there, configured: true, provider: 'device', local: true, case_data: true, sensitive: true, reason: null };
    const api = server({ 'GET /status': there, 'PUT /settings': chosen });
    const user = open(browser);
    await button(new RegExp(`^${s.device.label}`));
    expect(screen.getAllByRole('button')[0]).toHaveTextContent(s.device.label);
    await user.click(screen.getByRole('button', { name: new RegExp(`^${s.device.label}`) }));
    await user.click(await button(s.save));
    expect(await screen.findByText(s.deviceModel)).toBeInTheDocument();
    expect(screen.getByText(s.seesDevice)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: s.check })).not.toBeInTheDocument();
    expect(api.last('PUT /settings')).toEqual({ provider: 'device', url: '', model: '' });
  });

  it.each(Object.entries(s.deviceOff))('says why the model of the device is off: %s', async (reason, words) => {
    server({ 'GET /status': { ...off, device: { available: false, reason } } });
    open(browser);
    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: new RegExp(`^${s.device.label}`) })).not.toBeInTheDocument();
  });
});
