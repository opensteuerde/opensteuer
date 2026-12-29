import { call, send } from '../api';
import type { FactView } from '../types';

export type Way = 'trips' | 'totals';
export type Hours = 'exact' | 'long' | 'short';
export type Meal = 'breakfast' | 'lunch' | 'dinner';
export const MEALS: Meal[] = ['breakfast', 'lunch', 'dinner'];
/** Stands for a part of the trip inside Germany. */
export const AT_HOME = 'germany';

/** One trip as it was, see docs/app/e4d-trips.md. Days are counted from the day of departure, which is 0. */
export interface TripIn {
  place: string;
  purpose: string;
  /** Local time, "2025-03-04T07:00". */
  start: string;
  end: string;
  /** `exact`: the times were said. Else only the days count, and for a single day whether it was over 8 hours. */
  hours?: Hours;
  /** Only asked for two days that are less than 24 hours. */
  night: boolean | null;
  countries: { day: number; place: string }[];
  meals: Record<string, Meal[]>;
  km: number;
  car_needed: boolean;
  tickets: string;
  hotel: string;
  refund: string;
}

export interface TripDay {
  date: string;
  kind: 'full' | 'partial' | 'none';
  country: string;
  amount: string;
  meals: Meal[];
  why: 'short' | 'other_year' | 'limit' | 'other_trip' | 'other_day' | null;
}

/** A trip with what it brings; `amount` is negative if more was paid back than it counts for. */
export interface ShownTrip {
  trip: TripIn & { id: string };
  stayed: boolean;
  days: TripDay[];
  food: string;
  car: string;
  amount: string;
}

export interface TripsView {
  way: Way | null;
  employed: boolean;
  company_car: boolean | null;
  trips: ShownTrip[];
  total: string;
  /** Places with more than three months, and the first day without an allowance for meals. */
  long_stays: { place: string; from: string }[];
  /** Places where the three months may have begun in the year before. */
  from_january: string[];
  /** Answers that do not come from the trips would be replaced. */
  typed: boolean;
}

export interface Stored {
  view: TripsView;
  facts: FactView[];
}

const base = (id: number, source: string) => `/assessments/${id}/trips/${source}`;

export const tripsApi = {
  view: (id: number, source: string) => call<TripsView>(base(id, source)),
  choose: (id: number, source: string, way: Way, replace = false) => call<Stored>(`${base(id, source)}/way`, send('PUT', { way, replace })),
  companyCar: (id: number, source: string, company_car: boolean) => call<Stored>(`${base(id, source)}/company-car`, send('PUT', { company_car })),
  /** Stores nothing. */
  preview: (id: number, source: string, trip: TripIn, own: string | null) => call<ShownTrip>(`${base(id, source)}/preview`, send('POST', { trip, id: own })),
  add: (id: number, source: string, trips: TripIn[]) => call<Stored>(base(id, source), send('POST', { trips })),
  change: (id: number, source: string, own: string, trip: TripIn) => call<Stored>(`${base(id, source)}/${own}`, send('PUT', { trip })),
  remove: (id: number, source: string, own: string) => call<Stored>(`${base(id, source)}/${own}`, { method: 'DELETE' }),
};
