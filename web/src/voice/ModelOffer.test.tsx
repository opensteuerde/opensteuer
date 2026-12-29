import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { ModelOffer } from './ModelOffer';
import { v } from './texts';

function open(status: object) {
  const fetched = vi.fn(async () => Response.json(status));
  vi.stubGlobal('fetch', fetched);
  const shown = render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <ModelOffer onLeave={() => undefined} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  return { ...shown, fetched };
}

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

it('offers a model once, with the way to the settings', async () => {
  const first = open({ configured: false, editable: true });
  expect(await screen.findByRole('link', { name: v.model.setUp })).toHaveAttribute('href', '/assistent');
  first.unmount();
  const second = open({ configured: false, editable: true });
  expect(second.fetched).not.toHaveBeenCalled();
  expect(second.container).toBeEmptyDOMElement();
});

it.each([{ configured: true, editable: true }, { configured: false, editable: false }])('says nothing for %o', async (status) => {
  const { container, fetched } = open(status);
  await waitFor(() => expect(fetched).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});
