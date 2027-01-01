import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { beforeEach, describe, expect, it } from 'vitest';
import { IntroGate } from './IntroGate';
import { IntroPage } from './IntroPage';
import { INTRO_PATH, introSeen } from './seen';

beforeEach(() => localStorage.clear());

function open(path: string, cases: unknown[], source = '') {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
  client.setQueryData(['cases'], cases);
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <IntroGate>
          <Routes>
            <Route path={INTRO_PATH} element={<IntroPage source={source} />} />
            <Route path="*" element={<p>the page behind</p>} />
          </Routes>
        </IntroGate>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('introduction', () => {
  it('comes before the first question, and not again after it was skipped', async () => {
    open('/start', []);
    expect(screen.getByRole('heading', { name: 'Deine Steuer, Frage für Frage' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Überspringen' }));
    expect(screen.getByText('the page behind')).toBeInTheDocument();
    expect(introSeen()).toBe(true);
  });

  it('leaves somebody with a case alone', () => {
    open('/uebersicht', [{ id: 1 }]);
    expect(screen.getByText('the page behind')).toBeInTheDocument();
  });

  it('walks with the buttons to the end', async () => {
    open(INTRO_PATH, []);
    for (let i = 0; i < 4; i++) await userEvent.click(screen.getByRole('button', { name: 'Weiter' }));
    await userEvent.click(screen.getByRole('button', { name: 'Los geht’s' }));
    expect(screen.getByText('the page behind')).toBeInTheDocument();
  });

  it('calls the source open only where it is', () => {
    open(INTRO_PATH, [], 'https://example.org/source');
    expect(screen.getByText(/Der Quellcode ist offen/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'example.org/source' })).toHaveAttribute('href', 'https://example.org/source');
  });
});
