// Pure helpers for the trips: dates, the state of the form and the result in plain words.

import { canonicalDecimal, formatMoney, formatMoneyPlain, parseMoney, signOf } from '../money';
import { AT_HOME, MEALS, type Hours, type Meal, type ShownTrip, type TripIn } from './api';
import { tt } from './texts';

const DAY = 86_400_000;
const at = (date: string) => Date.parse(`${date}T00:00:00Z`);
export const addDays = (date: string, n: number) => new Date(at(date) + n * DAY).toISOString().slice(0, 10);
export const daysBetween = (from: string, to: string) => Math.round((at(to) - at(from)) / DAY);
/** A year such as 0002 is one that is still being typed. */
export const isDate = (text: string) => /^2\d{3}-\d{2}-\d{2}$/.test(text) && !Number.isNaN(at(text));

const formats = {
  day: new Intl.DateTimeFormat('de-DE', { weekday: 'short', day: 'numeric', month: 'long', timeZone: 'UTC' }),
  weekday: new Intl.DateTimeFormat('de-DE', { weekday: 'short', day: 'numeric', month: 'numeric', timeZone: 'UTC' }),
  short: new Intl.DateTimeFormat('de-DE', { day: 'numeric', month: 'short', timeZone: 'UTC' }),
  full: new Intl.DateTimeFormat('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'UTC' }),
};
export const showDay = (date: string, how: keyof typeof formats = 'day') => formats[how].format(new Date(at(date)));

/** "4. bis 6. März", "30. Dez. bis 2. Jan.", "4. März". */
export function showRange(trip: Pick<TripIn, 'start' | 'end'>): string {
  const [from, to] = [trip.start.slice(0, 10), trip.end.slice(0, 10)];
  if (from === to) return showDay(from, 'short');
  return `${from.slice(0, 7) === to.slice(0, 7) ? `${Number(from.slice(8))}.` : showDay(from, 'short')} bis ${showDay(to, 'short')}`;
}

/** What stands in the fields, before it is checked. */
export interface Draft {
  place: string;
  purpose: string;
  from: string;
  fromTime: string;
  to: string;
  toTime: string;
  /** Null until it is said for a single day whether it was over 8 hours; the times count for `exact` only. */
  hours: Hours | null;
  night: boolean | null;
  countries: { day: number; place: string }[];
  /** Null: there were none, or nobody said so. */
  meals: Record<string, Meal[]> | null;
  km: string;
  carNeeded: boolean;
  tickets: string;
  hotel: string;
  refund: string;
}

export const emptyDraft = (): Draft => ({ place: '', purpose: '', from: '', fromTime: '07:00', to: '', toTime: '18:00', hours: null, night: null, countries: [], meals: null, km: '', carNeeded: false, tickets: '', hotel: '', refund: '' });

const typed = (amount: string) => (canonicalDecimal(amount) === '0' ? '' : formatMoneyPlain(amount));

export function draftOf(trip: TripIn): Draft {
  const given = Object.values(trip.meals).some((list) => list.length > 0);
  return {
    place: trip.place, purpose: trip.purpose,
    from: trip.start.slice(0, 10), fromTime: trip.start.slice(11, 16), to: trip.end.slice(0, 10), toTime: trip.end.slice(11, 16),
    hours: trip.hours ?? 'exact', night: trip.night, countries: trip.countries, meals: given ? trip.meals : null,
    km: trip.km ? String(trip.km) : '', carNeeded: trip.car_needed, tickets: typed(trip.tickets), hotel: typed(trip.hotel), refund: typed(trip.refund),
  };
}

/** The same length at another time: the day of return moves along with the day of departure. */
export function withStart(draft: Draft, from: string, length = isDate(draft.from) && isDate(draft.to) ? Math.max(0, daysBetween(draft.from, draft.to)) : 0): Draft {
  return isDate(from) ? { ...draft, from, to: addDays(from, length) } : { ...draft, from };
}

export const lengthOf = (draft: Draft) => (isDate(draft.from) && isDate(draft.to) ? Math.max(0, daysBetween(draft.from, draft.to)) : 0);

/** The form with the times that count: without exact ones a day begins in the morning and ends in the evening. */
const timed = (d: Draft): Draft => (d.hours === 'exact' ? d : { ...d, fromTime: '07:00', toTime: '18:00' });

/** Two calendar days, but less than 24 hours: only the person knows whether there was a bed. */
export const asksNight = (d: Draft) => d.hours === 'exact' && lengthOf(d) === 1 && d.toTime > '00:00' && d.toTime < d.fromTime;

/** The calendar days of the trip; an end at midnight touches no further day. */
export function datesOf(given: Draft): string[] {
  const draft = timed(given);
  const last = lengthOf(draft) - (lengthOf(draft) > 0 && draft.toTime === '00:00' ? 1 : 0);
  return Array.from({ length: Math.min(last, 366) + 1 }, (_, n) => addDays(draft.from, n));
}

export type FieldName = 'place' | 'start' | 'end' | 'hours' | 'car' | 'night' | 'countries' | 'km' | 'tickets' | 'hotel' | 'refund';

/** The trip as it is sent, or what is still missing or wrong, by field. */
export function read(given: Draft): { trip: TripIn | null; errors: Partial<Record<FieldName, string>> } {
  const draft = timed(given);
  const errors: Partial<Record<FieldName, string>> = {};
  if (!draft.place.trim()) errors.place = tt.form.missing;
  if (!isDate(draft.from) || !draft.fromTime) errors.start = draft.hours === 'exact' ? tt.form.missing : tt.form.pickDay;
  // With a night away the hours change nothing.
  const hours = draft.hours !== 'exact' && lengthOf(draft) > 0 ? 'long' : draft.hours;
  if (!errors.start && hours === null) errors.hours = tt.form.yesNo;
  if (!isDate(draft.to) || !draft.toTime) errors.end = tt.form.missing;
  else if (!errors.start && `${draft.to}T${draft.toTime}` <= `${draft.from}T${draft.fromTime}`) errors.end = tt.problems.order;
  if (!errors.start && !errors.end && asksNight(draft) && draft.night === null) errors.night = tt.form.yesNo;
  if (draft.countries.some((c) => !c.place)) errors.countries = tt.form.pickCountry;
  const amount = (name: 'tickets' | 'hotel' | 'refund'): string => {
    const found = parseMoney(draft[name]);
    if (found.ok && !found.value.startsWith('-') && found.value.length <= 10) return found.value;
    if (draft[name].trim()) errors[name] = tt.form.amount;
    return '0';
  };
  const km = draft.km.trim().replace(/\.(?=\d{3}$)/, '');
  if (km && !(/^\d{1,5}$/.test(km) && Number(km) <= 50_000)) errors.km = tt.form.number;
  const money = { tickets: amount('tickets'), hotel: amount('hotel'), refund: amount('refund') };
  if (Object.keys(errors).length > 0 || hours === null) return { trip: null, errors };
  const last = datesOf(draft).length - 1;
  return {
    errors,
    trip: {
      place: draft.place.trim(), purpose: draft.purpose.trim(),
      start: `${draft.from}T${draft.fromTime}`, end: `${draft.to}T${draft.toTime}`, hours,
      night: asksNight(draft) ? draft.night : null,
      // A shorter trip has fewer days than the ones that were ticked before.
      countries: draft.countries.filter((c) => c.day <= last),
      meals: Object.fromEntries(Object.entries(draft.meals ?? {}).filter(([day, list]) => Number(day) <= last && list.length > 0)),
      km: Number(km || '0'), car_needed: draft.carNeeded && km !== '', ...money,
    },
  };
}

/** Ticks a meal on every day it can have been paid on, or on none: nobody has breakfast on the way out. */
export function toggleEvery(draft: Draft, meal: Meal): Draft {
  const dates = datesOf(draft);
  const able = dates.map((_, n) => n).filter((n) => meal !== 'breakfast' || n > 0 || dates.length === 1);
  const all = able.every((n) => draft.meals?.[n]?.includes(meal));
  const meals = { ...draft.meals };
  for (const n of able) meals[n] = MEALS.filter((m) => (m === meal ? !all : (meals[n] ?? []).includes(m)));
  return { ...draft, meals };
}

/** "2 An- und Abreisetage, 1 ganzer Tag: 56,00 € fürs Essen", or why there is nothing. The total alone needs no second amount. */
export function inWords(shown: ShownTrip): string[] {
  const n = (kind: string) => shown.days.filter((d) => d.kind === kind).length;
  const [full, partial] = [n('full'), n('partial')];
  const parts = [...(partial ? [(shown.stayed ? tt.result.travel : tt.result.long)(partial)] : []), ...(full ? [tt.result.full(full)] : [])];
  const cut = shown.days.some((d) => d.kind !== 'none' && d.meals.length > 0);
  return [...(parts.length > 0 ? [tt.result.food(parts.join(', '), shown.food === shown.amount ? null : formatMoney(shown.food))] : []), ...(cut ? [tt.result.mealsCut] : []), ...reasons(shown)];
}

/** Why a trip brings no allowance for meals. */
const reasons = (shown: ShownTrip) => [...new Set(shown.days.flatMap((d) => (d.why ? [d.why] : [])))].map((code) => tt.result.why[code]).filter(Boolean);

/** What the amount of a trip is made of, or why it brings nothing. A single part needs no amount. */
export function partsOf(shown: ShownTrip): string {
  const { food, car, trip } = shown;
  const parts = ([['food', food], ['car', car], ['tickets', trip.tickets], ['hotel', trip.hotel], ['refund', trip.refund]] as const).filter(([, amount]) => signOf(amount) !== 0);
  if (parts.length === 0) return reasons(shown).join(' ');
  if (parts.length === 1) return parts.map(([name]) => tt.result.parts[name]).join('');
  // A name and its amount stay on one line.
  return parts.map(([name, amount]) => (name === 'refund' ? `${formatMoney(amount)}\u00a0${tt.result.parts.refund}` : `${tt.result.parts[name]}\u00a0${formatMoney(amount)}`)).join(' · ');
}

export const isAbroad = (draft: Draft) => draft.countries.some((c) => c.place !== AT_HOME);
