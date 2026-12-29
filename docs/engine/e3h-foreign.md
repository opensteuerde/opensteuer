# E3h: foreign income, residence abroad and country groups

Covers Anlage AUS, N-AUS and WA-ESt as far as described here, support and children abroad, and travel and double
household abroad, for 2025 and 2026. Code: `nodes/foreign.py`, `nodes/_country.py`, additions in
`progression.py`, `tax.py`, `burdens.py`, `children.py`, `special_expenses.py`, `work_expenses.py`, `employment.py`.
Parameters: `regeln/<year>/foreign.yaml`, `country-groups.yaml`, `travel-abroad.yaml`, `checked: true` except three treaty values read in a reprint only (see their notes).

## 1. Rule data

| File | Source | Check |
|---|---|---|
| country-groups 2025 | BMF letter of 02.12.2025 | 220 states; every row compared with the original PDF by script |
| country-groups 2026 | BMF letter of 23.11.2026 | as above |
| travel-abroad 2025 | BMF letter of 02.12.2024 | every row compared; states the letter assigns to another state's rate have their own row |
| travel-abroad 2026 | BMF letter of 05.12.2025 | as above |
| foreign | statute text (§§ 1, 9 EStG), version comparison on buzer.de | the only difference between the years is the accommodation cap |

URLs and dates are in the files. Overnight lump sums are not stored: they are only for refunds by the employer. A state
is entered by its German name as in the list; an unknown name is refused, never guessed.

## 2. Input model

- Residence per taxpayer: `lives_abroad` (all year), `part_year_residence` (moved in or out during the year).
- Foreign income: `abroad_items` and `abroad_{n}_*` per state and type. `method` is `exempt` (treaty exemption),
  `credit` (taxed in Germany as well) or `outside` (not taxable in Germany because of the residence). With a residence
  abroad or a move the count is required, 0 included.
- Wages are entered gross with their costs. Every other income is entered net by German rules (`german_rules`).
- Income with method `credit` must also be in the normal fields; it only sets the limit of the credit.

## 3. Formulas

| Item | Formula | Citation |
|---|---|---|
| foreign wages in the progression amount | gross − (work expenses with foreign costs and wages − domestic work expenses): the lump sum counts once | § 32b Abs. 2 S. 1 Nr. 2, § 3c Abs. 1, EStH H 32b |
| extraordinary part | one fifth; costs reduce the ordinary wages first | § 32b Abs. 2 S. 1 Nr. 2 |
| no progression | EU/EEA: agriculture, rent, business without active permanent establishment | § 32b Abs. 1 S. 2 |
| exempt wages | only with proof of taxation or waiver, and if § 50d Abs. 9 does not deny it | § 50d Abs. 8, 9 |
| credit | per state min(foreign tax, tariff tax × income of the state / zvE), without capital income; spouses together | § 34c Abs. 1, R 34c Abs. 3 EStR |
| foreign wages in the limit | gross − their costs, or − lump sum × foreign wages / all wages where the lump sum applies | R 34c Abs. 3 EStR |
| deduction | foreign tax reduces the income, on request, alike for all income of a state | § 34c Abs. 2, R 34c Abs. 4 EStR |
| by application | German income ≥ 90 % of the total, or foreign income ≤ basic allowance × country group | § 1 Abs. 3 S. 2 |
| both spouses abroad | the same on the combined income with twice the allowance | § 1a Abs. 1 Nr. 2 S. 3 |
| one spouse abroad | joint assessment with an EU/EEA citizen and a spouse in the EU, EEA or Switzerland | § 1a Abs. 1 Nr. 2, BMF 16.09.2013 |
| partial year | foreign income of the months abroad raises the rate | § 2 Abs. 7 S. 3, § 32b Abs. 1 S. 1 Nr. 2 |
| mandatory assessment | Nr. 1: benefits and foreign income together > 410 EUR; foreign wages without wage tax are side income; Nr. 7: residence abroad | § 46 Abs. 2 |
| support abroad | maximum and 624 EUR × country group, both by month; insurance not reduced; no support without need or duty to work | § 33a Abs. 1 S. 6, BMF 15.10.2025 Rn. 10–12, 34–37 |
| child abroad | child and education allowance × country group, in full in the EU/EEA; childcare cap × country group | § 32 Abs. 6 S. 4, § 33a Abs. 2 S. 2, § 10 Abs. 1 Nr. 5 S. 3, ECJ C-328/20 |
| meals abroad | full and partial rate of the place; cuts 20 % / 40 % of the full rate per provided meal | § 9 Abs. 4a S. 5, 8 |
| accommodation abroad | 2026: at most 2,000 EUR a month, not for service housing; 2025: no cap, only the necessary rent, which the user confirms | § 9 Abs. 1 S. 3 Nr. 5 |

## 4. Assumptions

- The limit of the credit is cut to the cent per state; the statute states no rounding (the EStH example rounds up to
  the euro, which would be slightly better for the taxpayer).
- The pro rata share of the employee lump sum in the limit of the credit has no direct source.
- Amounts reduced by country group are cut to the cent.
- Treaty questions (who may tax, method, § 50d) are answers of the user, not computed. So are the need of a supported
  person and the necessary rent. The sacrifice limit is computed (`e3r-foreign-church.md`, 1).
- Private costs (special expenses, burdens) in a year with a move are entered only for the time in Germany; the question
  says so, the engine cannot check it.
- Employment in several months abroad needs no split by days: the user enters the foreign share of the wages.

## 5. NotSupported

Asked for and refused by the engine:

- Border commuters, rent abroad taxed here, limited liability and years with a move: see `e3r-foreign-church.md`.
- Foreign losses other than from wages (§§ 2a, 15b), except rent in the EU and EEA.
- Exempt wages without proof (§ 50d Abs. 8) or with a denied exemption (§ 50d Abs. 9), except as credit income.
- Credit of foreign tax on commercial income together with the trade tax reduction (§ 35); deduction of foreign tax from wages or pensions; extraordinary
  income with credit; credit and deduction for one state; foreign tax of a person living abroad.
- § 1 Abs. 3 without certificate, with income the treaty limits (Satz 3), or beyond both limits; spouses in
  states of different country groups; § 1a without EU/EEA citizen or with a spouse in another state.
- Child abroad: move during the year, foreign benefit like Kindergeld, transfer of the disability lump sum.
- Meals beyond three months at one place; meals by the employer in a double household.

Asked in the start check and refused:

- `foreign_special`: Auslandstätigkeitserlass, international organisations, social security contributions on exempt
  wages, notional tax credit, income from ships, lump-sum taxation (§ 34c Abs. 5), attributed profits (AStG).
- The same tile covers § 1 Abs. 2 (German authorities abroad).

`foreign_income`, `support_abroad` and `eu_spouse` are gone from the start check.

## 6. New catalogue entries: topic and screen

Block `# E3h`. Topics `abroad_income`, `abroad_residence`, `child_abroad` are new; the others exist or belong to the
stage of their entity.

| topic | screen | entries |
|---|---|---|
| abroad_residence | residence_abroad | `tp.{taxpayer}.` lives_abroad, part_year_residence, eu_eea_national |
| abroad_residence | residence_conditions | `tp.{taxpayer}.` residence_certificate, residence_state, residence_eu_eea |
| abroad_residence | residence_money | `tp.{taxpayer}.` treaty_limited_income, capital_income_while_abroad |
| abroad_income | abroad_count | `tp.{taxpayer}.abroad_items` (add another) |
| abroad_income | abroad_item | `tp.{taxpayer}.abroad_{n}_` state, type, method, income, costs |
| abroad_income | abroad_item_rules | `tp.{taxpayer}.abroad_{n}_` german_rules, in_german_income, wage_tax_withheld, extraordinary |
| abroad_income | abroad_item_tax | `tp.{taxpayer}.abroad_{n}_` tax_paid, deduct_tax (method credit) |
| abroad_income | abroad_item_exempt | `tp.{taxpayer}.abroad_{n}_` proof, untaxed_reasons, eu_eea, active_business, border_commuter |
| support | support_abroad | `hh.support_{n}_` state, abroad_conditions_met |
| child_abroad | child_abroad | `child.{child}.` abroad, residence_state, residence_eu_eea, moved_abroad, foreign_child_benefit |
| travel | trip_abroad | `src.{source}.trip_abroad_items`, `trip_abroad_{n}_` place, days_full, days_partial |
| travel | trip_abroad_meals_full | `src.{source}.trip_abroad_{n}_` full_breakfast_days, full_lunch_days, full_dinner_days |
| travel | trip_abroad_meals_part | `src.{source}.trip_abroad_{n}_` part_breakfast_only_days, part_one_main_meal_days, part_breakfast_main_days, part_two_meals_days |
| double_household | dhh_abroad | `src.{source}.` dhh_state, dhh_service_housing, dhh_rent_necessary |
