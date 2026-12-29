import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderApp } from '../test-utils';
import type { Updates } from './api';
import { u } from './texts';

const state = (over: Partial<Updates> = {}): Updates => ({
  version: '2026.12.22', years: [2025, 2026], notes: [], previous: null, server: true, checked_at: null, program_too_old: false, offer: null, ...over,
});
const OFFER = {
  version: '2027.01.15',
  notes: [{ year: 2026, text: 'Mehr Geld für den Weg zur Arbeit.' }],
  changed: [{ id: 1, year: 2026, people: ['Kim', 'Alex'], before: '-100.00', after: '-211.50' }],
};

/** Answers by "METHOD path"; a number is an error with the given code. */
function serve(answers: Record<string, Updates | [number, string]>) {
  const calls: { key: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${url.replace(/^\/api/, '')}`;
    calls.push({ key, body: init?.body });
    const answer = answers[key];
    if (Array.isArray(answer)) return new Response(JSON.stringify({ detail: answer[1] }), { status: answer[0] });
    return new Response(JSON.stringify(answer ?? (key === 'GET /catalogue' ? { years: [2026], usual: 2026 } : [])));
  });
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe('new rules', () => {
  it('shows what changes for the own returns before anything counts, then switches on', async () => {
    const calls = serve({
      'GET /updates': state(),
      'POST /updates/check': state({ offer: OFFER }),
      'POST /updates/switch': state({ version: OFFER.version, notes: OFFER.notes, previous: '2026.12.22' }),
    });
    renderApp('/aktualisieren');
    await userEvent.click(await screen.findByRole('button', { name: u.check }));
    expect(await screen.findByRole('heading', { level: 1, name: u.offer })).toBeVisible();
    const own = screen.getByRole('region', { name: u.yours });
    expect(own).toHaveTextContent('Kim und Alex 2026');
    expect(within(own).getByText('211,50 € zurück', { exact: false })).toBeVisible();
    expect(calls.some((c) => c.key === 'POST /updates/switch')).toBe(false);
    await userEvent.click(screen.getByRole('button', { name: u.apply }));
    expect(await screen.findByRole('heading', { level: 1, name: u.applied })).toBeVisible();
    expect(calls.find((c) => c.key === 'POST /updates/switch')?.body).toBe('{"version":"2027.01.15"}');
    expect(screen.getByRole('button', { name: u.back('22.12.2026') })).toBeEnabled();
  });

  it('says when there is nothing new and when the results stay', async () => {
    serve({ 'GET /updates': state(), 'POST /updates/check': state({ checked_at: '2026-12-22T10:00:00+00:00' }) });
    renderApp('/aktualisieren');
    await userEvent.click(await screen.findByRole('button', { name: u.check }));
    expect(await screen.findByRole('heading', { level: 1, name: u.latest })).toBeVisible();
    expect(screen.getByText(u.checkedOn('22.12.2026'))).toBeVisible();
  });

  it('refuses a foreign file in plain words', async () => {
    serve({ 'GET /updates': state({ server: false }), 'POST /updates/file': [422, 'not_genuine'] });
    renderApp('/aktualisieren');
    await userEvent.upload(await screen.findByLabelText(u.file), new File(['x'], 'a.zip', { type: 'application/zip' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(u.errors.not_genuine as string);
    expect(screen.queryByRole('button', { name: u.check })).toBeNull();
  });
});
