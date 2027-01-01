import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { mockApi, newServer, question, renderApp, catalogue, type Server } from '../test-utils';
import type { OfficialLine } from '../types';

const line = (over: Partial<OfficialLine>): OfficialLine => ({
  id: 'n:p1:5:110::0', line: '5', kz: '110', label: 'Bruttoarbeitslohn', person: null, value: '48.250 €', copy: '48250', edata: false, note: null, problem: null, ...over,
});

function serve(lines: OfficialLine[], form_done?: Record<string, string>): Server {
  const server = newServer();
  server.assessment.interview = { seen: ['f:about:p1'], ...(form_done ? { form_done } : {}) };
  server.forms = {
    year: 2026, available: true,
    forms: [{ id: 'n:p1', name: 'Anlage N', instance: 'Anna', lines }],
    sources: [{ title: 'Vordrucke', url: 'https://example.org/forms.pdf', read: '2026-12-22' }],
  };
  mockApi(server);
  return server;
}

const saves = (server: Server) => server.calls.filter((c) => c.method === 'PATCH');

afterEach(() => vi.unstubAllGlobals());

it('shows line, Kennzahl and value, names the forms and copies the text for the field', async () => {
  const user = userEvent.setup();
  serve([line({ edata: true })]);
  renderApp('/fall/1/formular');
  const needed = await screen.findByRole('navigation', { name: 'Diese brauchst du' });
  expect(within(needed).getByRole('link', { name: 'Anlage N, Anna' })).toBeInTheDocument();
  const row = screen.getByText('Bruttoarbeitslohn').closest('li') as HTMLElement;
  expect(row).toHaveTextContent('Zeile 5 · Kz 110');
  expect(row).toHaveTextContent('48.250 €');
  expect(row).toHaveTextContent('Nur vergleichen');
  await user.click(within(row).getByRole('button', { name: /kopieren/ }));
  expect(await navigator.clipboard.readText()).toBe('48250');
  expect(screen.getByText(/schickt nichts ans Finanzamt/)).toBeInTheDocument();
});

it('stores every tick with the case and keeps the rest of the interview state', async () => {
  const user = userEvent.setup();
  const server = serve([line({}), line({ id: 'n:p1:6', line: '6', kz: '140', label: 'Lohnsteuer', value: '1,20 €', copy: '1,20' })]);
  renderApp('/fall/1/formular');
  await user.click(await screen.findByRole('button', { name: /Bruttoarbeitslohn: eingetragen/ }));
  await user.click(screen.getByRole('button', { name: /Lohnsteuer: eingetragen/ }));
  expect(screen.getByText('2 von 2 eingetragen')).toBeInTheDocument();
  await waitFor(() => expect(server.assessment.interview).toEqual({ seen: ['f:about:p1'], form_done: { 'n:p1:5:110::0': '48250', 'n:p1:6': '1,20' } }));
  await user.click(screen.getByRole('button', { name: /Lohnsteuer: eingetragen/ }));
  await waitFor(() => expect(saves(server).at(-1)?.body).toEqual({ interview: { seen: ['f:about:p1'], form_done: { 'n:p1:5:110::0': '48250' } } }));
});

it('takes the tick back when the value has changed since', async () => {
  serve([line({})], { 'n:p1:5:110::0': '48000' });
  renderApp('/fall/1/formular');
  expect(await screen.findByRole('button', { name: /eingetragen$/ })).toHaveAttribute('aria-pressed', 'false');
  expect(screen.getByText('Der Wert hat sich geändert, seit du ihn eingetragen hast.')).toBeInTheDocument();
  expect(screen.getByText('0 von 1 eingetragen')).toBeInTheDocument();
});

it('says so when a tick could not be stored', async () => {
  const user = userEvent.setup();
  const server = serve([line({})]);
  server.failWith['PATCH /assessments/1'] = { status: 500 };
  renderApp('/fall/1/formular');
  await user.click(await screen.findByRole('button', { name: /eingetragen$/ }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Der Haken wurde nicht gespeichert.');
  await waitFor(() => expect(screen.getByRole('button', { name: /eingetragen$/ })).toHaveAttribute('aria-pressed', 'false'));
});

it('says what is missing instead of a value and offers nothing to copy', async () => {
  serve([
    line({}),
    line({ id: 'a', line: '6', label: 'Lohnsteuer', value: null, copy: null, problem: { kind: 'missing', text: 'Wie hoch war die Lohnsteuer?' } }),
    line({ id: 'b', line: null, kz: null, label: 'Reisekosten', value: null, copy: null, problem: { kind: 'refused', text: 'Einzelne Wertpapiere' } }),
  ]);
  renderApp('/fall/1/formular');
  expect(await screen.findByText('Dafür fehlt noch eine Angabe: Wie hoch war die Lohnsteuer?')).toBeInTheDocument();
  expect(screen.getByText('Diesen Wert kann opensteuer nicht ermitteln: Einzelne Wertpapiere')).toBeInTheDocument();
  expect(screen.getByText('Ohne Zeilennummer')).toBeInTheDocument();
  expect(screen.getAllByRole('button', { name: /eingetragen$/ })).toHaveLength(1);
});

it('shows the lines of the published forms and the other answers without numbers', async () => {
  const server = serve([line({ id: 'cash:a:29:100::0', line: '29', kz: '100', label: 'Waren und Material' })]);
  server.forms = { ...server.forms!, available: false, forms: [{ ...server.forms!.forms[0]!, name: 'Anlage EÜR' }] };
  const bonus = question('tp.{taxpayer}.bonus', 'work');
  server.catalogue = { ...catalogue, questions: [{ ...bonus, text: { ...bonus.text!, form: 'Anlage N, Bonus' } }] };
  server.facts = { 'tp.p1.bonus': '100.00' };
  renderApp('/fall/1/formular');
  expect(await screen.findByText('Für 2026 gibt es amtlich erst einen Teil der Formulare. Nur bei denen stehen hier Zeilennummern.')).toBeInTheDocument();
  expect(screen.getByText('Zeile 29 · Kz 100')).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Anlage N' })).toBeInTheDocument();
  // The list of all forms to fill in comes with the last form.
  expect(screen.queryByRole('navigation', { name: 'Diese brauchst du' })).toBeNull();
});

it('groups the answers without numbers for a year whose forms are not published', async () => {
  const server = newServer();
  const bonus = question('tp.{taxpayer}.bonus', 'work');
  server.catalogue = { ...catalogue, questions: [{ ...bonus, text: { ...bonus.text!, form: 'Anlage N, Bonus' } }] };
  server.facts = { 'tp.p1.bonus': '100.00' };
  mockApi(server);
  renderApp('/fall/1/formular');
  expect(await screen.findByText('Die amtlichen Formulare für 2026 gibt es noch nicht, deshalb stehen hier keine Zeilennummern.')).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Anlage N' })).toBeInTheDocument();
  expect(screen.queryByText(/^Zeile/)).toBeNull();
});

it('calls only the line copied last copied', async () => {
  const user = userEvent.setup();
  serve([line({}), line({ id: 'n:p1:6', line: '6', kz: '140', label: 'Lohnsteuer', value: '1,20 €', copy: '1,20' })]);
  renderApp('/fall/1/formular');
  const [first, second] = (await screen.findAllByRole('button', { name: /kopieren/ })) as [HTMLElement, HTMLElement];
  await user.click(first);
  await waitFor(() => expect(first).toHaveTextContent('Kopiert'));
  await user.click(second);
  await waitFor(() => expect(second).toHaveTextContent('Kopiert'));
  expect(first).not.toHaveTextContent('Kopiert');
});
