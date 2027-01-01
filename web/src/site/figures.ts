/**
 * The figures of the public site. Texts never contain one; they name it: `{employment.home_office_daily_rate}`.
 * figures.json comes from the rule files and the engine (scripts/site-figures.py), the build checks that it is current.
 *
 * `{2025:key}` takes the value of a year. Without a year a rule has to be the same in 2025 and 2026, so a sentence that
 * names no year cannot be wrong for one of them. Examples without a year are those of 2026.
 * After `|`: `€` and `%` for values without a unit of their own, `#` for the plain number.
 */
import { formatMoney } from '../money';
import statistics from '../landing/statistics.json';
import figures from './figures.json';

type Rule = { unit: string; citation: string; source: string; values: Record<string, string> };
type Year = '2025' | '2026';
export const YEARS: Year[] = ['2025', '2026'];
const rules = figures.rules as unknown as Record<Year, Record<string, Rule>>;
const nested = (group: unknown) => group as Record<string, Record<string, string> | undefined>;

const euro = (value: string) => formatMoney(value.includes('.') ? value : `${value}.00`).replace(/,00(?=\D)/, '');
const plain = (value: string) => value.replace(/\.0+$/, '').replace('.', ',');
const day = (iso: string) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('de-DE', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });

/** The parameter a key belongs to; a table is named with its column, `topic.name.column`. */
export function ruleOf(year: Year, key: string): Rule | undefined {
  return rules[year]?.[key.split('.').slice(0, 2).join('.')];
}

function ofYear(year: Year, key: string): { value: string; unit?: string } | undefined {
  const [group, name = '', part = ''] = key.split('.');
  const found =
    group === 'example' ? nested(figures.examples[year])[name]?.[part]
    : group === 'derived' ? nested(figures.derived)[year]?.[name]
    : undefined;
  if (found !== undefined) return { value: found };
  const rule = ruleOf(year, key);
  const value = rule?.values[key];
  return value === undefined ? undefined : { value, unit: rule?.unit };
}

function lookUp(token: string): string {
  const [name = '', format] = token.split('|');
  const [, year, key = ''] = /^(?:(\d{4}):)?(.+)$/.exec(name) ?? [];
  const [group, part = ''] = key.split('.');
  if (group === 'person') return euro(figures.person.gross);
  if (group === 'statistics') {
    const found = (statistics as Record<string, string>)[part];
    if (found) return format === '€' ? euro(found) : plain(found);
  }
  if (group === 'line') {
    const line = nested(figures.lines)[part];
    if (line) return `${line.form}, Zeile\u00a0${line.line}`;
  }
  if (group === 'label') {
    const label = certificate.find(([number]) => number === part)?.[1];
    if (label) return label;
  }
  if (group === 'certificate' && certificate.some(([number]) => number === part)) return part;
  if (group === 'deadline') {
    const date = nested(figures.deadlines)[year ?? '']?.[part];
    if (date) return day(date);
  }
  let found: { value: string; unit?: string } | undefined;
  if (year === undefined && group !== 'example') {
    const [before, now] = YEARS.map((one) => ofYear(one, key));
    if (before?.value !== now?.value) throw new Error(`{${token}} differs between 2025 and 2026, so the text has to name the year`);
    found = now;
  } else {
    found = ofYear((year ?? '2026') as Year, key);
  }
  if (!found) throw new Error(`{${token}} is no figure of figures.json`);
  const unit = format ?? (found.unit === 'EUR' ? '€' : found.unit === 'percent' ? '%' : '#');
  return unit === '€' ? euro(found.value) : unit === '%' ? `${plain(found.value)}\u00a0Prozent` : plain(found.value);
}

const TOKEN = /\{([^{}]+)\}/g;

/** Puts the figures into a text. */
export const fill = (text: string) => text.replace(TOKEN, (_, token: string) => lookUp(token));

/** Every rule a text names, with its paragraph and address. */
export function rulesIn(text: string): Rule[] {
  return [...text.matchAll(TOKEN)].flatMap(([, token = '']) => {
    const [name = ''] = token.split('|');
    const [, year, key = ''] = /^(?:(\d{4}):)?(.+)$/.exec(name) ?? [];
    return ruleOf((year ?? '2026') as Year, key) ?? [];
  });
}

export const number = (year: Year, key: string): string => {
  const found = ofYear(year, key);
  if (!found) throw new Error(`${key} is no figure of ${year}`);
  return found.value;
};
export const table = (year: Year, key: string): string[] => Object.values(ruleOf(year, key)?.values ?? {});
export const certificate = figures.certificate as Array<[string, string]>;
export const samples = figures.samples;
export const formYears = figures.form_years;
