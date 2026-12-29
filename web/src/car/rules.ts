// When the correction of a company car can be worked out, and what is said when it cannot. The numbers come from
// the server; without proof there is only a tip (docs/engine/e4e-company-car.md).

import type { FactValues } from '../conditions';
import type { FieldsStep } from '../plan';

export type CarTip = 'unknown' | 'logbook' | 'payslips' | 'special' | 'flat_tax';

const ofSource = (source: string, values: FactValues) => (name: string) => values[`src.${source}.${name}`];

/** The reason why nothing is corrected, or null. */
export function carTip(source: string, values: FactValues): CarTip | null {
  const said = ofSource(source, values);
  const method = said('company_car_method');
  if (said('company_car') !== true) return null;
  if (method === 'unknown' || method === 'logbook') return method;
  if (said('company_car_payslips') === undefined) return null;
  if (method !== 'flat' && said('company_car_contract') !== true) return null;
  if (said('company_car_payslips') === false) return 'payslips';
  const special = said('company_car_special');
  if (special !== undefined && special !== 'none') return 'special';
  return Number(said('commuting_flat_taxed_reimbursement') ?? 0) > 0 ? 'flat_tax' : null;
}

/** What this step says about the car: a tip, the result, or nothing yet. */
export function carSays(step: Pick<FieldsStep, 'screen' | 'unit' | 'id'>, values: FactValues): CarTip | 'result' | null {
  if (!step.screen.startsWith('company_car')) return null;
  const tip = carTip(step.unit, values);
  if (tip) return tip;
  if (step.screen === 'company_car_days') return 'result';
  const said = ofSource(step.unit, values);
  const last = step.id.split(':')[3] === String(said('company_car_periods'));
  return step.screen === 'company_car_paid' && last && said('company_car_method') !== 'flat' ? 'result' : null;
}

/** The months with a car, all of them while no period is known. */
export function carMonths(source: string, values: FactValues): number[] {
  const said = ofSource(source, values);
  const months: number[] = [];
  for (let n = 1; n <= Number(said('company_car_periods') ?? 0); n += 1) {
    const [first, last] = [Number(said(`company_car_${n}_from`)), Number(said(`company_car_${n}_to`))];
    for (let month = first; month <= last; month += 1) months.push(month);
  }
  return months.length > 0 ? [...new Set(months)].sort((a, b) => a - b) : Array.from({ length: 12 }, (_, i) => i + 1);
}
