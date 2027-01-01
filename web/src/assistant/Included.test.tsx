import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { findVoice, keepChoice, HOME, readChoice } from '../voice/choice';
import { Setup } from '../voice/Setup';
import { v } from '../voice/texts';
import type { Status } from './api';
import { AssistantPanel } from './AssistantPanel';
import { SettingsPage } from './SettingsPage';
import { texts } from './texts';

const i = texts.included;
const none: Status = {
  configured: false, source: 'user', editable: true, consent_editable: true, provider: 'off', model: '', url: '', host: null, region: null,
  has_key: false, local: false, case_data: false, sensitive: false, reason: 'off', device: null, included: { name: 'EXAMPLE-1', operator: 'Beispiel', new: true },
};
const on: Status = { ...none, configured: true, provider: 'included', model: 'EXAMPLE-1', host: 'Beispiel', reason: null, included: { ...none.included!, new: false } };
const voice = { host: null as string | null, local: false, listens: false, speaks: false, has_key: false, url: '', voice: '', operator: 'Fish Audio' };

/** The program in the page; `refuse` answers a choice by its path. */
function program({ status = none, speech = true, refuse = {} }: { status?: Status; speech?: boolean; refuse?: Record<string, string> } = {}) {
  const now = { status, voice };
  const puts: { path: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const path = url.replace('/api/assistant', '');
    if (init?.method === 'PUT') {
      puts.push({ path, body: JSON.parse(init.body as string) });
      if (refuse[path]) return Response.json({ detail: refuse[path] }, { status: 422 });
      if (path === '/settings') now.status = on;
      else now.voice = { ...voice, host: 'Fish Audio', listens: true, speaks: true };
    }
    return Response.json(path.startsWith('/speech') ? { offered: true, providers: speech ? { included: now.voice } : {} } : now.status);
  });
  return { puts, now };
}

function show(what: React.ReactNode) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>{what}</MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}
const button = (name: string | RegExp) => screen.findByRole('button', { name });
const PUT_MODEL = { path: '/settings', body: { provider: 'included', url: '', model: '' } };
const PUT_VOICE = { path: '/speech/included', body: { listen: true, speak: true, agreed: true, voice: '' } };

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe('what the host includes', () => {
  it('comes first in the settings, names both receivers and is on after one tap', async () => {
    const { puts } = program();
    const user = show(<SettingsPage />);
    expect(await screen.findByText(i.goes.model)).toHaveTextContent('Beispiel');
    expect(screen.getByText(i.goes.speech)).toHaveTextContent('Fish Audio');
    expect(screen.getByText(i.free)).toBeVisible();
    expect(await button(/^OpenAI/)).toBeVisible();
    expect(puts).toEqual([]);
    await user.click(await button(i.agree));
    expect(await screen.findByText('Die KI von Beispiel')).toBeVisible();
    expect(screen.getByText(texts.setup.caseData('Beispiel'))).toBeVisible();
    expect(puts).toEqual([PUT_MODEL, PUT_VOICE]);
    expect(readChoice()).toMatchObject({ listen: 'included', speak: 'included', agreed: { included: 'Fish Audio' }, sensitive: false });
  });

  it('can be the writing alone', async () => {
    const { puts } = program();
    const user = show(<SettingsPage />);
    await user.click(await button(i.only.model));
    expect(await screen.findByText('Die KI von Beispiel')).toBeVisible();
    expect(puts).toEqual([PUT_MODEL]);
    expect(readChoice()).toEqual(HOME);
  });

  it('is offered in the chat until somebody decided', async () => {
    program();
    const user = show(<AssistantPanel year={2026} caseId={null} />);
    await user.click(await button(texts.open));
    await user.click(await button(i.agree));
    expect(await screen.findByText('Antwortet mit KI von Beispiel')).toBeVisible();
    await waitFor(() => expect(screen.queryByText(i.title)).toBeNull());
  });

  it('leaves the chat alone after a no', async () => {
    program({ status: { ...none, included: { ...none.included!, new: false } } });
    const user = show(<AssistantPanel year={2026} caseId={null} />);
    await user.click(await button(texts.open));
    expect(await screen.findByText('Antwortet aus der eingebauten Hilfe')).toBeVisible();
    expect(screen.queryByText(i.title)).toBeNull();
  });

  it('starts the interview with voice and model after one tap in the dialog', async () => {
    const { puts } = program();
    expect(await findVoice()).toBeNull();
    const ready = vi.fn();
    const user = show(<Setup onReady={ready} onCancel={() => undefined} />);
    await user.click(await button(i.begin));
    await waitFor(() => expect(ready).toHaveBeenCalled());
    expect(puts).toEqual([PUT_VOICE, PUT_MODEL]);
    vi.stubGlobal('Audio', class {});
    expect(await findVoice()).toMatchObject({ allAllowed: false, voice: { listener: { receiver: { name: 'Fish Audio' } } } });
  });

  it('is first in the whole choice, with the voices and without a field for a key', async () => {
    program();
    const user = show(<Setup onReady={() => undefined} />);
    await user.click(await button(v.setup.other));
    const listen = screen.getByRole('group', { name: v.setup.roles.listen });
    const speak = screen.getByRole('group', { name: v.setup.roles.speak });
    for (const group of [listen, speak]) expect(group.querySelector('button')).toHaveTextContent('Die Stimme der Beta');
    await user.click(listen.querySelector('button')!);
    await user.click(speak.querySelector('button')!);
    expect(screen.getByRole('button', { name: /^Markus/ })).toBeVisible();
    expect(screen.queryByRole('button', { name: /^Eigene Stimme/ })).toBeNull();
    expect(document.querySelector('input:not([type=checkbox])')).toBeNull();
  });

  it.each(['logged_out', 'daily_limit', 'unavailable'])('says what is wrong: %s', async (code) => {
    program({ refuse: { '/speech/included': code } });
    const user = show(<SettingsPage />);
    await user.click(await button(i.agree));
    expect(await screen.findByRole('alert')).toHaveTextContent(i.errors[code]!);
    expect(readChoice()).toEqual(HOME);
  });

  it('says once that it is gone and goes on without it', async () => {
    program({ status: { ...none, provider: 'included', reason: 'not_included', included: null }, speech: false });
    keepChoice({ ...HOME, listen: 'included', speak: 'included', agreed: { included: 'Fish Audio' } });
    expect(await findVoice()).toBeNull();
    const user = show(<SettingsPage />);
    expect(await screen.findByText(i.gone.not_included!)).toBeVisible();
    expect(await button(/^Nein/)).toHaveAttribute('aria-pressed', 'true');
    await user.click(await button(v.setup.open));
    expect(await screen.findByText(v.setup.gone)).toBeVisible();
    expect(screen.queryByText(i.title)).toBeNull();
  });

  it('asks again when somebody else gets the questions', async () => {
    program({ status: { ...none, provider: 'included', reason: 'new_receiver', included: { name: 'x', operator: 'Somebody', new: false } }, speech: false });
    show(<SettingsPage />);
    expect(await screen.findByText(i.gone.new_receiver!)).toBeVisible();
    expect(await screen.findByText(i.goes.model)).toHaveTextContent('Somebody');
  });

  it('changes nothing without the entry', async () => {
    program({ status: { ...none, included: null }, speech: false });
    show(<SettingsPage />);
    expect(await button(/^OpenAI/)).toBeVisible();
    expect(screen.queryByText(i.title)).toBeNull();
    expect(screen.queryByText(i.own)).toBeNull();
  });
});
