# E3o: remaining lines of the employment annexes

Years 2025 and 2026. Read on 22.12.2026: §§ 3 Nr. 26, 26a, 26b, 3c, 9, 9a, 19, 32b, 34, 46 EStG and
§ 5 BRKG on gesetze-im-internet.de, the versions valid in 2025 on buzer.de; LStR and LStH 2025 on §§ 9, 19 and 34; BMF
18.11.2021 (distance allowances), BMF 19.08.2013 (service pensions, Rz. 180 to 185); the official guides to Anlage N
and N-Doppelte Haushaltsführung 2025; the BMF templates of the wage tax certificate 2025 and 2026.

Parameters in `regeln/<year>/employment.yaml`, the same in both years, all `checked: true`: `motorcycle_travel_rate`
0.20, `driver_night_lump_sum` 9, `actual_travel_costs_disability_degree` 70, `..._degree_mark_g` 50.

## 1. Wage replacement benefits (`nodes/progression.py`; § 32b)

`benefit_employer` (certificate Nr. 15, per employer) and `benefit_foreign` (EU, EEA, Switzerland, per person) join the
other benefits. They raise the rate, not the taxable income. The sum with other progression income above 410 EUR makes
a return mandatory (§ 46 Abs. 2 Nr. 1). Lines: N 20 and ESt 1 A 36.

## 2. Side job as an employee (`nodes/side_job.py`; § 3 Nr. 26, 26a, 26b)

Per kind (instructor or carer, honorary work):

- `left = max(0, allowance - paid tax free by an employer)`; allowances 3,000 and 840 (2025), 3,300 and 960 (2026)
- `exempt = min(pay, left)`, 0 if the conditions are not met
- pay on a certificate: wages minus `exempt`; pay without a certificate: wages plus `pay - exempt`
- costs count as far as they exceed `exempt` (§ 3 Nr. 26 Satz 2)

The allowance exists once per person. Self-employed volunteer income of the same kind (guardians share the instructor
limit) uses the same amount: together within the limit both are free, above it the split is refused. Line: N 19.

## 3. Way to work (`nodes/employment.py`, `nodes/_actual_travel.py`)

`costs = max(0, max(allowance, tickets or actual costs) + ferries and flights - subsidies)`

| Item | Formula | Citation |
|---|---|---|
| Actual costs with a disability | car kilometres one way x 2 x 0.30 (or proven rate), x 4 if somebody else drives and returns empty, plus parking and other costs, plus tickets; degree 70, or 50 with mark G | § 9 Abs. 2 Satz 3; R 9.10 Abs. 3 LStR |
| Ferries, flights | proven cost, their route is not part of the distance | § 9 Abs. 1 Satz 3 Nr. 4 Satz 3; BMF 18.11.2021 Rz. 22 |
| Subsidies | tax free (certificate Nr. 17), taxed at a flat rate (Nr. 18), employment agency | § 40 Abs. 2 Satz 3, § 3c Abs. 1 |

Subsidies now also reduce tickets, which are entered in full. The choice between allowance and actual costs is made once
per job and year. Car tolls belong to the allowance (H 9.10), only tolls of a ferry count.

## 4. Professional drivers (§ 9 Abs. 1 Satz 3 Nr. 5b)

`9 EUR x days` with a night in the vehicle and a meal allowance, in both years, on top of the meal allowances and instead
of actual costs of the night. At most as many days as meal days in Germany and abroad. The same questions work for
businesses (§ 4 Abs. 10). Line: N 70.

## 5. Double household (`nodes/work_expenses.py`)

- Trips home: `max(allowance, tickets, actual costs with a disability) + flights and ferries`. Trips by a car of the
  employer do not count (Nr. 5 Satz 8). One trip per week stays the limit (Nr. 5 Satz 5).
- First and last trip like a work trip: car 0.30, motorcycle 0.20, each or the proven rate, plus tickets (R 9.11 Abs. 6).
- `second_home_commute_instead`: all trips are claimed as way to work, so the double household has no trip, meal or
  accommodation costs (R 9.11 Abs. 5 Satz 2).
- A work trip to the same place right before uses up days of the three months for meals (§ 9 Abs. 4a Satz 13).

Lines: N-Doppelte Haushaltsführung 11, 12, 15, 20, 21.

## 6. Service pensions (`nodes/service_pensions.py`; § 19 Abs. 2, § 34)

- One-off payments (death grants, lump sums) and payments for several years are part of the pension of the year. They get
  the relief without twelfths; the highest of the maximum amounts limits all of them (BMF 19.08.2013, Rz. 182 to 185).
- Payments for several years follow the five-year rule if they are concentrated in the year. Relief and lump sum
  reduce the ordinary pension first (assumption, by analogy to H 34.4 LStH).
- Costs replace the lump sum of 102 EUR if they are higher.
- Fix of E3d: months without payment now also reduce a relief below the maximum (§ 19 Abs. 2 Satz 12). Before, the relief
  was too high in that case.

Lines: N 15, 16, 78.

## 7. NotSupported

| Code | Case |
|---|---|
| `disability_costs_not_met` | actual costs without the degree or mark |
| `disability_costs_part_of_year` | disability begins or ends within the year |
| `side_job_allowance_split` | wages and self-employed volunteer income above one allowance |
| `side_job_pay_not_in_wages` | pay said to be on a certificate, but higher than its wages |
| `volunteer_as_employee` | side job as employee stated, no pay entered |
| `driver_days_too_many` | more driver days than days with a meal allowance |
| `service_pension_special_too_high` | one-off payments above the pension of the certificate |

Existing refusals also cover: a work trip before plus meal days above the three months, and the mobility premium together
with trip details.

## 8. Assumptions

- Taxed side-job pay without a certificate is not side income under § 46 Abs. 2 Nr. 1, because it is subject to wage tax.
- Somebody without an employer in the case gets Anlage N for the side-job pay (`also_with` in the form register, E3n).
- Anlage N: with a proven rate per kilometre the costs go to line 64 as a sum.

## 9. Catalogue entries: topic and screen

| Keys | Topic / screen |
|---|---|
| `src.benefit_employer` | employment / cert_b |
| `tp.benefit_foreign` | benefits / benefits |
| `src.commuting_flat_taxed_reimbursement`, `commuting_special` (yes/no) | commute / commute |
| `src.commuting_ferry_costs`, `_agency_subsidy`, `_disability_costs`, `_disability_all_year`, `_empty_trips`, `_car_rate`, `_other_costs` | commute / commute_special |
| `src.travel_driver` (yes/no), `travel_driver_days` | travel / travel_days |
| `src.second_home_commute_instead` | double_household / dhh |
| `src.second_home_own_trips`, `second_home_trip_details` (yes/no) | double_household / dhh_trips |
| `src.second_home_tickets`, `_flight_costs`, `_first_last_tickets`, `_motorcycle_km`, `_motorcycle_rate`, `_car_rate`, `_disability_costs`, `_disability_all_year`, `_car_km` | double_household / dhh_trips_more |
| `src.second_home_prior_trip`, `_prior_trip_days` | double_household / dhh_meals |
| `src.service_pension_costs`, `service_pension_one_off` (yes/no) | civil_servant / service_pension |
| `src.service_pension_special`, `_multi_year`, `_one_off_start_year`, `_concentrated`, `_multi_year_costs` | civil_servant / service_pension_more |
| `tp.side_job_instructor_pay`, `_instructor_costs`, `side_job_honorary_pay`, `_honorary_costs`, `side_job_on_certificate` | volunteer / volunteer_wages |

## 10. Tests

`pakete/steuerkern/tests/test_nodes_e3o.py`, calculations in the comments: short-time work benefit, trainer of a club with
a partly used allowance, truck driver with lump sum and meal allowances, severely disabled employee with actual car costs,
ferry (BMF example 9), trips home, death grant (BMF Rz. 183), arrears.
