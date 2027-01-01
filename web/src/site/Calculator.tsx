/** The form of a small calculator. It is written at build time and stays switched off until page.ts can answer. */
import { compute, formatCents, type CalculatorName, type Inputs, type Params } from './calculators';
import { fill, number, YEARS } from './figures';

type NumberField = { name: string; label: string; unit: string; start: string; max: string; hint?: string };
type ChoiceField = { name: string; label: string; options: Array<[value: string, label: string]>; start: string };
type Form = {
  title: string;
  fields: Array<NumberField | ChoiceField>;
  result: string;
  params: () => Params;
  /** Depends on whether the result is above the lump sum everybody gets for work. */
  below?: string;
  above?: string;
};

const cents = (key: string, year: '2025' | '2026' = '2026') => {
  const [whole = '', fraction = ''] = number(year, key).split('.');
  return Number(whole + fraction.padEnd(2, '0').slice(0, 2));
};
const count = (key: string, year: '2025' | '2026' = '2026') => Number(number(year, key));
const LUMP = {
  below: 'Das Finanzamt zieht für die Arbeit sowieso {employment.employee_lump_sum} ab. Erst mit weiteren Kosten, die darüber hinausgehen, sparst du Steuern.',
  above: 'Das ist mehr als der Pauschbetrag von {employment.employee_lump_sum}. Was darüber liegt, senkt deine Steuer.',
};
const people: Array<[string, string]> = [
  ['1', 'eine Person'],
  ['2', 'zwei'],
  ['3', 'drei'],
  ['4', 'vier oder mehr'],
];
const FAMILIES = ['no_children_basic', 'no_children_splitting', 'one_or_two_children', 'three_or_more_children'] as const;

export const FORMS: Record<CalculatorName, Form> = {
  commute: {
    title: 'Deine Pendlerpauschale',
    fields: [
      { name: 'year', label: 'Jahr', options: [...YEARS].reverse().map((year) => [year, year]), start: '2026' },
      { name: 'km', label: 'Einfacher Weg', unit: 'km', start: '15', max: '999', hint: 'Nur volle Kilometer' },
      { name: 'days', label: 'Tage vor Ort', unit: 'Tage', start: '180', max: '366' },
      { name: 'by', label: 'Womit fährst du?', options: [['car', 'Eigenes Auto'], ['other', 'Etwas anderes']], start: 'car' },
    ],
    result: 'Pendlerpauschale',
    params: () => ({
      cap: cents('employment.commuting_allowance_cap'),
      ...Object.fromEntries(
        YEARS.flatMap((year) => {
          const until = count('derived.commute_first_until', year);
          const first = cents('employment.commuting_allowance_tiers.1', year);
          return [[`${year}.until`, until], [`${year}.first`, first], [`${year}.further`, until ? cents(`employment.commuting_allowance_tiers.${until + 1}`, year) : first]];
        }),
      ),
    }),
    ...LUMP,
  },
  home_office: {
    title: 'Deine Homeoffice-Pauschale',
    fields: [{ name: 'days', label: 'Tage zu Hause', unit: 'Tage', start: '90', max: '366' }],
    result: 'Homeoffice-Pauschale',
    params: () => ({ rate: cents('employment.home_office_daily_rate'), days: count('employment.home_office_max_days') }),
    ...LUMP,
  },
  laundry: {
    title: 'Deine Waschkosten',
    fields: [
      { name: 'loads', label: 'Wäschen in der Woche', unit: 'mal', start: '1', max: '14' },
      { name: 'weeks', label: 'Wochen mit Arbeit', unit: 'Wochen', start: '44', max: '53' },
      { name: 'fill', label: 'Arbeitskleidung je Wäsche', options: [['few', 'ein paar Teile'], ['half', 'halbe Trommel'], ['full', 'volle Trommel']], start: 'half' },
      { name: 'household', label: 'Menschen im Haushalt', options: people, start: '2' },
      { name: 'dryer', label: 'Trockner', options: [['none', 'keiner'], ['vented', 'mit Abluft'], ['condenser', 'mit Kondensator']], start: 'none' },
    ],
    result: 'Waschkosten im Jahr',
    params: () => ({
      ...Object.fromEntries(['few', 'half', 'full'].map((size) => [`fill.${size}`, cents(`laundry.load_${size}`) / 10])),
      ...Object.fromEntries(people.flatMap(([size]) => [[`wash.${size}`, cents(`laundry.colour_wash.${size}`)], [`vented.${size}`, cents(`laundry.vented_dryer.${size}`)], [`condenser.${size}`, cents(`laundry.condenser_dryer.${size}`)]])),
    }),
    ...LUMP,
  },
  travel: {
    title: 'Deine Dienstreisen in Deutschland',
    fields: [
      { name: 'km', label: 'Mit dem eigenen Auto gefahren', unit: 'km', start: '400', max: '99999' },
      { name: 'partial', label: 'Tage mit mehr als {guide.meal_absence_hours} Stunden, Anreise und Abreise', unit: 'Tage', start: '4', max: '366' },
      { name: 'full', label: 'Ganze Tage unterwegs', unit: 'Tage', start: '0', max: '366' },
    ],
    result: 'Fahrt und Verpflegung',
    params: () => ({ km: cents('employment.business_travel_car_rate'), partial: cents('employment.meal_allowance_partial_day'), full: cents('employment.meal_allowance_full_day') }),
    ...LUMP,
  },
  household: {
    title: 'So viel geht von deiner Steuer ab',
    fields: [
      { name: 'craftsmen', label: 'Handwerker, nur Arbeit und Anfahrt', unit: '€', start: '800', max: '99999' },
      { name: 'services', label: 'Putzhilfe, Garten, Hausmeister', unit: '€', start: '300', max: '99999' },
    ],
    result: 'Weniger Steuer',
    params: () => ({ rate: count('reductions.household_reduction_rate'), craftsmen: cents('reductions.craftsmen_cap'), services: cents('reductions.household_services_cap') }),
  },
  childcare: {
    title: 'Deine Betreuungskosten',
    fields: [
      { name: 'costs', label: 'Kosten im Jahr für ein Kind, ohne Essen', unit: '€', start: '2400', max: '99999' },
      { name: 'children', label: 'Kinder mit diesen Kosten', unit: 'Kinder', start: '1', max: '9' },
    ],
    result: 'Absetzbar',
    params: () => ({ rate: count('derived.childcare_percent'), cap: cents('special-expenses.childcare_cap_per_child') }),
  },
  illness: {
    title: 'Kommst du über die Grenze?',
    fields: [
      { name: 'income', label: 'Einkünfte im Jahr', unit: '€', start: '38000', max: '9999999', hint: 'Bei Angestellten: brutto minus Werbungskosten' },
      { name: 'costs', label: 'Selbst bezahlte Krankheitskosten', unit: '€', start: '2500', max: '999999' },
      { name: 'family', label: 'Familie', options: [[FAMILIES[0], 'allein, keine Kinder'], [FAMILIES[1], 'Paar, keine Kinder'], [FAMILIES[2], 'ein Kind oder zwei'], [FAMILIES[3], 'drei oder mehr']], start: FAMILIES[0] },
    ],
    result: 'Absetzbar',
    params: () => ({
      'limit.0': cents('burdens.reasonable_burden_income_thresholds.0'),
      'limit.1': cents('burdens.reasonable_burden_income_thresholds.1'),
      ...Object.fromEntries(FAMILIES.flatMap((family) => [0, 1, 2].map((i) => [`${family}.${i}`, count(`burdens.reasonable_burden_rates.${family}.${i}`)]))),
    }),
  },
};

export function Calculator({ name }: { name: CalculatorName }) {
  const form = FORMS[name];
  const params = form.params();
  const start: Inputs = Object.fromEntries(form.fields.map((field) => [field.name, field.start]));
  const result = compute(name, start, params);
  const lump = form.below ? cents('employment.employee_lump_sum') : undefined;
  return (
    <form className="st-calc" data-calculator={name} data-params={JSON.stringify(params)} data-lump={lump} aria-labelledby="rechner">
      <h2 id="rechner">{form.title}</h2>
      <fieldset disabled>
        {form.fields.map((field) =>
          'options' in field ? (
            <div key={field.name} role="radiogroup" aria-label={field.label} className="st-choice">
              <span>{field.label}</span>
              <div>
                {field.options.map(([value, label]) => (
                  <label key={value}>
                    <input type="radio" name={field.name} value={value} defaultChecked={value === field.start} />
                    <span>{label}</span>
                  </label>
                ))}
              </div>
            </div>
          ) : (
            <label key={field.name} className="st-number">
              <span>{fill(field.label)}</span>
              {field.hint && <small>{field.hint}</small>}
              <span>
                <input name={field.name} inputMode="numeric" pattern="[0-9]*" maxLength={field.max.length} data-max={field.max} defaultValue={field.start} autoComplete="off" />
                <i>{field.unit}</i>
              </span>
            </label>
          ),
        )}
      </fieldset>
      <p className="st-calc-result" role="status">
        <span>{form.result}</span>
        <strong>{formatCents(result)}</strong>
        {form.below && form.above && lump !== undefined && (
          <>
            <small data-below hidden={result > lump}>{fill(form.below)}</small>
            <small data-above hidden={result <= lump}>{fill(form.above)}</small>
          </>
        )}
      </p>
      <noscript>
        <p>Zum Rechnen braucht diese Stelle JavaScript. Das Beispiel oben geht auch ohne.</p>
      </noscript>
    </form>
  );
}
