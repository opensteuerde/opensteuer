import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { expect, test, vi } from 'vitest';
import { DevicePage } from './DevicePage';
import type { Host } from './host';

vi.mock('./client', () => ({
  useDevice: () => ({ revision: null, backup: null, persistent: true }),
  backedUp: vi.fn(),
  eraseDevice: vi.fn(),
  restoreBackup: vi.fn(),
  takeBackup: vi.fn(),
}));
const host = vi.hoisted(() => ({ hostOf: vi.fn() }));
vi.mock('./host', async (original) => ({ ...(await original()), ...host }));
vi.mock('../dashboard/useCases', () => ({ useCases: () => ({ data: [] }) }));

const show = async (found: Host) => {
  host.hostOf.mockResolvedValue(found);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <DevicePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await waitFor(() => expect(host.hostOf).toHaveBeenCalled());
  await new Promise((done) => setTimeout(done, 20));
};
const link = (name: string) => screen.queryByRole('link', { name });

test('offers a passkey where the host has a page for it', async () => {
  await show({ passkey: '/passkey' });
  expect(link('Passkey einrichten')).toHaveAttribute('href', '/passkey');
  expect(link('Anmelden')).toBeNull();
});

test('offers the login to invited people while nobody is signed in', async () => {
  await show({ signIn: '/oauth2/start' });
  expect(link('Anmelden')).toHaveAttribute('href', '/oauth2/start?rd=%2F');
  expect(link('Passkey einrichten')).toBeNull();
});

test('says nothing of a login where there is none', async () => {
  await show({});
  expect(link('Anmelden') ?? link('Passkey einrichten')).toBeNull();
});
