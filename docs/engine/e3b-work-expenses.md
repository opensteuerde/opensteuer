# E3b-1 – structured work expenses of employees (Anlage N), VZ 2025 and 2026

Replaces the free sum `other_work_expenses` by blocks, each its own node with citation. The free sum stays as
"Weitere Werbungskosten" for everything not modelled. Parameters: `regeln/<year>/employment.yaml`. Code:
`pakete/steuerkern/src/steuerkern/nodes/work_expenses.py` (and `employment.py` for the sum). Everything
outside the modelled cases raises `NotSupported` with a reason.

All blocks are summed per taxpayer over their employment sources. Facts are on the source `src.<id>.`.

## Result: `work_expenses`

```
actual = commuting_allowance + home_office_allowance + home_office_room_expenses + work_equipment_expenses
       + training_expenses + business_travel_expenses + double_household_expenses + minor_work_expenses
       + sum(other_work_expenses)
lump   = min(1230, wages)
2026:  max(actual, lump) + union_fees      (§ 9a Satz 3: union fees beside the lump sum)
2025:  max(actual + union_fees, lump)
```

`employment.union_fees_beside_lump_sum` (0 for 2025, 1 for 2026) selects the rule. The employee lump sum of 1,230
EUR still applies when the structured costs are lower.

## Work equipment (`work_equipment_expenses`)

§ 9 Abs. 1 Satz 3 Nr. 6, 7; § 6 Abs. 2 Satz 1 (via Nr. 7 Satz 2); § 7 Abs. 1 Satz 4 EStG.

Per item `equipment_<n>_*` (count `equipment_items`, at most 30): `price` (paid, gross), `month` (1 to 12), `year`
(default the tax year), `vat` (`standard` 19 %, `reduced` 7 %, `none`, default standard), `private_share` (whole
percent, default 0), `computer` (yes/no), `life_years` (whole years).

- Employees cannot deduct input VAT, so the price paid is compared with the gross equivalent of the net limit:
  `limit_gross = 800 x (1 + VAT rate)` (952.00 at 19 %, 856.00 at 7 %). `price <= limit_gross` means a
  low-value asset: deducted completely in the year of purchase. A collective item (§ 6 Abs. 2a) does not apply to
  work expenses (Nr. 7 Satz 2 refers to § 6 Abs. 2 Satz 1 to 3 only).
- Computer hardware and software (`computer` = yes): useful life 1 year (BMF 22.02.2022, parameter unchecked), so
  the full price in the year of purchase.
- All other items: `amount_year = price x months_in_year / (life_years x 12)`. The first month is the purchase
  month (§ 7 Abs. 1 Satz 4: reduced by 1/12 for each full month before the purchase month). The life is entered by
  the user (AfA table). Earlier purchase years continue until the life ends; a low-value asset of an earlier year
  yields 0 (deducted then).
- The private share reduces the amount: `x (100 - share) / 100`, rounded commercially to the cent (the law gives no
  rounding).

## Home office room (`home_office_room_expenses`) and the daily rate

§ 4 Abs. 5 Satz 1 Nr. 6b, 6c; § 9 Abs. 5 EStG.

Gate `home_office_room` (yes/no). With it: `home_office_room_months` (months in which the room is the centre of the
whole activity, Satz 2), `home_office_room_costs` (actual costs of those months).

`result = max(actual costs, 1260 x months / 12)`. If no month qualifies, nothing counts, not even entered costs.
Months of all sources must not exceed 12.

Interaction (Nr. 6c Satz 3): no daily rate where the room is deducted. `home_office_days_in_room_months` are
subtracted from `home_office_days` in `home_office_allowance` before the cap of 210 days. More such days than home
office days, or such days without room months: NotSupported. The same sentence excludes the daily rate where
double household accommodation is deducted; that is only a hint in the question text, it is not computed.

## Training (`training_expenses`)

§ 9 Abs. 1 Satz 1 EStG. `max(0, training_costs - training_reimbursement)` per source. Costs of a first training
or first degree (§ 9 Abs. 6) are not part of this block; the start check `vocational_training` stays.

## Business trips (`business_travel_expenses`)

§ 9 Abs. 1 Satz 3 Nr. 4a, 5a, Abs. 4a EStG. Gate `business_travel`.

```
car          = 0.30 x travel_car_km                         (§ 5 Abs. 2 BRKG)
meals        = 28 x travel_days_full + 14 x travel_days_partial - reduction
reduction    = 5.60 x full_breakfast + 11.20 x (full_lunch + full_dinner)
             + 5.60 x part_breakfast_only + 11.20 x part_one_main_meal + 14 x part_two_meals
total        = max(0, car + travel_other_costs + meals + travel_accommodation - travel_reimbursement)
```

Reductions are 20 % (breakfast) and 40 % (lunch, dinner) of 28 EUR (Satz 8). A reduction never exceeds the
allowance of the day (Satz 8 second half): on 28 EUR days the three meals add up to exactly 28; on 14 EUR days a
single breakfast (5.60) or main meal (11.20) stays below 14 and two meals (at least 16.80) reach 14, so the user
states half days by class. Counts of provided meals cannot exceed the matching days. `travel_three_month_limit_ok`
is a confirmation (Satz 6, 7); with meal days and answer no, NotSupported. Trips abroad (`travel_abroad`): country
rates, see `e3h-foreign.md`.

## Double household (`double_household_expenses`)

§ 9 Abs. 1 Satz 3 Nr. 5, Abs. 4a Satz 12, 13 EStG. Gate `double_household`.

Conditions (Satz 2, 3): `dhh_own_household` (own dwelling plus financial share in the cost of living). Answer no:
0 (no double household by law). Meals provided by the employer (`dhh_employer_meals`): NotSupported. Abroad
(`dhh_abroad`): see `e3h-foreign.md`.

```
accommodation = min(dhh_rent_monthly, 1000) x dhh_months         (Satz 4; average monthly costs)
family trips  = tiered rate x dhh_trip_km x dhh_family_trips     (Satz 5 to 9; 2025: 0.30 for km 1-20, 0.38 from km 21;
                                                                 2026: 0.38 from km 1; no 4,500 cap)
first/last    = 0.30 x dhh_trip_km x dhh_first_last_trips        (own car, Nr. 4a)
meals         = 28 x dhh_meal_days_28 + 14 x dhh_meal_days_14    (at most 92 days = three months)
total         = max(0, accommodation + family trips + first/last + meals - dhh_reimbursement)
```

At most one family trip per week (at most 53 per year). A company car for family trips (`dhh_company_car`): 0
(Satz 8). The cap of 4,500 EUR belongs to Nr. 4, not Nr. 5 (Satz 7 refers to Nr. 4 Satz 3 to 5 only).

## Small items

- `union_fees`: contributions (§ 9 Abs. 1 Satz 3 Nr. 3); on top of the lump sum from 2026.
- `minor_work_expenses`: `application_costs`; `account_fee_flat` (yes/no, 16 EUR once per taxpayer);
  `work_phone_monthly_costs` x 20 %, at most 20 EUR per month, times `work_phone_months`.
  The 16 EUR and the 20 % / 20 EUR are administrative practice (R 9.1 Abs. 5 LStR, tax office practice); both
  parameters are `checked: false` because the text was not retrievable.

## NotSupported and not modelled

| Case | Handling |
|---|---|
| Moving costs (BMF lump sums) | Computed since E3j (`e3j-small-gaps.md`, section 3) |
| Employer meals in a double household | NotSupported |
| Meal allowance beyond three months at one place | NotSupported (confirmation answered no) |
| Equipment: actual costs of the room's furnishing beyond Nr. 6b, depreciation methods other than straight line | via `other_work_expenses` |
| Trips with other vehicles than the own car, rail and parking | actual costs in `travel_other_costs` |

## Parameters not checked against a primary source

`computer_useful_life_years` (BMF letter 22.02.2022), `work_phone_share`, `work_phone_monthly_cap` (R 9.1 Abs. 5
LStR), `account_fee_flat` (administrative practice). All others were read on gesetze-im-internet.de on 21.12.2026
(current text and archived 2025 version for the values that differ between the years).

## Repeating questions

Catalogue entries whose key contains `{n}` carry `repeat: <count fact>` (same entity). The web client asks items 1
to the stored count (at most 30), the questions of one item together. Used for `equipment_items` and
`commuting_routes`.
