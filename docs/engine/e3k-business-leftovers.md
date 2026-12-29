# E3k: business cars, flat expense rates and business leftovers

Years 2025 and 2026; continues [e3g-business.md](e3g-business.md). Read on
22.12.2026: §§ 4, 6, 7, 7g, 15, 18, 34, 34a, 35, 52 EStG and §§ 10, 12, 15a UStG on gesetze-im-internet.de; the
versions of § 6 (28.03.2024, 19.07.2025), § 7, § 34a (19.07.2025) and § 4 (01.01.2026) in the comparisons on
buzer.de; the BMF letters below in the official handbooks (EStH 2025, LStH 2026, USt-Handbuch 2024, the newest
found). The form Anlage EÜR/SZ 2025 and its instructions were read in a copy that is not on a ministry site.
Parameters: `regeln/<year>/business.yaml`, block E3k, all `checked: true`; all values are the same for 2025 and
2026. The commuting rates differ and come from `employment.yaml`.

## 1. Business cars (`nodes/business_cars.py`, `nodes/_business_cars.py`)

All costs stay deducted in full; what falls on private use is added, what falls on commuting is taken out.
`eur_cars` cars; `P` = list price that counts, cut to full 100 EUR; `m` private months, `cm` commuting months,
`km` distance.

| Item | Formula | Citation |
|---|---|---|
| 1 percent rule | `P x 1 % x m`, only above 50 % business use (commuting and family trips count as business) | § 6 Abs. 1 Nr. 4 Satz 2; BMF 18.11.2009 |
| Commuting | `P x 0.03 % x km x cm` is taken out, the commuting allowance is deducted | § 4 Abs. 5 Satz 1 Nr. 6 |
| Family trips | `P x 0.002 % x km x trips` is taken out, the allowance is deducted | same |
| Cost cap | commuting and family part at most the costs of the car, private use at most the rest | BMF 18.11.2009, Rn. 18 to 20 |
| Costs of the car | running costs + interest + (depreciation + lease) x share; without special depreciation and remaining value | Rn. 32; BMF 05.11.2021 |
| Logbook | costs x private km / all km; commuting and family km in the same way | § 6 Abs. 1 Nr. 4 Satz 3 |
| Estimate | the same formula, only up to 50 % business use | § 6 Abs. 1 Nr. 4 Satz 1; Rn. 31 |
| Electric, bought from 2019 | 1/4 up to 60,000 EUR (to 12/2023), 70,000 (01/2024 to 06/2025), 100,000 (from 07/2025), else 1/2 | Satz 2 Nr. 2 to 5, § 52 Abs. 12 |
| Plug-in hybrid | 1/2 at 50 g CO2 or 40 km (from 2019), 60 km (2022), 80 km (2025), else full | same |
| Battery reduction | bought to 2022 without a fraction: kWh x rate, capped, by year of first registration | Satz 2 Nr. 1 |
| VAT, 1 percent rule | `list price x 1 % x m x 80 % x 19 %`, without the reductions for electric cars | UStAE 15.23 Abs. 5 |
| VAT, else | private share x (costs with input VAT + purchase price / 60 per month for five years) x 19 % | same, § 10 Abs. 4 UStG |

"Else" also covers the cost cap and a purchase without input VAT. A small business has no VAT here. The VAT is a
receipt (§ 12 Nr. 3 EStG); its payment is an expense when paid. `business_car_other_method` shows how much lower
the profit would be with the other method where the facts for both exist. § 7g: with the 1 percent rule or an
estimate, or above 10 % private use in the logbook, the deduction, reduction and special depreciation are refused.

Sale of a car written off under § 7 Abs. 2a: depreciation of the year and remaining value together are the book
value of 1 January, so the profit is certain without knowing the split.

## 2. Flat expense rates (`nodes/flat_expenses.py`; EStH H 18.2; BMF 06.04.2023, BStBl I S. 669, 671)

| Activity | Formula |
|---|---|
| main work as writer or journalist | `min(30 % x receipts, 3,600)` |
| side job: science, art, writing, teaching, examining | `min(25 % x receipts, 900)`, one cap for all side jobs |
| childminder | per child `400 x min(hours, 40) / 40 x (months + days / 20)`, free places `50 x (months - days / 20)`; at most the receipts |

The rate replaces all actual expenses, never both. `flat_expense_advantage` = rate minus actual expenses.

## 3. Withdrawal rule (`nodes/withdrawal_rule.py`; § 4 Abs. 4a; BMF 02.11.2018; Anlage SZ)

`over = withdrawals - contributions - profit + earlier over-withdrawals`; `surplus` = all withdrawals minus all
contributions; `add back = min(6 % x max(0, min(over, surplus)), other interest - 2,050)`. The profit is
`cash_surplus` minus `nondeductible_expenses` (30 % of meals, gifts above the limit, commuting costs minus
allowance) plus the result of a sale of the business. Withdrawals include `eur_private_use`, the private use of
cars and its VAT. Asked only above 2,050 EUR of other interest.

## 4. Buildings and assets from private property (`nodes/assets.py`)

Building: `cost x rate x months / 12`, at most the book value; 3 % business building (application after 31.03.1985),
other buildings 3 % (finished from 2023), 2 % (1925 to 2022), 2.5 % (before) (§ 7 Abs. 4 Satz 1).

Contribution (§ 6 Abs. 1 Nr. 5, § 7 Abs. 1 Satz 5; BMF 27.10.2010), `V` value on that day, `C` original cost, `D`
earlier depreciation: bought within three years: `min(V, C - D)`. Never used for income: `V`. Used for income: base
`V - D` if `V >= C`, `C - D` if `C - D <= V < C`, else `V`; the difference between value and base counts at the sale.

## 5. § 34 and § 35 (`nodes/_reduced_rate.py`, `nodes/disposal.py`, `nodes/business.py`)

- Five-year rule and reduced rate in one year: EStR R 34.2 Abs. 2, computed as in EStH H 34.2, example 5 (a test
  reproduces the 70,172 EUR printed there).
- Gain above 5,000,000 EUR: the part up to the limit gets the reduced rate, the rest the five-year rule (§ 34 Abs. 3
  Satz 1 "Teil", Satz 3 "vorbehaltlich des Absatzes 1").
- § 35: gains and losses are netted per person and kind of income, never between kinds or spouses; base amounts of
  a person without positive commercial income are left out; disposal results count in the denominator only (BMF
  03.11.2016, Rn. 10, 16).

## 6. NotSupported

| Case | Reason |
|---|---|
| § 34a (claim, start check `retained_profit`) | needs a balance sheet (§ 34a Abs. 2) and the findings of earlier years |
| reserves §§ 6b, 6c; output-based or extraordinary depreciation (`eur_special_items`) | state of the reserve and later depreciation are not modelled |
| reversal of § 7g (`eur_special_items`, broken use condition, `eur_iab_expiring`) | changes the return of an earlier year (§ 7g Abs. 3, 4) |
| part of a business, sale against a pension or instalments (`disposal_special`) | needs values that are not asked for |
| interest from 3,000,000 EUR | interest barrier § 4h |
| building begun or bought by contract before 2001 | version of § 7 Abs. 4 of 31.12.2000 not read |
| building with a proven shorter life or § 7 Abs. 5a | needs proof or another method |
| business sold with a § 7 Abs. 2a car | split of the year between current profit and gain not stated |
| logbook, or 1 percent rule near the cost cap, in the year a § 7 Abs. 2a car is sold | depreciation of that year alone not stated |
| 1 percent rule up to 50 %, estimate above 50 % business use | not allowed |
| declining, § 7 Abs. 2a or § 7g for assets from private property | not bought or made by the business |
| flat expense rate with regular VAT, a sale of assets, § 7g or a car used privately | not described in the letters |
| five-year rule and reduced rate with progression income or a negative rest of the income | no computation published for the combination, or the order of the losses is open (R 34.1 Abs. 1 Satz 4) |
| tickets together with a business car; other rest of `eur_special_items` | see e3g |

## 7. Assumptions

- The commuting allowance is deducted in full even if the flat commuting costs are lower (lines 72 and 73 of the
  form; § 4 Abs. 5 Satz 1 Nr. 6 Satz 2). Satz 3 alone could be read as "no extra deduction".
- One business car per month for commuting (Rn. 9); the cost cap is applied per car.
- With the 1 percent rule 90 % business use counts as not proven for § 7g.
- VAT on the private use belongs to the year of the use; the purchase price counts from the purchase month to the
  month of the sale.
- Writers: the cap counts once per person. The rates use receipts without private use.
- With the flat rate chosen, home office days of this source do not use up the shared 210 days.

## 8. Catalogue entries: intended topic and screen

All belong to business and self-employed sources with cash accounting; topic group `job`.

| Entries | topic | screen |
|---|---|---|
| `eur_commute_business_car`, `eur_family_business_car`, `eur_cars` | `business_mobility` | `business_mobility` |
| `eur_car_{n}_asset`, `_list_price`, `_fuel`, `_mostly_business`, `_method` | `business_mobility` | `business_car` |
| `eur_car_{n}_acquired`, `_electric_range`, `_co2`, `_battery_kwh`, `_registration_year` (not for `fuel = combustion`) | `business_mobility` | `business_car_electric` |
| `eur_car_{n}_running_costs`, `_lease_costs`, `_interest`, `_costs_with_vat` | `business_mobility` | `business_car_costs` |
| `eur_car_{n}_private_months`, `_commute_months`, `_family_trips` | `business_mobility` | `business_car_use` |
| `eur_car_{n}_total_km`, `_private_km`, `_commute_driven_km`, `_family_driven_km` | `business_mobility` | `business_car_km` |
| `eur_flat_activity`, `eur_flat_conditions_met`, `eur_flat_use` | `business` | `business_flat_rate` |
| `eur_care_children`, `eur_care_free_months`, `eur_care_free_occupied_days` | `business` | `business_childcare` |
| `eur_care_child_{n}_hours`, `_months`, `_days` | `business` | `business_childcare_child` |
| `eur_withdrawals`, `eur_contributions`, `eur_over_withdrawals_prior`, `eur_withdrawals_prior`, `eur_contributions_prior` | `business` | `business_withdrawals` |
| `eur_asset_{n}_building_class`, `_from_private` | `business_assets` | `asset` |
| `eur_asset_{n}_original_cost`, `_prior_depreciation`, `_used_for_income`, `_within_three_years` | `business_assets` | `asset_from_private` |
