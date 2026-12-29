// Who files, with all their years. Pure logic of the pages about people.

import { yearsOf } from '../dashboard/model';
import type { Assessment, Deadline, Filing } from '../types';

/** One person, or a couple that files together, with the cases of all years, the newest first. */
export interface People {
  key: string;
  label: string;
  cases: Assessment[];
}

export function peopleOf(cases: Assessment[]): People[] {
  const found = new Map<string, People>();
  for (const a of cases) {
    const key = `${a.household_id}:${a.label}`;
    if (!found.has(key)) found.set(key, { key, label: a.label, cases: yearsOf(cases, a).reverse() });
  }
  // Whoever has the newest year stands first; otherwise the order of the beginning stays.
  return [...found.values()].sort((a, b) => (b.cases[0]?.year ?? 0) - (a.cases[0]?.year ?? 0));
}

/** The years that can be started: the one after the newest, and those before it that can still be filed. */
export function startable(people: People, years: number[], deadlines: Record<string, Deadline | null>): { next: number | null; earlier: number[] } {
  const taken = people.cases.map((a) => a.year);
  const newest = Math.max(...taken);
  const free = years.filter((year) => !taken.includes(year) && !deadlines[year]?.voluntary_over);
  return { next: free.includes(newest + 1) ? newest + 1 : null, earlier: free.filter((year) => year < newest).sort((a, b) => b - a) };
}

/** The case a new year starts from: the closest one before it, else the closest one after it. */
export function sourceFor(people: People, year: number): Assessment {
  const before = people.cases.find((a) => a.year < year);
  return before ?? (people.cases.at(-1) as Assessment);
}

/** Two letters at most: the first ones of the first two names. */
export function initials(label: string): string {
  return label
    .split(/\s+und\s+|\s+|-/)
    .filter(Boolean)
    .slice(0, 2)
    .map((name) => [...name][0]?.toUpperCase())
    .join('');
}

export const personsOf = (a: Assessment) => a.entities.filter((e) => e.kind === 'taxpayer');

/** Name of the entry for these people. */
export const labelFor = (names: string[]): string => names.map((name) => name.trim()).join(' und ');

/** What the server has to know when the people of the new year are not those of the last one. */
export function changeOf(source: Assessment, filing: Filing, person: string | undefined, partner: string): { filing: Filing; person?: string; partner?: string; label?: string } {
  const people = personsOf(source);
  if (filing === 'joint') return people.length > 1 ? { filing } : { filing, partner: partner.trim(), label: labelFor([people[0]?.label ?? '', partner]) };
  if (people.length < 2) return { filing };
  return { filing, person, label: people.find((p) => p.id === person)?.label ?? '' };
}
