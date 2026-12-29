// The days driven to work with a company car: ISO dates joined by commas, or "none".

const NONE = 'none';
const DAY = 86_400_000;
const iso = (time: number) => new Date(time).toISOString().slice(0, 10);

export const monthOf = (date: string) => Number(date.slice(5, 7));
/** Monday is 0. */
export const weekdayOf = (date: string) => (new Date(`${date}T00:00:00Z`).getUTCDay() + 6) % 7;

export const daysOf = (value: string): string[] => (value === '' || value === NONE ? [] : value.split(','));

/** An empty list is no answer yet; "on no day" is said on purpose. */
export const valueOf = (days: Iterable<string>): string => [...new Set(days)].sort().join(',');

export function daysInMonth(year: number, month: number): string[] {
  const days: string[] = [];
  for (let time = Date.UTC(year, month - 1, 1); time < Date.UTC(year, month, 1); time += DAY) days.push(iso(time));
  return days;
}

/** Every such weekday of the months that is no holiday. */
export const weekdaysIn = (year: number, months: number[], weekday: number, holidays: string[]): string[] =>
  months.flatMap((month) => daysInMonth(year, month)).filter((day) => weekdayOf(day) === weekday && !holidays.includes(day));
