// Turns the journeys in a calendar into trips. A calendar knows the appointments and not the way there, so for a day
// without a night the person says whether it was over 8 hours (docs/app/e4d-trips.md).

import { journeys, type Answers, type Journey } from '../flow/calendar';
import type { CalendarDay, CalendarFound } from '../types';
import { AT_HOME, type ShownTrip, type TripIn } from './api';
import { addDays } from './trip';

export interface Found {
  key: string;
  place: string;
  purpose: string;
  /** Days of the journey, also those in the year before or after. */
  first: string;
  last: string;
  /** For days without a night: whether each was over 8 hours; null until it is said. */
  long: boolean | null;
  /** For more than one day: whether the nights were spent there. */
  night: boolean | null;
  /** Empty until the place of a country with several amounts is chosen. */
  country: string;
  chosen: boolean;
  /** The calendar does not say clearly that this was a trip. */
  unsure: boolean;
  /** A trip at this time is in the list already. */
  known: boolean;
}

const ALL: Answers = { months: { first: 1, last: 12 }, week: 'unknown', kinds: {}, nights: {}, trips: {}, abroad: [], missing: 0 };
const LONG = 8 * 60;

export function foundIn(calendar: CalendarFound, trips: ShownTrip[]): Found[] {
  const taken = trips.map(({ trip }) => [trip.start.slice(0, 10), trip.end.slice(0, 10)] as const);
  const some = (keep: (day: CalendarDay) => boolean) => journeys({ ...calendar, days: calendar.days.filter(keep).map((d) => ({ ...d, kind: 'trip' as const })) }, ALL);
  const row = (journey: Journey, unsure: boolean): Found => {
    const [start, end] = [journey.days[0], journey.days.at(-1)] as [CalendarDay, CalendarDay];
    const first = journey.before ? addDays(start.date, -1) : start.date;
    const last = journey.after ? addDays(end.date, 1) : end.date;
    const { title = '', place = '' } = calendar.series[start.series] ?? {};
    const known = taken.some(([from, to]) => from <= last && to >= first);
    // Appointments that take over 8 hours are enough; shorter ones say nothing, because the way comes on top.
    const long = first === last && start.hours && start.hours[1] - start.hours[0] > LONG ? true : null;
    return {
      key: `${start.date}/${start.site}`,
      place: (place || title).slice(0, 120),
      purpose: place ? title.slice(0, 120) : '',
      first, last,
      long,
      night: first === last ? null : true,
      country: AT_HOME,
      chosen: !unsure && !known,
      unsure, known,
    };
  };
  return [...some((d) => d.kind === 'trip').map((j) => row(j, false)), ...some((d) => d.kind === null).map((j) => row(j, true))].sort((a, b) => Number(a.unsure) - Number(b.unsure) || a.first.localeCompare(b.first));
}

/** One trip, or one for each day if the person drove home every evening. */
export function tripsFrom(found: Found): TripIn[] {
  const trip = (first: string, last: string): TripIn => ({
    place: found.place, purpose: found.purpose, start: `${first}T07:00`, end: `${last}T18:00`, hours: asksLong(found) && found.long === false ? 'short' : 'long',
    night: null, countries: found.country === AT_HOME ? [] : [{ day: 0, place: found.country }], meals: {}, km: 0, car_needed: false, tickets: '0', hotel: '0', refund: '0',
  });
  if (!asksLong(found)) return [trip(found.first, found.last)];
  const list: TripIn[] = [];
  for (let day = found.first; day <= found.last; day = addDays(day, 1)) list.push(trip(day, day));
  return list;
}

/** Without a night away only days over 8 hours bring something, so the length has to be said. */
export const asksLong = (found: Found): boolean => found.night !== true;

/** What still has to be said before the trip can be taken. */
export const lacks = (found: Found): 'country' | 'long' | null => (found.country === '' ? 'country' : asksLong(found) && found.long === null ? 'long' : null);
