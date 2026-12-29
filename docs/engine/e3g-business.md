# E3g: profit determination, investment deduction, business disposal, volunteer allowances

Years 2025 and 2026. Statute texts (§§ 3, 4, 4h, 6, 7, 7a, 7g, 16, 34, 52 EStG, § 19 UStG) were
read on 22.12.2026 on gesetze-im-internet.de; the versions valid in 2025 (§§ 3, 4, 6, 7, 7g, 16)
on buzer.de; EStR and EStH 2024 (R 4.2, 7.4, 34.1, 34.2, 34.5, H 34.2) and the BMF letters on § 7g (15.06.2022)
and on low value assets (30.09.2010) in the official handbook of the Federal Ministry of Finance. Parameters:
`regeln/<year>/business.yaml` (all `checked: true`). Line numbers of Anlage EÜR were not verified and are not used.

## 1. Profit per source

`src.<id>.cash_accounting = false` (default): the typed `src.<id>.profit`. `true`: node `cash_profit`. Both at once,
or determination facts (`eur_*`, `travel_*`, `business_travel`, `double_household`, `dhh_*`, `home_office*`) with
cash accounting off, are NotSupported. Partial income (§ 3 Nr. 40, § 3c Abs. 2) applies on top of either.

## 2. Cash accounting (`nodes/cash_profit.py`, § 4 Abs. 3)

`profit = receipts - expenses + interest that is not deductible (E3k) + additions - investment deduction`

| Item | Formula | Citation |
|---|---|---|
| Receipts | revenue + tax free revenue + VAT collected + VAT refunded + private use + other + sale prices and their VAT | § 4 Abs. 3, § 11 |
| Expenses | groups + input VAT + VAT paid + asset input VAT + reductions + depreciation + items below | § 4 Abs. 4 |
| Small business | gross amounts; VAT collected, refunded and input VAT must be 0 | § 19 UStG |
| Business meals | 70 % of the amount | § 4 Abs. 5 Nr. 2 |
| Gifts | per recipient and year: deductible only if at most 50 EUR | § 4 Abs. 5 Nr. 1 |
| Phone | costs x business share | § 4 Abs. 4 |
| Vehicle | private car: km x 0.30; business car: running costs, private use see E3k; both together possible | § 9 Abs. 1 Nr. 4a, § 6 Abs. 1 Nr. 4 |
| Home to business | km x days x commuting rates; without own car at most 4,500 EUR; tickets for public transport if higher | § 4 Abs. 5 Nr. 6 |
| Trips, double household | the employee nodes' rules on the business source | § 4 Abs. 5 Nr. 5, 6a |
| Home office | room: max(actual, 105 x months); day rate 6 EUR, one cap of 210 days for all activities, business days first; room months of all activities at most 12 | § 4 Abs. 5 Nr. 6b, 6c |

## 3. Assets (`nodes/assets.py`)

`basis = net` (+ VAT for a small business), `cost = basis - reduction`, `m` = months of the year (purchase month
counts, disposal month does not), private share reduces the deduction. Input VAT: the deductible part, in full.
If the whole business is sold or closed, depreciation ends with the last full month; a collective item still
gives its full fifth (BMF 30.09.2010).

| Method | Formula | Condition |
|---|---|---|
| immediate | cost | movable, net - reduction <= 800 |
| digital | cost | computer hardware or software (BMF 22.02.2022, not re-read) |
| pool | cost / 5 for five years, also after disposal | over 250 to 1,000; all movable assets of the purchase year in this range (§ 6 Abs. 2a Satz 5); not if sold in the purchase year |
| straight | cost x m / (life x 12) | § 7 Abs. 1 |
| declining | book value x min(f / life, max) x m / 12 | 2020-2022: f 2.5, 25 %; 04-12/2024: 2, 20 %; 07/2025-2027: 3, 30 % |
| switched | book value x m / remaining months | after declining, § 7 Abs. 3 |
| electric | cost x 75/10/5/5/3/2 % by year | electric car bought 07/2025-2027, § 7 Abs. 2a |
| special | entered amount; sum at most 40 % (bought before 2024: 20 %) in years 1 to 5 | profit of the year before purchase <= 200,000; § 7g Abs. 5, 6 |
| after year 5 with special | book value x m / remaining months | § 7a Abs. 9 |
| disposal | remaining book value deducted, proceeds are receipts | § 4 Abs. 3 |
| non-depreciable | cost deducted in the year of the sale | § 4 Abs. 3 Satz 4 |

Book values of earlier purchases are read from the user's register (§ 4 Abs. 3 Satz 5).

## 4. Investment deduction (§ 7g Abs. 1 to 4)

Deduction at most 50 % of planned cost; open deductions of the three years before, minus the additions of this
year, plus the new one at most 200,000; only if the taxed profit (after § 3 Nr. 40, § 3c Abs. 2) without
deductions and additions is at most 200,000. Addition in the purchase year at most 50 %
of cost and at most the open deductions; reduction at most the addition. `eur_iab_expiring` is a hint
(`investment_deduction_reversal_hint`), the earlier year is not changed.

## 5. Disposal (`nodes/disposal.py`)

`gain = price - costs - value of the business assets`. Allowance on request (55 completed or incapacity, once):
`min(max(0, 45,000 - max(0, gain - 136,000)), gain)`. The taxable gain is not current profit and not in the
numerator of § 35 (no trade tax for individuals, § 7 Satz 2 GewStG, not re-read), only in the sum of positive
income. Five-year rule (§ 34 Abs. 1) by default; on request the reduced rate of § 34 Abs. 3:
`floor(part x max(14 %, 56 % x tax(zvE + P) / (zvE + P)))`, `part = min(gain, zvE)`, `P` progression amount; the
average rate and the reduced rate are cut to four decimals of a percent (EStR R 34.5, EStH H 34.2); the rest of
the income is taxed normally. A current loss does not reduce the favoured gain as long as the zvE covers it (EStR
R 34.1 Abs. 3). The result of the change to a balance sheet (`disposal_transition_result`) is asked for and
belongs to the current profit.

## 6. Volunteer allowances (§ 3 Nr. 26, 26a, 26b)

`surplus = income - exempt - max(0, expenses - exempt)`, `exempt = min(income, limit)`; limits 2025: 3,000 and
840, 2026: 3,300 and 960, each minus what an employer already paid tax free. Instructor and guardian pay share one limit. Without the conditions the limit is 0. The
surplus counts as self-employed income (§ 18). A loss is deducted only
with the intention to make a profit (`volunteer_profit_intent`).

## 7. NotSupported

State of E3k; what E3k added and why the rest stays refused: [e3k-business-leftovers.md](e3k-business-leftovers.md).

Trips without an own car for several activities above 4,500 EUR together; sale of the
business with a § 7 Abs. 2a car; declining outside the windows; § 7g reversal of this asset (use condition broken, also for
special depreciation); a new investment deduction in the year of the sale of the business;
interest from 3,000,000 EUR (§ 4h); § 34a
(claim and start check `retained_profit`); `eur_special_items` (§§ 6b, 6c, extraordinary or
output-based depreciation, reversal of § 7g, other financial year, change of method without a
sale, partnership supplementary accounts, §§ 15 Abs. 4, 15a, 15b, commuting costs of disabled persons);
`disposal_special`. Volunteer pay as wages: computed since E3o
([e3o-employment.md](e3o-employment.md)). Balance sheet accounting stays the typed profit. The start checks `business_sale` and
`volunteer_allowance` are removed.

## 8. Assumptions

- AfA in the disposal year: full months before the disposal month (business: up to the date).
- A small business that takes the reduction of § 7g Abs. 2 has to keep to the 800, 250 and 1,000 EUR limits in
  both readings of "minus the input VAT contained".
- Gift limit: VAT counts for a small business only (R 4.10 Abs. 3). The same answer fits purely VAT exempt work.
- Taxable volunteer pay counts as § 18 income, not as § 22 Nr. 3 (no 256 EUR limit).
- Home office days are assigned to business sources first; § 7g and the other limits are per source (business).

## 9. Catalogue entries: intended topic and screen

All `src` entries belong to business and self-employed sources; topic group `job`.

| Entries | topic | screen |
|---|---|---|
| `cash_accounting` | `business` | `business_method` |
| `eur_small_business`, `eur_special_items` | `business` | `business_basics` |
| `eur_revenue*`, `eur_vat_collected`, `eur_vat_refunded`, `eur_private_use`, `eur_other_income` | `business` | `business_income` |
| `eur_goods`, `eur_services`, `eur_staff`, `eur_rent`, `eur_insurance` | `business` | `business_costs_1` |
| `eur_office`, `eur_advertising`, `eur_consulting`, `eur_training`, `eur_repairs` | `business` | `business_costs_2` |
| `eur_other_costs`, `eur_input_vat`, `eur_vat_paid`, `eur_interest_*` | `business` | `business_costs_3` |
| `eur_meals`, `eur_gift_items`, `eur_gift_{n}_amount` | `business_hospitality` | `business_hospitality` |
| `eur_phone_*`, `eur_vehicle*`, `eur_commute_*` | `business_mobility` | `business_mobility` |
| reused work keys `home_office*`, `business_travel`, `travel_*`, `double_household`, `dhh_*` | as for employment | as for employment, also shown for business sources |
| `eur_iab_*` | `business_investment` | `investment_deduction` |
| `eur_assets`, `eur_asset_{n}_*` | `business_assets` | `asset` |
| `disposal*` | `business_sale` | `disposal` |
| `tp.*.volunteer_*` | `volunteer` | `volunteer` |
