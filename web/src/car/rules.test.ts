import { expect, it } from 'vitest';
import { daysOf, valueOf, weekdaysIn } from './days';
import { carMonths, carSays, carTip } from './rules';

const car = (over: Record<string, boolean | string> = {}) =>
  Object.fromEntries(
    Object.entries({ company_car: true, company_car_method: 'flat', company_car_payslips: true, company_car_contract: false, company_car_special: 'none', company_car_periods: '1', ...over }).map(([k, v]) => [`src.s1.${k}`, v]),
  );
const step = (screen: string, item = '') => ({ screen, unit: 's1', id: `f:${screen}:s1${item}` });

it('gives a tip where nothing can be worked out with proof', () => {
  expect(carTip('s1', car())).toBeNull();
  expect(carTip('s1', car({ company_car: false, company_car_method: 'unknown' }))).toBeNull();
  expect(carTip('s1', car({ company_car_method: 'unknown' }))).toBe('unknown');
  expect(carTip('s1', car({ company_car_method: 'logbook' }))).toBe('logbook');
  expect(carTip('s1', car({ company_car_payslips: false }))).toBe('payslips');
  expect(carTip('s1', car({ company_car_special: 'driver' }))).toBe('special');
  expect(carTip('s1', car({ commuting_flat_taxed_reimbursement: '300.00' }))).toBe('flat_tax');
  // The employer counted the trips, and nothing is paid by the person: there is nothing to gain.
  expect(carTip('s1', car({ company_car_method: 'days', company_car_payslips: false }))).toBeNull();
});

it('shows the result on the last step about the car only', () => {
  expect(carSays(step('company_car'), car())).toBeNull();
  expect(carSays(step('company_car_days'), car())).toBe('result');
  const pays = car({ company_car_method: 'days', company_car_contract: true, company_car_periods: '2' });
  expect(carSays(step('company_car_paid', ':1'), pays)).toBeNull();
  expect(carSays(step('company_car_paid', ':2'), pays)).toBe('result');
  expect(carSays(step('commute'), car({ company_car_method: 'unknown' }))).toBeNull();
});

it('knows the months of the car', () => {
  expect(carMonths('s1', {})).toHaveLength(12);
  expect(carMonths('s1', car({ company_car_periods: '2', company_car_1_from: '2', company_car_1_to: '3', company_car_2_from: '5', company_car_2_to: '5' }))).toEqual([2, 3, 5]);
});

it('fills weekdays without holidays and keeps days in order', () => {
  // Mondays in April 2025 are 7, 14, 21 and 28; the 21st is Easter Monday.
  expect(weekdaysIn(2025, [4], 0, ['2025-04-21'])).toEqual(['2025-04-07', '2025-04-14', '2025-04-28']);
  expect(valueOf(['2025-04-14', '2025-04-07', '2025-04-14'])).toBe('2025-04-07,2025-04-14');
  expect(daysOf('none')).toEqual([]);
});
