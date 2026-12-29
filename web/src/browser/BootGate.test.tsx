import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import type { DeviceState } from './client';
import { b } from './texts';

const device = vi.hoisted(() => {
  const disclaimer = { version: 1, text: 'Ohne Gewähr', confirmed: false };
  vi.stubGlobal('__RUNTIME__', { info: {}, folder: 'python-0', files: { 'memory.bin.gz': 30_000_000 }, unpacked: {}, disclaimer });
  return { state: {} as unknown };
});
vi.mock('./client', () => ({ useDevice: () => device.state }));
const { BootGate } = await import('./BootGate');

const start: DeviceState = { progress: { step: 'load', part: 0 }, ready: false, problem: null, empty: false, revision: 'r1', early: false, backup: null, persistent: null };

function App() {
  const { data } = useQuery<{ text: string }>({ queryKey: ['disclaimer'], queryFn: () => new Promise(() => undefined), staleTime: Infinity });
  return <p>App {data?.text}</p>;
}

function open(state: Partial<DeviceState>, path = '/uebersicht') {
  device.state = { ...start, ...state };
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <BootGate>
          <App />
        </BootGate>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('BootGate', () => {
  it('shows the disclaimer of the build on a new device while the program loads', () => {
    open({ empty: true, revision: null }, '/start');
    expect(screen.getByText('App Ohne Gewähr')).toBeInTheDocument();
  });

  it('waits once it is confirmed, and says how much is loaded', () => {
    open({ empty: true, revision: null, early: true, progress: { step: 'load', part: 0.5, first: true } }, '/start');
    expect(screen.getByText('15 von 30 MB geladen')).toBeInTheDocument();
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '45');
  });

  it('waits until the answer is stored, also when the program is there', () => {
    open({ empty: true, revision: null, early: true, ready: true }, '/start');
    expect(screen.queryByText(/^App/)).toBeNull();
  });

  it('never shows the pages of kept data before the program is there', () => {
    open({});
    expect(screen.getByRole('heading', { name: b.loading.again })).toBeInTheDocument();
    expect(screen.getByText(b.loading.againText)).toBeInTheDocument();
    expect(screen.queryByText(/^App/)).toBeNull();
  });

  it('says so when the program cannot start on a new device', () => {
    open({ empty: true, revision: null, problem: 'download' }, '/start');
    expect(screen.getByRole('alert')).toHaveTextContent(b.problem.download[0]!);
  });
});
