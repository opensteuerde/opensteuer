import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { EditionContext, type Edition } from '../edition';
import type { CalendarDay, CalendarFound } from '../types';
import { CalendarHelper } from './CalendarHelper';

beforeAll(() => {
  // jsdom has no modal dialogs.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
});
afterEach(() => vi.unstubAllGlobals());

const day = (date: string, kind: CalendarDay['kind'], series: number, more: Partial<CalendarDay> = {}): CalendarDay => ({ date, kind, otherwise: null, series, site: series, long: false, runs_on: false, ...more });
/** One day with a customer, two days whose entries say nothing. 2025 has 261 weekdays, and no holiday is given here. */
const calendar: CalendarFound = {
  unread: 1,
  series: [
    { title: 'Kunde A', place: 'Beispielweg 1, 12345 Musterstadt' },
    { title: 'Rätsel', place: '' },
  ],
  days: [day('2025-03-04', 'trip', 0, { long: true }), day('2025-03-05', null, 1), day('2025-03-12', null, 1)],
  holidays: [],
};

type Answer = { status?: number; body: unknown };
function server(answers: Record<string, Answer>) {
  const sent: { path: string; body: Record<string, unknown> }[] = [];
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
    sent.push({ path, body: JSON.parse(init.body as string) as Record<string, unknown> });
    const { status = 200, body } = answers[path] as Answer;
    return new Response(JSON.stringify(body), { status });
  });
  return sent;
}

async function open(props: Partial<Parameters<typeof CalendarHelper>[0]> & { edition?: Edition } = {}) {
  const onAccept = vi.fn(async () => true);
  const { edition = null, ...rest } = props;
  render(<EditionContext value={edition}><CalendarHelper year={2025} states={[{ value: 'BW', label: 'Baden-Württemberg' }]} state="BW" home="Zuhause 2, 12345 Musterstadt" work="" business={false} distanceOffered disabled={false} known={() => false} onAccept={onAccept} {...rest} /></EditionContext>);
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: 'Tage aus deinem Kalender holen' }));
  const upload = () => user.upload(screen.getByLabelText('Kalenderdatei wählen'), new File(['BEGIN:VCALENDAR'], 'geheim.ics', { type: 'text/calendar' }));
  const press = (name: string) => user.click(screen.getByRole('button', { name }));
  return { user, onAccept, upload, press };
}

describe('CalendarHelper', () => {
  it('takes the calendars of the device only after a tap, and only the chosen ones', async () => {
    const sent = server({ '/api/documents/calendar': { body: calendar } });
    const list = vi.fn(async () => [{ id: 'a', name: 'Arbeit', account: 'iCloud' }, { id: 'b', name: 'Familie', account: 'iCloud' }]);
    const events = vi.fn(async () => btoa('BEGIN:VCALENDAR'));
    const { user, press } = await open({ edition: { device: null, reminder: null, localHelp: null, onPhone: false, calendars: { list, events } } });
    expect(list).not.toHaveBeenCalled();
    expect(screen.getByLabelText('Kalenderdatei wählen')).toBeInTheDocument();
    await press('Kalender auf diesem Gerät nehmen');
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Welche Kalender sollen wir lesen?' })).toHaveFocus());
    await press('Termine lesen');
    expect(screen.getByRole('alert')).toHaveTextContent('Bitte wähl mindestens einen Kalender.');
    expect(events).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: /^Arbeit/ }));
    await press('Termine lesen');
    // From here on it is the way of a file.
    expect(await screen.findByRole('heading', { name: 'Wo arbeitest du an einem normalen Tag?' })).toBeInTheDocument();
    expect(events).toHaveBeenCalledWith(2025, ['a']);
    expect(sent).toEqual([{ path: '/api/documents/calendar', body: { year: 2025, state: 'BW', home: 'Zuhause 2, 12345 Musterstadt', work: '', file: btoa('BEGIN:VCALENDAR') } }]);
  });

  it('leaves the way with a file when the device gives nothing', async () => {
    const list = vi.fn().mockRejectedValueOnce(new Error('denied')).mockResolvedValue([]);
    const { press } = await open({ edition: { device: null, reminder: null, localHelp: null, onPhone: false, calendars: { list, events: vi.fn() } } });
    await press('Kalender auf diesem Gerät nehmen');
    expect(await screen.findByRole('alert')).toHaveTextContent('Kein Zugriff auf deine Kalender.');
    await press('Kalender auf diesem Gerät nehmen');
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Auf diesem Gerät ist kein Kalender eingerichtet.'));
    expect(screen.getByLabelText('Kalenderdatei wählen')).toBeEnabled();
  });

  it('asks what is open, sends a place only after a tap and stores only the confirmed numbers', async () => {
    const near = { km: 12, state: 'BW', home: { places: ['x'], chosen: 0 }, work: { places: ['y'], chosen: 0 } };
    const sent = server({ '/api/documents/calendar': { body: calendar }, '/api/commute/distance': { body: near } });
    const { user, onAccept, upload, press } = await open();
    await upload();
    const first = await screen.findByRole('heading', { name: 'Wo arbeitest du an einem normalen Tag?' });
    // The focus moves in an effect, a moment after the heading is there.
    await waitFor(() => expect(first).toHaveFocus());
    // The name of the file stays here.
    expect(sent[0]?.body).toEqual({ year: 2025, state: 'BW', home: 'Zuhause 2, 12345 Musterstadt', work: '', file: btoa('BEGIN:VCALENDAR') });
    await press('Im Betrieb');
    await press('Weiter');

    await press('Weiter');
    expect(screen.getByRole('alert')).toHaveTextContent('Bitte beantworte noch einen Eintrag.');
    await user.selectOptions(screen.getByLabelText('Rätsel'), 'Zu Hause');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    // One of the two days was different.
    await user.selectOptions(screen.getByLabelText('Rätsel, Mi., 12. März'), 'Krank');
    expect(screen.getByLabelText('Rätsel')).toHaveDisplayValue('Verschieden');
    await press('Weiter');
    await press('Weiter');
    expect(screen.getByRole('heading', { name: 'Wie lange warst du weg?' })).toBeInTheDocument();
    expect(screen.getByLabelText('Kunde A')).toHaveDisplayValue('Über 8 Stunden weg');
    await press('Weiter');
    await press('Nein');
    await press('Weiter');

    await press('Ja');
    expect(sent).toHaveLength(1);
    expect(screen.getByText(/Orte ohne Kilometer an zwei Kartendienste/)).toBeInTheDocument();
    await press('Diesen Weg ausrechnen lassen');
    await waitFor(() => expect(screen.getByLabelText('Kilometer für einen Weg: Kunde A')).toHaveValue('12'));
    expect(sent[1]).toEqual({ path: '/api/commute/distance', body: { home: 'Zuhause 2, 12345 Musterstadt', work: 'Beispielweg 1, 12345 Musterstadt' } });
    await press('Weiter');

    expect(screen.getByText('1 Eintrag war nicht lesbar und fehlt hier.')).toBeInTheDocument();
    expect(onAccept).not.toHaveBeenCalled();
    await press('Übernehmen');
    // 261 weekdays less 3 with an entry = 258; the way of 12 km there and back = 24.
    expect(onAccept).toHaveBeenCalledWith({ commuting_days: '258', home_office_days: '1', business_travel: true, travel_abroad: false, travel_days_full: '0', travel_days_partial: '1', travel_car_km: '24' });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByText(/^Übernommen\./)).toBeInTheDocument();
  });

  it('changes a title in all months at once', async () => {
    const days = [day('2025-03-04', 'home', 1), day('2025-04-01', 'home', 1)];
    server({ '/api/documents/calendar': { body: { ...calendar, days } } });
    const { user, upload, press } = await open();
    await upload();
    await screen.findByRole('heading', { name: 'Wo arbeitest du an einem normalen Tag?' });
    await press('Im Betrieb');
    await press('Weiter');
    const month = (name: string) => screen.getByText(name).closest('details') as HTMLElement;
    // March 2025 has 21 weekdays, April 22.
    expect(month('März')).toHaveTextContent('20 Betrieb · 1 zu Hause');
    await user.selectOptions(within(month('März')).getByLabelText('Rätsel'), 'Urlaub oder frei');
    expect(month('März')).toHaveTextContent('20 Betrieb · 1 Urlaub');
    expect(month('April')).toHaveTextContent('21 Betrieb · 1 Urlaub');
  });

  it('leaves the way to work and the car of a business to their own questions', async () => {
    server({ '/api/documents/calendar': { body: { ...calendar, days: calendar.days.slice(0, 1) } } });
    const { onAccept, upload, press } = await open({ business: true });
    await upload();
    await screen.findByRole('heading', { name: 'Wo arbeitest du an einem normalen Tag?' });
    await press('Im Betrieb');
    for (let i = 0; i < 3; i += 1) await press('Weiter');
    await press('Nein');
    await press('Weiter');
    expect(screen.getByText(/Zum Betrieb gefahren: 260 Tage/)).toBeInTheDocument();
    await press('Übernehmen');
    expect(onAccept).toHaveBeenCalledWith({ business_travel: true, travel_abroad: false, travel_days_full: '0', travel_days_partial: '1' });
  });

  it('needs the state, and says what is wrong with a file', async () => {
    const sent = server({ '/api/documents/calendar': { status: 422, body: { detail: 'empty_year' } } });
    const { user, upload } = await open({ state: '' });
    await upload();
    expect(screen.getByRole('alert')).toHaveTextContent('Bundesland');
    expect(sent).toEqual([]);
    await user.selectOptions(screen.getByLabelText('In welchem Bundesland arbeitest du?'), 'BW');
    await upload();
    expect(await screen.findByRole('alert')).toHaveTextContent('Zu diesem Jahr steht nichts in der Datei.');
  });
});
