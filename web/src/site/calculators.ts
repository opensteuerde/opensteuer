/**
 * The small calculators of the public site. Whole cents, no figure of the law in here: the page hands them over from
 * figures.json. calculators.test.ts compares every one with the engine.
 */
export type CalculatorName = 'commute' | 'home_office' | 'laundry' | 'travel' | 'household' | 'childcare' | 'illness';
/** Numbers are whole; a choice is the value of its option. */
export type Inputs = Record<string, string>;
/** Amounts in cents, rates in percent, keyed by the page. */
export type Params = Record<string, number>;

const whole = (value: string | undefined) => (/^\d{1,7}$/.test(value ?? '') ? Number(value) : 0);
const of = (params: Params, key: string): number => {
  const value = params[key];
  if (value === undefined) throw new Error(`No figure "${key}"`);
  return value;
};
/** A share in percent; what is smaller than a cent falls away. */
const share = (cents: number, percent: number) => Math.trunc((cents * percent) / 100);

const calculate: Record<CalculatorName, (at: (name: string) => number, params: Params, inputs: Inputs) => number> = {
  commute: (at, p, { year, by }) => {
    const first = of(p, `${year}.first`);
    const near = Math.min(at('km'), of(p, `${year}.until`));
    const far = Math.max(0, at('km') - of(p, `${year}.until`));
    const sum = at('days') * (near * first + far * of(p, `${year}.further`));
    return by === 'car' ? sum : Math.min(sum, of(p, 'cap'));
  },
  home_office: (at, p) => Math.min(at('days'), of(p, 'days')) * of(p, 'rate'),
  // The weight of a load is given in tenths of a kilogram, so the product stays whole.
  laundry: (at, p, { fill, household, dryer }) => (at('loads') * at('weeks') * of(p, `fill.${fill}`) * (of(p, `wash.${household}`) + (dryer === 'none' ? 0 : of(p, `${dryer}.${household}`)))) / 10,
  travel: (at, p) => at('km') * of(p, 'km') + at('partial') * of(p, 'partial') + at('full') * of(p, 'full'),
  household: (at, p) => Math.min(share(at('craftsmen') * 100, of(p, 'rate')), of(p, 'craftsmen')) + Math.min(share(at('services') * 100, of(p, 'rate')), of(p, 'services')),
  childcare: (at, p) => Math.min(share(at('costs') * 100, of(p, 'rate')), of(p, 'cap')) * Math.max(1, at('children')),
  illness: (at, p, { family }) => {
    const income = at('income') * 100;
    const [low, high] = [of(p, 'limit.0'), of(p, 'limit.1')];
    const parts = [Math.min(income, low), Math.max(0, Math.min(income, high) - low), Math.max(0, income - high)];
    return Math.max(0, at('costs') * 100 - parts.reduce((sum, part, i) => sum + share(part, of(p, `${family}.${i}`)), 0));
  },
};

/** The result in cents. */
export const compute = (name: CalculatorName, inputs: Inputs, params: Params): number => calculate[name]((field) => whole(inputs[field]), params, inputs);

/** `212800` as `2.128,00 €`. */
export function formatCents(cents: number): string {
  const digits = String(cents).padStart(3, '0');
  return `${digits.slice(0, -2).replace(/\B(?=(\d{3})+$)/g, '.')},${digits.slice(-2)}\u00a0€`;
}
