# E3p: foreign pensions, pension costs, maintenance received, rest of capital income

Years 2025 and 2026. Read on 22.12.2026: §§ 9a, 10, 22, 24a, 32b, 32d, 34c, 36a EStG and § 55 EStDV on
gesetze-im-internet.de, the versions valid in 2025 on buzer.de (the rules used here are the same in both years); BMF
19.08.2013 (pensions, Rz. 190 to 237 and 238 to 257); BMF 06.03.2025 (crypto assets, Rz. 45 to 49, 65, 70 to 73); EStR and
EStH 2025 on § 24a; the official forms 2025.

No new parameters. Used: `pensions.pension_lump_sum`, `pensions.service_pension_table`,
`pensions.service_pension_lump_sum`, `special-expenses.maintenance_payments_cap`, `other-income.other_services_limit`,
`capital.foreign_tax_credit_cap`.

## 1. Payments received (`nodes/recurring.py`; § 22 Nr. 1 Satz 1, Nr. 1a)

- `maintenance = min(received, cap + insurance - 4 % of the part with sick pay)`: taxed as far as the payer may deduct it
  (§ 10 Abs. 1a Nr. 1), the mirror of `maintenance_deduction`. Only the amount agreed to on Anlage U is entered.
- `recurring_receipts = maintenance + payments instead of and from a pension equalisation + support after a transfer of
  assets + other recurring payments`; these are entered with the taxable amount.

## 2. Costs and lump sum (`pension_expenses`; § 9a Satz 1 Nr. 3)

- `used = max(actual costs, min(102, taxable parts + payments received))`, once per person for § 22 Nr. 1, 1a and 5
- from 2026 union fees (`pension_union_fees`) are deducted beside the lump sum (§ 9a Satz 3), each from its own pension;
  `service_pension_union_fees` does the same for Versorgungsbezüge. Before, they are costs like all others
- the lump sum reduces the pensions first, then the payments received (as R 24a Abs. 1 Satz 3 EStR)
- exempt foreign pensions: `max(all costs, min(102, all parts)) - used`, the rule of § 32b Abs. 2 Satz 2 for wages

Age relief (§ 24a, `age_relief_pension_income`, `old_age_relief`):

- `base = payments received + full amounts and differences of payout notices - costs`; left out are Versorgungsbezüge,
  Leibrenten, pension funds and lifelong pensions of § 22 Nr. 5 Satz 2 Buchst. a (Satz 2 Nr. 1, 2, 4, 5) and pensions
  exempt under a treaty. Foreign payouts taxed here count like German ones.
- The lump sum reduces the pensions left out first (R 24a Abs. 1 Satz 3 EStR); proven costs stay with their income.
- `relief = min(maximum, percent x (wages + positive sum of the other income) rounded up to the full euro)`
  (R 24a Abs. 1 Satz 4 EStR, [EStH 2025](https://esth.bundesfinanzministerium.de), § 24a).
- For § 46 Abs. 2 Nr. 1 and Abs. 3 side income is reduced by the rounded relief minus the percentage of the wages, for
  which no rounding is stated. The relief of the wage tax deduction does not matter for the assessment (H 24a EStH, R 39b.4 Abs. 3 LStR).

## 3. Foreign pensions (`nodes/foreign_pensions.py`; Anlage R-AUS)

A normal pension with `pension_abroad`. The taxable part follows the same rules as a German one (BMF 19.08.2013, Rz. 190).

| Answer `pension_abroad_method` | Effect | Citation |
|---|---|---|
| `only_germany` | taxed like a German pension | - |
| `exempt` | `exempt_pension_income`, only raises the rate; above 410 EUR a return is mandatory | § 32b Abs. 1 Satz 1 Nr. 3, § 46 Abs. 2 Nr. 1 |
| `credit` | taxed, foreign tax credited up to the German tax on the income from that state; also without a treaty | § 34c Abs. 1, 6 |
| `unknown` | refused: the treaty question is never decided | - |

The income for the credit is the taxable part minus its costs, or its share of the lump sum by taxable parts (cut to the
cent; the rule R 34c Abs. 3 Satz 4 EStR gives for wages). Pensions in another currency:
`free part = (annual amount - regular increases) x (1 - share)`, computed every year, because a change of the exchange
rate is not a regular adjustment (Satz 6, 7; BMF Rz. 232, 233).

## 4. Opening clause and payout notices (`nodes/pensions.py`)

- Certified percentage P (§ 22 Nr. 1 Satz 3 Buchst. a Doppelbuchst. bb Satz 2):
  `taxable = Besteuerungsanteil on (1 - P) x annual + P x (annual - one-off payment) x Ertragsanteil`. The amounts of
  earlier years are scaled by `1 - P`; a free part from a notice is used as stated. One-off payments are free as far as the
  clause applies (BMF Rz. 256, 257). With a term the table of § 55 Abs. 2 EStDV applies.
- Kind `payout_share` (Nr. 4 of the notice): taxed like `statutory`.
- Kind `payout_fund` (Nr. 2, § 22 Nr. 5 Satz 11): relief of § 19 Abs. 2 by start year, base and months, then costs or 102 EUR
  (§ 9a Satz 1 Nr. 1 Buchst. b); outside the lump sum of section 2.

## 5. Staking, lending, airdrops (§ 22 Nr. 3)

`services = services_22_3 + crypto_services_income - crypto_services_costs`; below 256 EUR together nothing is taxed.
Market value when received; an airdrop only counts with something done in return.

## 6. Capital income

- `cap_late_interest` (KAP 26a): other capital income without withholding, makes a return mandatory (§ 32d Abs. 3)
- `foreign_tax_<n>_notional` (KAP 42): paid and notional tax together at most 25 % of the income (§ 32d Abs. 5 Satz 2)
- `capital_tariff_tax_withheld`, `_soli_`, `_church_` (KAP 43 to 45): credited, § 36 Abs. 2 Nr. 2

## 7. NotSupported

| Code | Case |
|---|---|
| `foreign_pension_treaty_unknown` | The person does not know how the treaty assigns the pension |
| `foreign_pension_lump_sum` | One-off payments and arrears from abroad (§ 34) |
| `foreign_pension_residence` | Foreign pension with a residence abroad: belongs to foreign income, method `outside` |
| `foreign_pension_insurance` | Contributions on an exempt pension were entered (§ 10 Abs. 2 Satz 1 Nr. 1) |
| `foreign_pension_kind`, `foreign_pension_twice` | Lines Nr. 2 and 4 for a foreign pension; entered twice |
| `maintenance_received_two_payers` | Two payers and more than one cap |
| `parliament_member`, `recurring_from_corporations` | § 22 Nr. 4; § 22 Nr. 1 Satz 2 |
| `pension_fund_with_service_pension` | Several benefits that share the relief of § 19 Abs. 2 |
| `pension_one_off_later`, `pension_one_off_too_high`, `pension_adjustment_too_high` | Entries that do not fit |
| Tile `capital_special` | Income under § 11 StAbwG (KAP 33), special investment funds (KAP 34), § 36a (KAP 46), hidden distributions, AStG |

## 8. Assumptions and open points

- The order in which the lump sum is used and its split for exempt or credited pensions follow the rules for wages and
  § 24a; the law does not state them for pensions.
- § 24a: proven costs of a payout notice reduce the part that counts for the age relief before its lifelong part,
  because the notice does not split them.
- Back payments for several years of German pensions: tile `retirement_payout_special`.
- The Swiss and Austrian treaties are not modelled; the texts name no result.

## 9. Catalogue entries: topic and screen

| Keys | Topic / screen |
|---|---|
| `src.pension_abroad` (yes/no), `pension_costs`, `pension_opening_clause` (yes/no) | pension_received / pension |
| `src.pension_fund_base`, `pension_fund_gap_months` | pension_received / pension_fund |
| `src.pension_opening_share`, `pension_one_off`, `pension_opening_term_years` | pension_received / pension_opening |
| `src.pension_abroad_state`, `_method`, `_tax_paid`, `_insurance`, `_lump_sum`, `pension_foreign_currency`, `pension_adjustment` | pension_received / pension_abroad |
| `tp.maintenance_receives` (yes/no) | maintenance_ex / maintenance_ex |
| `tp.maintenance_received`, `_insurance`, `_insurance_sick_pay`, `_two_payers`, `_costs`, `equalisation_received`, `equalisation_avoidance_received` | maintenance_ex / maintenance_received |
| `tp.recurring_receives` (yes/no) | side_services / services_income |
| `tp.recurring_income`, `transfer_support_received`, `recurring_costs`, `parliament_member`, `recurring_from_corporations` | side_services / other_recurring |
| `tp.crypto_services_income`, `crypto_services_costs` | side_services / services_income |
| `tp.cap_late_interest` | capital_foreign / capital_foreign |
| `tp.foreign_tax_{n}_notional` | capital_foreign / foreign_tax_item |
| `tp.capital_tariff_tax_withheld`, `_soli_withheld`, `_church_withheld` | capital / capital_tariff_tax |

## 10. Tests

`test_cases_e3p.py` (end to end: divorced employee with maintenance in both years; German with an Austrian pension under
the progression clause; with a Swiss pension taxed here; opening clause with costs; staking at 255.99 and 256) and
`test_nodes_e3p.py`, calculations in the comments.
