import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api';
import { AccessGate } from './AccessGate';
import { a } from './texts';

function serve(state: string, answers: Record<string, [number, unknown]> = {}) {
  const now = { state };
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${url}`;
    if (key === 'GET /api/access') return new Response(JSON.stringify({ state: now.state }));
    const [status, body] = answers[key] ?? [200, {}];
    if (status < 300 && key.startsWith('POST')) now.state = 'in';
    return new Response(JSON.stringify(body), { status });
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <AccessGate>
        <p>Drinnen</p>
      </AccessGate>
    </QueryClientProvider>,
  );
  return now;
}

afterEach(() => vi.unstubAllGlobals());

describe('the door', () => {
  it('is not there on the own computer', async () => {
    serve('open');
    expect(await screen.findByText('Drinnen')).toBeVisible();
  });

  it('takes the first password only when it is long enough', async () => {
    serve('setup');
    const input = await screen.findByLabelText(a.password);
    await userEvent.type(input, 'kurz{Enter}');
    expect(screen.getByRole('alert')).toHaveTextContent(a.tooShort(10));
    expect(input).toHaveFocus();
    await userEvent.type(input, ' und jetzt lang genug{Enter}');
    expect(await screen.findByText('Drinnen')).toBeVisible();
  });

  it('says that the password is wrong', async () => {
    serve('login', { 'POST /api/access/login': [403, { detail: 'wrong_password' }] });
    await userEvent.type(await screen.findByLabelText(a.password), 'falsch{Enter}');
    expect(await screen.findByRole('alert')).toHaveTextContent(a.errors.wrong_password as string);
    expect(screen.queryByText('Drinnen')).toBeNull();
  });

  it('comes back when the session ends', async () => {
    const now = serve('in', { 'GET /api/catalogue': [401, { detail: 'login_required' }] });
    await screen.findByText('Drinnen');
    now.state = 'login';
    await expect(api.years()).rejects.toThrow('login_required');
    expect(await screen.findByRole('heading', { name: a.loginTitle })).toBeVisible();
  });
});
