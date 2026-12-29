# E4e: company car of an employee

An employer taxes the private use of a company car with the wage: 1 % of the list price a month for private trips and
0.03 % per kilometre and month for the way to work. The second rate stands for 15 trips a month. Who drives less, or pays
for the car, was taxed too much and gets it back only with the return.

Main source: BMF 03.03.2022, IV C 5 - S 2334/21/10004 :001, BStBl I 2022 S. 232 ("the letter"; for all open cases, Rn. 69),
§ 8 Abs. 2 Satz 2 to 5 and § 40 Abs. 2, 3 EStG, all read on 22.12.2026. The ministry's server did not answer, so the text of
the letter was read in a published copy. Numbers: `regeln/<year>/employment.yaml`, `company_car_*`.

## Rules

| Rule | Where |
|---|---|
| 0.002 % per kilometre and trip instead of 0.03 % per kilometre and month, one trip a day | Rn. 13 |
| At most 180 days a year; if there are more, the first ones in the order of the calendar count | Rn. 13 Buchst. c |
| The change holds for the whole year and for all company cars; the return may differ from the payslips | Rn. 13 Buchst. g |
| The days with their dates and the amounts of the employer have to be shown | Rn. 13 Buchst. g |
| What the employee has to pay by contract lowers the benefit, at most to zero. The rest is no work expense | Rn. 52 to 56 |
| Tolls, ferries and parking are no costs of the car. Contract, receipts and the kilometres of the year have to be shown | Rn. 32, 64 |
| The allowance for the way to work stays | § 9 Abs. 1 Satz 3 Nr. 4 EStG |
| Kilometres of the own car on business trips do not count while a company car was available | BFH 21.01.2026, VI R 30/24; `docs/app/e4d-trips.md` |
| Form: the lower gross wage goes into line 5 of Anlage N, a "1" into line 10 (Kz 197) | Anlage N 2023, 2024 and 2025, guide 2023 and 2024 |

## How it is computed

`company_car_reduction` (`steuerkern/nodes/company_car.py`, taxpayer) is the amount by which `wages` is lower than the
certificates. The list price is never asked: the monthly amount on the payslip contains it, for electric cars already reduced
(BMF 05.11.2021). One trip is the share 0.002 / 0.03 of the monthly amount. The amount for the trips is rounded up to the
cent, so the correction never is too high.

- The change to single trips is made only if every employer with the monthly rate can be corrected, and only if it pays off.
- The two amounts of a payslip say how far the way is: 0.03 × kilometres × the 1 % amount. If that differs by more than one
  kilometre from the way in the answers, one of them was misread and the case is refused (`company_car_amounts`).
- Example: list price 40,000 €, 20 km. Taxed for the way: 12 × 240 € = 2,880 €. 80 trips: 80 × 16 € = 1,280 €. The wage is
  1,600 € lower.

## What changes no number

Nothing is corrected, and the page gives the reason as a tip:

- the person does not find the amounts, or has no payslips for all months;
- a logbook. It counts only for the whole year and the car, and then the employer has used the real trips already;
- several cars at the same time, a car shared with colleagues, a driver, two homes or park and ride (`SPECIAL`);
- a flat tax of the employer for the way (§ 40 Abs. 2 EStG, box or Nr. 18 of the certificate): which part of the lower
  benefit it covered is not settled;
- no first place of work. Then there is no taxed way to work, and the answer is "nothing about the way".

Refused: contradicting months, days outside of them, a benefit above the wage, and more than 180 trips over the cars of two
employers, for which there is no rule.

Left out: electricity charged at home (new rules from 2026, whose full text could not be read) and payments towards the purchase
price (Rn. 65, 66). The help of the question says so.

## Questions and pages

One question for every employee, right after the wage certificate: "Hattest du einen Firmenwagen?". Everything else follows
only after a yes. It is the same answer (`src.*.company_car`) the business trips need, so nobody is asked twice; a changed
answer recalculates the trips (`trip_api.follow_company_car`).
Every year asks again: an old no would hide a saving, and an old yes would leave out kilometres of the own car.

`POST /assessments/{id}/company-car/{source}` works out what the answers in the form bring, stores nothing, and returns the
tax saved compared with the certificates as they are. `web/src/car/` holds the calendar of the days, the panel "Das spart
dir" and the page for the tax office (`/fall/:id/firmenwagen/:source`) with the calculation and every date. The days are
stored as ISO dates (type `days`); they can also be taken from a calendar file (`docs/app/e4c-calendar-import.md`).
