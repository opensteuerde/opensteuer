import { describe, expect, it } from 'vitest';
import type { CalendarDay } from '../types';
import type { ShownTrip, TripIn } from './api';
import { foundIn, lacks, tripsFrom } from './fromCalendar';
import { asksNight, datesOf, draftOf, emptyDraft, inWords, partsOf, read, showRange, toggleEvery, withStart } from './trip';

const plain = (text: string) => text.replaceAll('\u00a0', ' ');
const kassel = { ...emptyDraft(), place: ' Kassel ', from: '2025-03-04', to: '2025-03-06', hours: 'exact' as const };
const trip: TripIn = { place: 'Kassel', purpose: '', start: '2025-03-04T07:00', end: '2025-03-06T18:00', hours: 'exact', night: null, countries: [], meals: {}, km: 0, car_needed: false, tickets: '0', hotel: '0', refund: '0' };
const shown = (over: Partial<ShownTrip>): ShownTrip => ({ trip: { ...trip, id: 'aaaaaaaaaaaa' }, stayed: true, days: [], food: '0', car: '0', amount: '0', ...over });

describe('the form of a trip', () => {
  it('reads a trip with the usual times and nothing paid', () => {
    expect(read(kassel)).toEqual({ trip, errors: {} });
  });

  it('names every field that is missing or wrong', () => {
    const { trip: none, errors } = read({ ...emptyDraft(), tickets: 'viel', km: '12,5' });
    expect(none).toBeNull();
    expect(Object.keys(errors).sort()).toEqual(['end', 'km', 'place', 'start', 'tickets']);
    expect(read({ ...kassel, to: '2025-03-04', toTime: '06:00' }).errors.end).toMatch(/bevor du losgefahren bist/);
  });

  it('needs no times: a night away is enough, a single day is asked about', () => {
    const days = { ...kassel, hours: null };
    expect(read(days).trip).toMatchObject({ start: '2025-03-04T07:00', end: '2025-03-06T18:00', hours: 'long' });
    expect(read({ ...days, to: '2025-03-04' }).errors.hours).toBeDefined();
    expect(read({ ...days, to: '2025-03-04', hours: 'short' }).trip).toMatchObject({ hours: 'short' });
  });

  it('does not send a trip in the year that is still being typed', () => {
    expect(read({ ...kassel, from: '0202-03-04' }).errors.start).toBeDefined();
  });

  it('moves the return along with the departure and keeps the length of a copy', () => {
    expect(withStart(kassel, '2025-05-12').to).toBe('2025-05-14');
    expect(withStart({ ...kassel, from: '', to: '' }, '2025-05-12', 2).to).toBe('2025-05-14');
  });

  it('asks about the night only for two days below 24 hours', () => {
    const over = { ...kassel, to: '2025-03-05', fromTime: '18:00', toTime: '06:00' };
    expect(asksNight(over)).toBe(true);
    expect(read(over).errors.night).toBeDefined();
    expect(asksNight({ ...over, toTime: '19:00' })).toBe(false);
    expect(asksNight(kassel)).toBe(false);
  });

  it('drops meals and countries of days that no longer belong to the trip', () => {
    const long = { ...kassel, meals: { 0: ['dinner' as const], 2: ['lunch' as const] }, countries: [{ day: 0, place: 'france' }, { day: 2, place: 'germany' }] };
    const short = read({ ...long, to: '2025-03-04' }).trip;
    expect(short?.meals).toEqual({ 0: ['dinner'] });
    expect(short?.countries).toEqual([{ day: 0, place: 'france' }]);
  });

  it('ticks a meal on all days but no breakfast on the way out', () => {
    const breakfast = toggleEvery(kassel, 'breakfast');
    expect(breakfast.meals).toEqual({ 1: ['breakfast'], 2: ['breakfast'] });
    expect(toggleEvery(breakfast, 'breakfast').meals).toEqual({ 1: [], 2: [] });
  });

  it('fills the form with a stored trip without changing it', () => {
    const stored: TripIn = { ...trip, km: 240, hotel: '189.5', meals: { 1: ['breakfast'] } };
    expect(read(draftOf(stored)).trip).toEqual(stored);
  });

  it('counts no day for a return at midnight', () => {
    expect(datesOf({ ...kassel, toTime: '00:00' })).toEqual(['2025-03-04', '2025-03-05']);
  });
});

describe('the result in words', () => {
  const day = (kind: 'full' | 'partial' | 'none', over = {}) => ({ date: '2025-03-04', kind, country: 'germany', amount: '14', meals: [], why: null, ...over });

  it('counts the days and says what they bring', () => {
    expect(inWords(shown({ days: [day('partial'), day('full'), day('partial')], food: '56', amount: '128' })).map(plain)).toEqual(['Davon 56,00 € fürs Essen']);
    expect(inWords(shown({ stayed: false, days: [day('partial')], food: '14', amount: '14' }))).toEqual(['1 langer Tag']);
  });

  it('says why a day brings nothing', () => {
    expect(inWords(shown({ days: [day('none', { why: 'short' })] }))).toEqual(['Höchstens 8 Stunden weg: Fürs Essen gibt es nichts.']);
  });

  it('names the parts of the amount', () => {
    expect(plain(partsOf(shown({ food: '56', car: '72', trip: { ...trip, id: 'aaaaaaaaaaaa', refund: '30' } })))).toBe('Essen 56,00 € · Auto 72,00 € · 30,00 € zurückbekommen');
  });

  it('says in the list why a trip brings nothing', () => {
    expect(partsOf(shown({ days: [day('none', { why: 'short' })] }))).toBe('Höchstens 8 Stunden weg: Fürs Essen gibt es nichts.');
  });

  it('shortens the dates', () => {
    expect(showRange(trip)).toBe('4. bis 6. März');
    expect(showRange({ start: '2025-12-30T07:00', end: '2026-01-02T18:00' })).toBe('30. Dez. bis 2. Jan.');
  });
});

describe('trips from the calendar', () => {
  const day = (date: string, kind: CalendarDay['kind'], more: Partial<CalendarDay> = {}): CalendarDay => ({ date, kind, otherwise: null, series: 0, site: 0, long: false, runs_on: false, ...more });
  const calendar = (days: CalendarDay[]) => ({ unread: 0, series: [{ title: 'Kunde A', place: 'Beispielweg 1, 12345 Musterstadt' }], days, holidays: [] });

  it('joins days in a row and needs no hours for a night away', () => {
    const [found] = foundIn(calendar([day('2025-03-04', 'trip', { hours: [540, 900] }), day('2025-03-05', 'trip', { hours: [480, 1020] })]), []);
    expect(found).toMatchObject({ first: '2025-03-04', last: '2025-03-05', night: true, chosen: true });
    expect(tripsFrom(found as NonNullable<typeof found>)).toMatchObject([{ start: '2025-03-04T07:00', end: '2025-03-05T18:00', hours: 'long', night: null }]);
  });

  it('makes a trip of every day if the person drove home', () => {
    const [found] = foundIn(calendar([day('2025-03-04', 'trip'), day('2025-03-05', 'trip')]), []);
    const daily = tripsFrom({ ...(found as NonNullable<typeof found>), night: false, long: false });
    expect(daily.map((t) => [t.start.slice(0, 10), t.end.slice(0, 10), t.hours])).toEqual([['2025-03-04', '2025-03-04', 'short'], ['2025-03-05', '2025-03-05', 'short']]);
  });

  it('chooses nothing that is unclear or in the list already', () => {
    const rows = foundIn(calendar([day('2025-03-04', 'trip'), day('2025-04-08', null)]), [shown({})]);
    expect(rows.map((r) => [r.first, r.chosen, r.known, r.unsure])).toEqual([['2025-03-04', false, true, false], ['2025-04-08', false, false, true]]);
  });

  it('counts New Year as a whole day of a trip that began before', () => {
    const [found] = foundIn(calendar([day('2025-01-01', 'trip', { runs_on: true }), day('2025-01-02', 'trip')]), []);
    expect(found).toMatchObject({ first: '2024-12-31', last: '2025-01-02' });
  });

  it('takes the country the person chose', () => {
    const [found] = foundIn(calendar([day('2025-03-04', 'trip')]), []);
    expect(tripsFrom(found as NonNullable<typeof found>)[0]?.countries).toEqual([]);
    expect(tripsFrom({ ...(found as NonNullable<typeof found>), country: 'austria' })[0]?.countries).toEqual([{ day: 0, place: 'austria' }]);
  });

  it('asks whether a day was long, unless the appointments alone say so', () => {
    const found = (hours?: [number, number]) => foundIn(calendar([day('2025-03-04', 'trip', hours ? { hours } : {})]), [])[0] as NonNullable<ReturnType<typeof foundIn>[number]>;
    expect(lacks(found())).toBe('long');
    expect(lacks(found([540, 1020]))).toBe('long');
    expect(lacks(found([480, 1020]))).toBeNull();
    expect(tripsFrom(found([480, 1020]))).toMatchObject([{ hours: 'long' }]);
    expect(lacks({ ...found([480, 1020]), country: '' })).toBe('country');
  });
});
