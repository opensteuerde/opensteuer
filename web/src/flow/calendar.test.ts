import { describe, expect, it } from 'vitest';
import type { CalendarDay, CalendarFound } from '../types';
import { count, dayTrips, journeys, kindsFor, longStays, officeDates, waysTo, type Answers } from './calendar';

const OFFICE = Array.from({ length: 6 }, (_, i) => (i < 5 ? ('office' as const) : ('free' as const)));
const answers = (more: Partial<Answers> = {}): Answers => ({ months: { first: 3, last: 3 }, week: OFFICE, kinds: {}, nights: {}, trips: {}, abroad: [], missing: 0, ...more });
const day = (date: string, kind: CalendarDay['kind'], more: Partial<CalendarDay> = {}): CalendarDay => ({ date, kind, otherwise: null, series: 0, site: 0, long: false, runs_on: false, ...more });
const found = (days: CalendarDay[], holidays: string[] = []): CalendarFound => ({ unread: 0, series: [{ title: 'x', place: '' }], days, holidays });
const none = { office: 0, home: 0, leave: 0, sick: 0, trips: 0, full: 0, partial: 0, fullAbroad: 0, partialAbroad: 0, unknown: 0 };

it('names the days at the office the count is made of', () => {
  const run = ['2025-03-03', '2025-03-04', '2025-03-05'].map((d) => day(d, 'trip'));
  const calendar = found([...run, day('2025-03-06', 'home'), day('2025-03-07', null), day('2025-03-08', 'office')], ['2025-03-10']);
  const given = answers({ nights: { '2025-03-03': false }, trips: { '2025-03-03': 'long', '2025-03-04': 'office', '2025-03-05': 'home' } });
  const dates = officeDates(calendar, 2025, given);
  expect(dates.slice(0, 3)).toEqual(['2025-03-04', '2025-03-08', '2025-03-11']);
  expect(dates).toHaveLength(count(calendar, 2025, given).office);
});

// March 2025 begins on a Saturday and has 21 days from Monday to Friday.
describe('count', () => {
  it('gives every day one kind', () => {
    const calendar = found([day('2025-03-03', 'home'), day('2025-03-04', 'leave'), day('2025-03-05', 'sick'), day('2025-03-06', 'trip', { long: true }), day('2025-03-07', 'office')], ['2025-03-10']);
    // 21 weekdays less a holiday and 5 with an entry = 15 at work, and the entered day at work = 16.
    expect(count(calendar, 2025, answers())).toEqual({ ...none, office: 16, home: 1, leave: 1, sick: 1, trips: 1, partial: 1 });
  });

  it('never counts a day nobody has explained', () => {
    const calendar = found([day('2025-03-03', null), day('2025-03-04', 'trip')]);
    expect(count(calendar, 2025, answers())).toEqual({ ...none, office: 19, trips: 1, unknown: 2 });
    expect(count(found([]), 2025, answers({ week: 'unknown' }))).toEqual({ ...none, unknown: 21 });
  });

  it('counts the nights away as arrival, whole days and departure', () => {
    const run = ['2025-03-03', '2025-03-04', '2025-03-05', '2025-03-06'].map((d) => day(d, 'trip'));
    expect(count(found(run), 2025, answers({ nights: { '2025-03-03': true } }))).toEqual({ ...none, office: 17, trips: 4, partial: 2, full: 2 });
    expect(count(found(run), 2025, answers({ nights: { '2025-03-03': true }, abroad: [0] }))).toEqual({ ...none, office: 17, trips: 4, partialAbroad: 2, fullAbroad: 2 });
    // Home every evening: each day is judged on its own.
    const evenings = answers({ nights: { '2025-03-03': false }, trips: { '2025-03-03': 'long', '2025-03-04': 'office', '2025-03-05': 'home', '2025-03-06': 'short' } });
    expect(count(found(run), 2025, evenings)).toEqual({ ...none, office: 18, home: 1, trips: 4, partial: 1 });
  });

  it('has no day of departure on 1 January and no return on 31 December', () => {
    const december = [day('2025-12-30', 'trip'), day('2025-12-31', 'trip', { runs_on: true })];
    const january = [day('2025-01-01', 'trip', { runs_on: true }), day('2025-01-02', 'trip')];
    const calendar = found([...january, ...december]);
    const stay = answers({ months: { first: 1, last: 12 }, week: 'unknown', nights: { '2025-01-01': true, '2025-12-30': true } });
    expect(count(calendar, 2025, stay)).toMatchObject({ full: 2, partial: 2 });
    // One way home in January, one way there in December.
    expect(waysTo(calendar, stay)).toEqual(new Map([[0, 2]]));
  });

  it('takes leave that is not in the calendar off the days without an entry', () => {
    // Mondays at home: 3, 10, 17, 24 and 31 March = 5 of 21 days. 21 - 4 = 17 left, 17 x 5 / 21 = 4.05, so 4 at home.
    const week = OFFICE.map((usual, i) => (i === 0 ? ('home' as const) : usual));
    expect(count(found([]), 2025, answers({ week, missing: 4 }))).toEqual({ ...none, office: 13, home: 4 });
    expect(count(found([]), 2025, answers({ week, missing: 300 }))).toEqual(none);
  });

  it('falls back to the other entry of the day if the open one does not matter', () => {
    const calendar = found([day('2025-03-03', null, { otherwise: 'home' }), day('2025-03-04', null)]);
    expect(count(calendar, 2025, answers({ kinds: { '2025-03-03': 'normal', '2025-03-04': 'normal' } }))).toEqual({ ...none, office: 20, home: 1 });
  });
});

it('applies an answer about many days to a weekend only if it was a trip', () => {
  const days = [day('2025-03-07', null), day('2025-03-08', null)];
  expect(kindsFor(days, 'home', [])).toEqual({ '2025-03-07': 'home', '2025-03-08': 'normal' });
  expect(kindsFor(days, 'trip', [])).toEqual({ '2025-03-07': 'trip', '2025-03-08': 'trip' });
  expect(kindsFor(days.slice(1), 'office', [])).toEqual({ '2025-03-08': 'office' });
});

it('joins only days in a row at the same place', () => {
  const calendar = found([day('2025-03-03', 'trip'), day('2025-03-04', 'trip'), day('2025-03-05', 'trip', { site: 1 }), day('2025-03-07', 'trip', { site: 1 })]);
  expect(journeys(calendar, answers()).map((j) => j.days.length)).toEqual([2, 1, 1]);
  const stay = answers({ nights: { '2025-03-03': true } });
  expect(dayTrips(calendar, stay).map((d) => d.date)).toEqual(['2025-03-05', '2025-03-07']);
  // There and back once for the two days, and twice for the single days.
  expect(waysTo(calendar, stay)).toEqual(new Map([[0, 2], [1, 4]]));
});

it('notices more than three months at one place without a break of four weeks', () => {
  const weekdays = (from: string, to: string, days: number[]) => {
    const list: CalendarDay[] = [];
    for (let time = Date.parse(from); time <= Date.parse(to); time += 86_400_000) if (days.includes(new Date(time).getUTCDay())) list.push(day(new Date(time).toISOString().slice(0, 10), 'trip'));
    return found(list);
  };
  const year = answers({ months: { first: 1, last: 12 } });
  expect(longStays(weekdays('2025-01-13', '2025-05-30', [1, 2, 3, 4]), year)).toEqual([0]);
  expect(longStays(weekdays('2025-01-13', '2025-04-11', [1, 2, 3, 4]), year)).toEqual([]);
  expect(longStays(weekdays('2025-01-13', '2025-12-19', [2]), year)).toEqual([]);
  const pause = found([...weekdays('2025-01-13', '2025-03-14', [1, 2, 3, 4]).days, ...weekdays('2025-04-14', '2025-06-13', [1, 2, 3, 4]).days]);
  expect(longStays(pause, year)).toEqual([]);
  // Once a week until March, three days a week from 1 April: the time runs from there and is over on 1 July.
  const more = (last: string) => found([...weekdays('2025-01-13', '2025-03-28', [2]).days, ...weekdays('2025-04-01', last, [2, 3, 4]).days]);
  expect(longStays(more('2025-07-04'), year)).toEqual([0]);
  expect(longStays(more('2025-06-27'), year)).toEqual([]);
});
