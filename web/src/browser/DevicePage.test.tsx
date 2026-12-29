import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, test, vi } from 'vitest';
import { DevicePage } from './DevicePage';

vi.mock('./client', () => ({
  useDevice: () => ({ revision: null, backup: null, persistent: true }),
  backedUp: vi.fn(),
  eraseDevice: vi.fn(),
  restoreBackup: vi.fn(),
  takeBackup: vi.fn(),
}));
vi.mock('../dashboard/useCases', () => ({ useCases: () => ({ data: [] }) }));

const show = (host: string) => {
  const ask = vi.fn(async () => new Response(host));
  vi.stubGlobal('fetch', ask);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <DevicePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return ask;
};
const link = () => screen.queryByRole('link', { name: 'Passkey einrichten' });

afterEach(() => vi.unstubAllGlobals());

test('offers a passkey where the host has a page for it', async () => {
  show('{"passkey":"/passkey"}');
  await waitFor(() => expect(link()).toHaveAttribute('href', '/passkey'));
});

test.each(['{}', '<!doctype html>', '{"passkey":"//elsewhere.example"}'])('offers no passkey for %s', async (host) => {
  const ask = show(host);
  await waitFor(() => expect(ask).toHaveBeenCalled());
  await new Promise((done) => setTimeout(done, 20));
  expect(link()).toBeNull();
});
