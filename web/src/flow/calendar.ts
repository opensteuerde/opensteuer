// Turns the days of a calendar and the answers about them into numbers (docs/app/e4c-calendar-import.md).
// Every day has one kind, so no day counts both for the way to work and for working at home.

import type { CalendarDay, CalendarFound, DayKind } from '../types';

/** `normal`: the entry does not matter, the day was like any other of its weekday. */
export type Kind = DayKind | 'normal';
/** How a day away without a night went; `office` and `home`: the rest of the day was spent there. */
export type Trip = 'long' | 'office' | 'home' | 'short';
export type Usual = 'office' | 'home' | 'free';

export interface Answers {
  months: { first: number; last: number };
  /** Days without an entry, Monday to Saturday; `unknown`: they are left out. */
  week: Usual[] | 'unknown';
  /** By date, for the days the person decided. */
  kinds: Record<string, Kind>;
  /** By the first day of a journey of several days: whether the nights were spent away. */
  nights: Record<string, boolean>;
  trips: Record<string, Trip>;
  /** Places abroad. */
  abroad: number[];
  /** Days of leave and illness that are not in the calendar. */
  missing: number;
}

/** Days in a row at the same place. */
export interface Journey {
  site: number;
  days: CalendarDay[];
  /** It began before the first or went on after the last day of the year. */
  before: boolean;
  after: boolean;
}

export interface Counts {
  office: number;
  home: number;
  leave: number;
  sick: number;
  /** Days away, whatever they count for. */
  trips: number;
  full: number;
  partial: number;
  fullAbroad: number;
  partialAbroad: number;
  /** Working days nobody said anything about; they count for nothing. */
  unknown: number;
}

const DAY = 86_400_000;
const SATURDAY = 6;
const at = (date: string) => Date.parse(`${date}T00:00:00Z`);
const iso = (time: number) => new Date(time).toISOString().slice(0, 10);
export const weekday = (date: string) => new Date(at(date)).getUTCDay();
export const monthOf = (date: string) => Number(date.slice(5, 7));
const isFree = (date: string, holidays: string[]) => weekday(date) === 0 || weekday(date) === SATURDAY || holidays.includes(date);

/** The days with an entry in the months the person worked there. */
export const daysIn = (found: CalendarFound, { months }: Answers) => found.days.filter((d) => monthOf(d.date) >= months.first && monthOf(d.date) <= months.last);

/** Null: the person has to say it. */
export const kindOf = (day: CalendarDay, answers: Answers): Kind | null => answers.kinds[day.date] ?? day.kind;

/** The same answer for several days. On weekends and holidays only a trip follows from it, everything else has to be said for that day. */
export function kindsFor(days: CalendarDay[], kind: Kind, holidays: string[]): Record<string, Kind> {
  const single = days.length === 1;
  return Object.fromEntries(days.map((d) => [d.date, !single && kind !== 'trip' && isFree(d.date, holidays) ? 'normal' : kind]));
}

function usual(date: string, holidays: string[], week: Answers['week']): Usual | 'unknown' {
  const day = weekday(date);
  if (day === 0 || holidays.includes(date)) return 'free';
  if (week === 'unknown') return day === SATURDAY ? 'free' : 'unknown';
  return week[day - 1] ?? 'free';
}

export function journeys(found: CalendarFound, answers: Answers): Journey[] {
  const result: Journey[] = [];
  for (const day of daysIn(found, answers).filter((d) => kindOf(d, answers) === 'trip')) {
    const open = result.at(-1);
    const last = open?.days.at(-1);
    if (open && last && open.site === day.site && at(day.date) - at(last.date) === DAY) open.days.push(day);
    else result.push({ site: day.site, days: [day], before: day.runs_on && day.date.endsWith('01-01'), after: false });
    const current = result.at(-1) as Journey;
    current.after = day.runs_on && day.date.endsWith('12-31');
  }
  return result;
}

export const startOf = (journey: Journey) => (journey.days[0] as CalendarDay).date;
/** Whether there was a night on the way at all. */
export const mayStay = (journey: Journey) => journey.days.length > 1 || journey.before || journey.after;
const stayed = (journey: Journey, answers: Answers) => mayStay(journey) && answers.nights[startOf(journey)] === true;

/** Days away that ended at home, each of them to be judged by its length. */
export const dayTrips = (found: CalendarFound, answers: Answers) => journeys(found, answers).flatMap((j) => (stayed(j, answers) ? [] : j.days));

/** More than eight hours between the entries are proposed; a shorter time says nothing about the way there. */
export const tripOf = (day: CalendarDay, answers: Answers): Trip | null => answers.trips[day.date] ?? (day.long ? 'long' : null);

/** What a day was. `unknown`: the person has not said it. */
function kindOn(date: string, day: CalendarDay | undefined, found: CalendarFound, answers: Answers): DayKind | Usual | 'unknown' {
  const said = day && kindOf(day, answers);
  if (said === null) return 'unknown';
  if (said !== undefined && said !== 'normal') return said;
  return day?.otherwise || usual(date, found.holidays, answers.week);
}

/** The days of the months the person worked there. */
function datesOf(year: number, { first, last }: Answers['months']): string[] {
  const dates: string[] = [];
  for (let time = Date.UTC(year, first - 1, 1); time < Date.UTC(year, last, 1); time += DAY) dates.push(iso(time));
  return dates;
}

/** The days at the office, one by one. A short trip from there is one of them. */
export function officeDates(found: CalendarFound, year: number, answers: Answers): string[] {
  const byDate = new Map(found.days.map((d) => [d.date, d]));
  const short = new Set(dayTrips(found, answers).filter((d) => tripOf(d, answers) === 'office').map((d) => d.date));
  return datesOf(year, answers.months).filter((date) => short.has(date) || kindOn(date, byDate.get(date), found, answers) === 'office');
}

export function count(found: CalendarFound, year: number, answers: Answers): Counts {
  const counts: Counts = { office: 0, home: 0, leave: 0, sick: 0, trips: 0, full: 0, partial: 0, fullAbroad: 0, partialAbroad: 0, unknown: 0 };
  // Days without an entry; leave and illness missing in the calendar are taken off these.
  const plain = { office: 0, home: 0 };
  const byDate = new Map(found.days.map((d) => [d.date, d]));
  for (const date of datesOf(year, answers.months)) {
    const day = byDate.get(date);
    const kind = kindOn(date, day, found, answers);
    if (kind === 'trip') counts.trips += 1;
    else if (kind === 'office' || kind === 'home') (day ? counts : plain)[kind] += 1;
    else if (kind !== 'free') counts[kind] += 1;
  }
  for (const journey of journeys(found, answers)) {
    const abroad = answers.abroad.includes(journey.site);
    const add = (whole: boolean) => (counts[abroad ? (whole ? 'fullAbroad' : 'partialAbroad') : whole ? 'full' : 'partial'] += 1);
    if (stayed(journey, answers)) {
      const end = journey.days.length - 1;
      // § 9 Abs. 4a Satz 3 Nr. 1 and 2 EStG: 24 hours away between the day of departure and the day of return.
      journey.days.forEach((_, i) => add(!((i === 0 && !journey.before) || (i === end && !journey.after))));
      continue;
    }
    for (const day of journey.days) {
      const trip = tripOf(day, answers);
      if (trip === 'long') add(false);
      else if (trip === 'office' || trip === 'home') counts[trip] += 1;
      else if (trip === null) counts.unknown += 1;
    }
  }
  const all = plain.office + plain.home;
  const left = Math.max(0, all - answers.missing);
  // Half a day is rounded to the home office, as in working_days.py.
  const home = all === 0 ? 0 : Math.floor((2 * left * plain.home + all) / (2 * all));
  counts.home += home;
  counts.office += left - home;
  return counts;
}

/** How often the way to each place was driven, one way at a time. */
export function waysTo(found: CalendarFound, answers: Answers): Map<number, number> {
  const ways = new Map<number, number>();
  for (const journey of journeys(found, answers)) {
    // Over the turn of the year only the way there or back belongs to this one.
    const driven = stayed(journey, answers) ? 2 - Number(journey.before) - Number(journey.after) : 2 * journey.days.length;
    if (driven > 0) ways.set(journey.site, (ways.get(journey.site) ?? 0) + driven);
  }
  return ways;
}

/** Places where somebody seems to have worked for more than three months without a break of four weeks (§ 9 Abs. 4a Satz 6 and 7 EStG). */
export function longStays(found: CalendarFound, answers: Answers): number[] {
  const sites = new Map<number, string[]>();
  for (const day of journeys(found, answers).flatMap((j) => j.days)) sites.set(day.site, [...(sites.get(day.site) ?? []), day.date]);
  const tooLong = (dates: string[]) => {
    /** Where the three months began; null while the place was visited on fewer than three days a week. */
    let start: number | null = null;
    return dates.some((date, i) => {
      if (i > 0 && at(date) - at(dates[i - 1] as string) > 28 * DAY) start = null;
      const third = dates[i + 2];
      if (start === null && third !== undefined && at(third) - at(date) < 7 * DAY) start = at(date);
      if (start === null) return false;
      const limit = new Date(start);
      return at(date) >= limit.setUTCMonth(limit.getUTCMonth() + 3);
    });
  };
  return [...sites].filter(([, dates]) => tooLong(dates)).map(([site]) => site);
}

/** What is stored after the confirmation, by the last part of the key. `car` is null if nobody asked about it. */
export function factsFrom(counts: Counts, car: number | null, business: boolean, known: (name: string) => boolean): Record<string, boolean | string> {
  const facts: Record<string, boolean | string> = business ? {} : { commuting_days: String(counts.office) };
  if (counts.home > 0 || known('home_office_days')) facts.home_office_days = String(counts.home);
  if (counts.trips === 0) return facts;
  const abroad = counts.fullAbroad + counts.partialAbroad > 0;
  return {
    ...facts,
    business_travel: true,
    travel_days_full: String(counts.full),
    travel_days_partial: String(counts.partial),
    ...(abroad || !known('travel_abroad') ? { travel_abroad: abroad } : {}),
    ...(car === null ? {} : { travel_car_km: String(car) }),
  };
}
