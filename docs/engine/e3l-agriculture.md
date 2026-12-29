# E3l: agriculture, forestry and rare reductions

Years 2025 and 2026. Read on 22.12.2026: §§ 4a, 7h, 7i, 10e to 10g, 11a, 11b, 13, 13a (Anlage 1a),
14, 14a, 32c, 34b, 35b EStG, §§ 8c, 51, 68 EStDV and §§ 1, 9, 10 FZulG on gesetze-im-internet.de; the version history
of the EStG paragraphs on buzer.de (no value changed between 2025 and 2026); the EStR and EStH 2025; BMF 10.11.2015
on § 13a with the change of 04.01.2023; BFH 13.03.2018, IX R 23/17 and 28.11.2023, X R 20/21. BMF 04.09.2025 on
§ 32c was read in a copy that is not on a ministry site. Parameters: `regeln/<year>/agriculture.yaml` and
`regeln/<year>/rare-reductions.yaml`, all `checked: true`.

## 1. Profit of a farm (`nodes/agriculture.py`)

One source of kind `agriculture` per farm. `farm_years` items hold the financial years that touch the calendar year.

| Item | Formula | Citation |
|---|---|---|
| Split | profit x months in the calendar year / months of the financial year; July 6 + 6, May 4 + 8, October 9 + 3, September 8 + 4, calendar year 12, other: stated months | § 4a Abs. 2 Nr. 1; § 8c EStDV |
| Typed profit | `farm_year_{n}_profit`; a share from a finding: calendar year, already split | § 13 Abs. 1 |
| Cash accounting | node `cash_profit`, calendar year only | § 4 Abs. 3 |
| Average rates, limits | 20 ha, 50 animal units, 50 ha forest, 15 special uses, not for pure forest | § 13a Abs. 1 |
| Average rates, fixed part | `(350 x ha + 300 x (units - 25) + 1,000 x special uses above column 3) x months / 12` | § 13a Abs. 4, 6; Anlage 1a; BMF Rn. 29 |
| Average rates, forest | felled wood x 45 % + standing wood x 80 % - replanting and book value + other forest result | § 13a Abs. 5, § 51 EStDV |
| Average rates, rest | other special uses, special gains, 40 % of commercial receipts, rent and capital receipts in full | § 13a Abs. 3, 6, 7 |
| Sale | gain as for a business, in the calendar year of the sale; allowance § 16 Abs. 4, § 34 Abs. 1 or 3 | § 14, § 4a Abs. 2 Nr. 1 Satz 2 |
| Allowance | `min(900, income)` up to 30,700 EUR sum of income; joint 1,800 and 61,400, spouses' farms added first | § 13 Abs. 3; H 13.1 |

`agriculture_income` counts in: sum of income and losses (§ 10d), old-age relief (before the allowance, R 24a Abs. 1),
side income of § 46 (after the allowance), the denominator of § 35, the split of church tax between spouses, and `partial_income_adjustment` for church tax.
Sale gains and `profit_extraordinary` reach the five-year rule. Foreign farm income in the EU/EEA has no
progression (e3h).

## 2. Damaged wood (`nodes/forestry.py`; § 34b)

Per farm and financial year: income of all wood `I`, volume `V`, extraordinary volume `X`, yield rate `N` (fixed rate;
else 5 per hectare up to 50 ha, R 34b.6 Abs. 3; else no limit, R 34b.4 Abs. 2). Half rate: `I x min(X, N) / V`;
quarter rate: `I x (X - N) / V`; then the split of the financial year. With average rates `I` comes from § 51 EStDV.
Partnerships enter the amounts of the finding. No reduced rate if the sum of the year is not positive.

Tax: average rate = tariff tax on (taxable + progression income) / that base, percent cut to four decimals (R 34b.4
Abs. 1); wood income at 50 % and 25 % of it, the rest at the tariff. The tests reproduce the EStH examples.

## 3. Tariff smoothing (§ 32c)

Granted only in the assessments 2025 and 2028 (periods 2023 to 2025 and 2026 to 2028), on application. 2026: always 0.
2025: asked (`hh.tariff_smoothing`) and refused.

## 4. Monuments and cultural assets (`nodes/monuments.py`)

| Item | Formula | Citation |
|---|---|---|
| Rented building | certified cost x 9 % for 8 years, then 7 % for 4 years, from the year of completion | § 7h Abs. 1, § 7i Abs. 1 |
| Sale of it | the cost not yet depreciated lowers the gain | § 23 Abs. 3 Satz 4 |
| Certified maintenance | spread over 2 to 5 years without the residential condition (`rental_spread_certified`) | §§ 11a, 11b |
| Own home, cultural asset | cost x 9 % for 10 years, deducted from the total income | §§ 10f, 10g; R 2 EStR, line 11 |

§ 10e only covers homes begun or bought by contract before 1996 (§ 52) with eight years of deduction from the year of
completion, and § 14a sales before 2006: both have no effect in 2025 or 2026, so nothing is asked.

## 5. Inheritance tax (`nodes/inheritance_relief.py`; § 35b)

`favoured = income x acquisition / (acquisition + allowances)`; `tax share = tax x favoured / sum of income`; `rate =
inheritance tax / (acquisition + allowances)`, percent raised to two decimals as in the judgment; relief = tax share x
rate. `tax` is the tariff tax after §§ 34c, 35, 34g and 35a (R 2 EStR). The death lies in the year or the four years
before.

## 6. Research allowance (FZulG)

The allowance is applied for separately and set in its own notice. The tax office credits it against the income tax
assessed next, and pays out the rest (§ 10 Abs. 1 FZulG). It does not change income, tariff tax or any reduction, so the
tax return has no entry for the calculation. A result shown here is before this credit.

## 7. NotSupported

| Case | Reason |
|---|---|
| § 32c in 2025 | full second tax computation for 2023 to 2025 needed (BMF 04.09.2025); no rules for 2023 and 2024 here |
| cash accounting with another financial year | `cash_profit` covers one calendar year; type both profits |
| financial year that does not begin on the first of a month | days or months not stated |
| average rates above the limits, with a duty to keep books, pure forest | § 13a Abs. 1 and 2 |
| part of a farm, reserves, lease, instalments (`disposal_special`) | values not asked for (e3g) |
| wood under § 34b Abs. 5 or the Forstschäden-Ausgleichsgesetz | rates depend on the single order |
| damaged wood with § 34 income; loss at one reduced rate; both rates above the taxable income | no computation published |
| §§ 7h, 7i with § 7b or declining depreciation, without certificate | § 7a Abs. 5; declining only for new buildings; conditions |
| §§ 7h, 7i for a business building (`eur_special_items`) | not modelled in the asset register; type the profit |
| first use for income of an own monument or cultural asset | rest of the cost under § 10f Abs. 2 Satz 3 not clear |
| § 35b with earlier gifts, with § 35c, or with §§ 34, 34b income | split or order not asked for or not published |

## 8. Assumptions

- Commercial rounding to the cent for the splits; the reduced tax on wood is cut to full euros in one sum.
- The highest monument rates are always used: missed amounts cannot be made up (R 7h Abs. 3). No partial years.
- The allowance of § 13 Abs. 3 is split between spouses by their positive farm income (only for § 46).
- Tax free parts of partial income are entered as they fall on the calendar year.
- § 35b: favoured are sales and collections of inherited assets, not later running income (H 35b); the share of the
  personal allowance is taken out in proportion.

## 9. Catalogue entries: intended topic and screen

`src` entries belong to sources of kind `agriculture`, except the `rental_*` ones. The entries of cash accounting, partial
income, `disposal*` and `profit_extraordinary*` apply to farms too; `profit` and `trade_tax_*` do not.

| Entries | topic | screen |
|---|---|---|
| `farm_average_rate`, `farm_average_rate_allowed`, `farm_financial_year`, `farm_years`, `farm_whole_months` | `agriculture` | `farm` |
| `farm_year_{n}_profit`, `_months`, `_months_in_year` | `agriculture` | `farm_year` |
| `farm_year_{n}_area`, `_animal_units`, `_forest_area` | `agriculture` | `farm_average_rate` |
| `farm_year_{n}_use_*` (15 entries), `_other_use_profit` | `agriculture` | `farm_special_uses` (three steps of up to five) |
| `farm_year_{n}_wood_felled`, `_wood_standing`, `_wood_costs`, `_forest_other` | `agriculture` | `farm_forest` |
| `farm_year_{n}_special_gains`, `_commercial_receipts`, `_rent_receipts`, `_capital_receipts` | `agriculture` | `farm_other_receipts` |
| `wood_reduced_rate`, `wood_special_order`, `wood_conditions_met`, `wood_yield_rate`, `wood_forest_area` | `damaged_wood` | `damaged_wood` |
| `wood_from_notice`, `wood_notice_within`, `wood_notice_above` | `damaged_wood` | `damaged_wood_notice` |
| `farm_year_{n}_wood_income`, `_wood_volume`, `_wood_volume_damage` | `damaged_wood` | `damaged_wood_year` |
| `hh.tariff_smoothing` | `agriculture` | `farm_smoothing` |
| `rental_monument_works`, `rental_monument_conditions_met` | `rental` | `rental_monument` |
| `rental_monument_{n}_cost`, `_completion_year` | `rental` | `rental_monument_work` |
| `rental_spread_certified` | `rental` | screen of `rental_mainly_residential` |
| `hh.monuments` | `monument` | `monument` |
| `hh.monument_{n}_kind`, `_cost`, `_completion_year`, `_income_use`, `_obstacles` | `monument` | `monument_item` |
| `hh.inheritance_relief`, `_death_date`, `_prior_gifts` | `inheritance_tax` | `inheritance` |
| `hh.inheritance_tax`, `_taxable`, `_allowances`, `_income` | `inheritance_tax` | `inheritance_amounts` |
