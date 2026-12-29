import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { expect, test } from 'vitest';
import { ImportCase } from '../dashboard/CaseActions';
import { EditionContext, type Edition } from '../edition';
import { takeOver } from './handover';

const browser: Edition = { device: null, reminder: null, localHelp: null, onPhone: false };
const backup = () => new File(['opensteuer-backup\n{"format":1}\nxyz'], 'meine-steuer.opensteuer');

function show(edition: Edition | null) {
  render(
    <EditionContext.Provider value={edition}>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/uebersicht']}>
          <Routes>
            <Route path="/uebersicht" element={<ImportCase />} />
            <Route path="/geraet" element={<p>Gerät</p>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    </EditionContext.Provider>,
  );
  return userEvent.setup({ applyAccept: false });
}

test('a backup chosen on the overview goes to the page about the device, once', async () => {
  const user = show(browser);
  await user.upload(screen.getByLabelText('Gesicherte Datei laden'), backup());
  expect(await screen.findByText('Gerät')).toBeInTheDocument();
  expect(takeOver()?.name).toBe('meine-steuer.opensteuer');
  expect(takeOver()).toBeNull();
});

test('a program with a server says what the file is', async () => {
  const user = show(null);
  await user.upload(screen.getByLabelText('Gesicherte Datei laden'), backup());
  expect(await screen.findByRole('alert')).toHaveTextContent('Das ist eine Sicherung aus dem Browser.');
  expect(takeOver()).toBeNull();
});
