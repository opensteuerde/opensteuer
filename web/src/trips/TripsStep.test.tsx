import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeAll, expect, it, vi } from 'vitest';
import type { Case, FieldsStep } from '../plan';
import { assessment, catalogue } from '../test-utils';
import type { ShownTrip, TripIn, TripsView } from './api';
import { TripsStep } from './TripsStep';

beforeAll(() => {
  // jsdom has no modal dialogs.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
});
afterEach(() => vi.unstubAllGlobals());

const step: FieldsStep = { kind: 'fields', id: 'f:travel:s1', group: 'job', screen: 'travel', title: 'Dienstreisen', about: null, intro: null, owner: 'p1', unit: 's1', questions: [], lists: [] } as unknown as FieldsStep;
const show = (trip: TripIn, id: string): ShownTrip => ({ trip: { ...trip, id }, stayed: true, days: [], food: '56', car: '0', amount: '56' });

/** Keeps the trips like the server; `answers` replaces what a path says. */
function server(start: Partial<TripsView>, refuse: Record<string, string> = {}) {
  let view: TripsView = { way: null, employed: true, company_car: null, trips: [], total: '0', long_stays: [], from_january: [], typed: false, ...start };
  const calls: { method: string; path: string; body: Record<string, unknown> }[] = [];
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET';
    const body = init.body ? (JSON.parse(init.body as string) as Record<string, unknown>) : {};
    calls.push({ method, path, body });
    const json = (status: number, content: unknown) => new Response(JSON.stringify(content), { status });
    const code = refuse[`${method} ${path}`];
    if (code && body.replace !== true) return json(409, { detail: code });
    if (path.endsWith('/preview')) return json(200, show(body.trip as TripIn, 'ffffffffffff'));
    if (path.endsWith('/way')) view = { ...view, way: body.way as TripsView['way'] };
    if (path.endsWith('/company-car')) view = { ...view, company_car: body.company_car as boolean };
    if (method === 'POST' && path.endsWith('/s1')) view = { ...view, trips: [...view.trips, ...(body.trips as TripIn[]).map((t, i) => show(t, `${view.trips.length + i}`.padStart(12, '0')))] };
    if (method === 'DELETE') view = { ...view, trips: view.trips.filter((t) => !path.endsWith(t.trip.id)) };
    view.total = String(view.trips.length * 56);
    return json(200, method === 'GET' ? view : { view, facts: [] });
  });
  return calls;
}

function Page({ client, values }: { client: QueryClient; values: Case['values'] }) {
  const stored = client.getQueryData<Case['assessment']>(['assessment', 1]) ?? assessment;
  const c: Case = { catalogue, assessment: stored, values, result: undefined };
  return <TripsStep case={c} step={step} id={1} back="/" onDone={() => {}} totals={({ toTrips }) => <button onClick={() => void toTrips()}>Zahlen fürs Jahr</button>} />;
}

function open(way?: 'trips' | 'totals', values: Case['values'] = {}) {
  const client = new QueryClient();
  client.setQueryData(['assessment', 1], { ...assessment, year: 2025, entities: [...assessment.entities, { id: 's1', kind: 'source', label: 'Firma', taxpayer_id: 'p1', source_kind: 'employment' }], ...(way ? { trips: { s1: way } } : {}) });
  const page = () => (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <Page client={client} values={values} />
      </MemoryRouter>
    </QueryClientProvider>
  );
  const { rerender } = render(page());
  client.getQueryCache().subscribe((event) => {
    if (event.type === 'updated' && event.query.queryKey[0] === 'assessment') queueMicrotask(() => rerender(page()));
  });
  return userEvent.setup();
}

const press = (user: ReturnType<typeof userEvent.setup>, name: string | RegExp) => user.click(screen.getByRole('button', { name }));

const day = (name: RegExp) => screen.getByRole('button', { name });

it('takes a trip with two taps in the calendar and a place, without asking for times', async () => {
  const calls = server({});
  const user = open();
  await press(user, /Tage antippen/);
  await screen.findByRole('heading', { name: 'Wann warst du unterwegs?' });
  await press(user, 'Monat vor');
  await user.click(day(/^Dienstag, 4\. Februar/));
  expect(screen.getByRole('group', { name: 'Mit Fahrt länger als 8 Stunden weg?' })).toBeInTheDocument();
  await user.click(day(/^Donnerstag, 6\. Februar/));
  // With a night away nobody has to know the hours.
  expect(screen.queryByRole('group', { name: 'Mit Fahrt länger als 8 Stunden weg?' })).toBeNull();
  expect(screen.getByText('4. bis 6. Feb.: 3 Tage, 2 Nächte')).toBeInTheDocument();
  await press(user, 'Weiter');
  await user.type(await screen.findByLabelText('Wo warst du?'), 'Kassel');
  await press(user, 'Weiter');
  await screen.findByRole('heading', { name: 'Trifft etwas davon zu?' });
  await press(user, 'Speichern');
  await screen.findByRole('heading', { name: 'Deine Reisen' });
  const sent = calls.find((x) => x.method === 'POST' && x.path.endsWith('/trips/s1'))?.body.trips as TripIn[];
  expect(sent).toMatchObject([{ place: 'Kassel', start: '2025-02-04T07:00', end: '2025-02-06T18:00', hours: 'long', night: null }]);
});

it('asks for one day whether it was a long one, and makes a trip of every single day', async () => {
  const calls = server({ way: 'trips', company_car: false });
  const user = open('trips');
  await user.click(await screen.findByRole('button', { name: 'Einzelne Tage' }));
  await user.click(day(/^Dienstag, 14\. Januar/));
  await user.click(day(/^Dienstag, 7\. Januar/));
  await press(user, 'Weiter');
  expect(await screen.findByText('Bitte tipp Ja oder Nein an.')).toBeInTheDocument();
  await press(user, 'Ja');
  await press(user, 'Weiter');
  await user.type(await screen.findByLabelText('Wo warst du?'), 'Ulm');
  await press(user, 'Weiter');
  await press(user, /^Hotel bezahlt/);
  await press(user, /^Hotel bezahlt/);
  await press(user, 'Speichern');
  await screen.findByText('2 Tage gespeichert: 112,00 €.');
  const sent = calls.find((x) => x.method === 'POST' && x.path.endsWith('/trips/s1'))?.body.trips as TripIn[];
  expect(sent.map((x) => [x.start, x.end, x.hours, x.hotel])).toEqual([
    ['2025-01-07T07:00', '2025-01-07T18:00', 'long', '0'],
    ['2025-01-14T07:00', '2025-01-14T18:00', 'long', '0'],
  ]);
});

it('asks about the company car only when the own car is chosen, and starts the next trip', async () => {
  const calls = server({ way: 'trips' });
  const user = open('trips');
  await user.click(await screen.findByRole('button', { name: /^Dienstag, 7\. Januar/ }));
  await press(user, 'Ja');
  await press(user, 'Weiter');
  await user.type(await screen.findByLabelText('Wo warst du?'), 'Ulm');
  await press(user, 'Weiter');
  expect(screen.queryByText(/Firmenwagen/)).toBeNull();
  await press(user, /^Mit dem eigenen Auto/);
  await press(user, 'Speichern');
  // A tile without its number is asked about, never taken for nothing.
  expect(await screen.findByText(/Bitte ganze Kilometer/)).toBeInTheDocument();
  await user.type(screen.getByLabelText('Kilometer mit dem eigenen Auto'), '240');
  await user.click(within(screen.getByRole('group', { name: 'Hattest du auch einen Firmenwagen?' })).getByRole('button', { name: 'Ja' }));
  expect(await screen.findByText(/zählen dann meistens nicht/)).toBeInTheDocument();
  expect(calls.find((x) => x.path.endsWith('/company-car'))?.body).toEqual({ company_car: true });
  await press(user, 'Speichern und noch eine');
  await screen.findByRole('heading', { name: 'Wann warst du unterwegs?' });
  await waitFor(() => expect(screen.getByText('Gespeichert: 56,00 €.')).toBeInTheDocument());
});

it('repeats a trip with the days alone', async () => {
  const trip: TripIn = { place: 'Kassel', purpose: '', start: '2025-03-04T07:00', end: '2025-03-04T18:00', hours: 'long', night: null, countries: [], meals: {}, km: 80, car_needed: false, tickets: '0', hotel: '0', refund: '0' };
  const calls = server({ way: 'trips', company_car: false, trips: [show(trip, 'aaaaaaaaaaaa')] });
  const user = open('trips');
  await user.click(await screen.findByRole('button', { name: 'Kassel noch einmal, an einem anderen Tag' }));
  await press(user, 'Einzelne Tage');
  await user.click(day(/^Dienstag, 11\. März/));
  await user.click(day(/^Dienstag, 18\. März/));
  await press(user, 'Speichern');
  await screen.findByRole('heading', { name: 'Deine Reisen' });
  expect((calls.find((x) => x.method === 'POST' && x.path.endsWith('/trips/s1'))?.body.trips as TripIn[]).map((x) => [x.start.slice(0, 10), x.km])).toEqual([['2025-03-11', 80], ['2025-03-18', 80]]);
});

it('deletes a trip and brings it back', async () => {
  const trip: TripIn = { place: 'Kassel', purpose: '', start: '2025-03-04T07:00', end: '2025-03-04T18:00', night: null, countries: [], meals: {}, km: 0, car_needed: false, tickets: '0', hotel: '0', refund: '0' };
  server({ way: 'trips', company_car: false, trips: [show(trip, 'aaaaaaaaaaaa')] });
  const user = open('trips');
  await user.click(await screen.findByRole('button', { name: 'Kassel, 4. März löschen' }));
  await screen.findByText(/Kassel ist gelöscht/);
  await press(user, 'Rückgängig');
  await screen.findByRole('button', { name: /^4\. März.*Kassel.*ändern$/ });
});

it('asks before the trips replace numbers that were typed in', async () => {
  const calls = server({}, { 'PUT /api/assessments/1/trips/s1/way': 'existing_needed' });
  const user = open(undefined, { 'src.s1.travel_days_full': '3' });
  await press(user, 'Zahlen fürs Jahr');
  await screen.findByText('Deine Zahlen durch die Reisen ersetzen?');
  expect(calls.map((x) => x.body)).toEqual([{ way: 'trips', replace: false }]);
  await press(user, 'Ersetzen');
  await waitFor(() => expect(calls.some((x) => x.body.replace === true)).toBe(true));
  await screen.findByRole('heading', { name: 'Wann warst du unterwegs?' });
});

it('asks a business neither about a car nor about paid meals', async () => {
  server({ way: 'trips', employed: false });
  const user = open('trips');
  await user.click(await screen.findByRole('button', { name: /^Dienstag, 7\. Januar/ }));
  await press(user, 'Ja');
  await press(user, 'Weiter');
  await user.type(await screen.findByLabelText('Wo warst du?'), 'Kassel');
  await press(user, 'Weiter');
  await screen.findByRole('button', { name: /^Hotel bezahlt/ });
  expect(screen.queryByText(/Arbeitgeber/)).toBeNull();
  expect(screen.queryByText(/eigenen Auto/)).toBeNull();
});

it('takes a whole trip from one sentence and only asks for what was not said', async () => {
  const calls = server({ company_car: false });
  const user = open();
  await press(user, /Tage antippen/);
  const sentence = await screen.findByLabelText('In einem Satz');
  await user.type(sentence, 'Vom 12. bis 14. März zur Messe in Kassel, 240 km, Hotel 180 Euro');
  // Going on takes the sentence first and shows what it filled in.
  await press(user, 'Weiter');
  expect(screen.getByText('Eingetragen: 12. bis 14. März, Kassel, Messe, 240 km, Hotel 180 €')).toBeInTheDocument();
  expect(screen.getByText('12. bis 14. März: 3 Tage, 2 Nächte')).toBeInTheDocument();
  await press(user, 'Weiter');
  expect(await screen.findByLabelText('Wo warst du?')).toHaveValue('Kassel');
  await press(user, 'Weiter');
  await screen.findByRole('heading', { name: 'Trifft etwas davon zu?' });
  await press(user, 'Speichern');
  await screen.findByRole('heading', { name: 'Deine Reisen' });
  const sent = calls.find((x) => x.method === 'POST' && x.path.endsWith('/trips/s1'))?.body.trips as TripIn[];
  expect(sent).toMatchObject([{ place: 'Kassel', purpose: 'Messe', start: '2025-03-12T07:00', end: '2025-03-14T18:00', hours: 'long', km: 240, hotel: '180' }]);
});

it('says so when a sentence holds no trip', async () => {
  server({});
  const user = open();
  await press(user, /Tage antippen/);
  await user.type(await screen.findByLabelText('In einem Satz'), 'Das war schön{Enter}');
  expect(screen.getByText('Das haben wir nicht verstanden. Tipp die Tage unten an.')).toBeInTheDocument();
});
