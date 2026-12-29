# E3i-2: rules of earlier years

What the engine does differently before 2025. The differences are parameters of the year, no node asks for a year number.
Values and sources: `regeln/<year>/`, `regeln/QUELLE.md`. Questions and forms: `docs/app/e3i-years.md`.

## Pay taxed at the reduced rate (`nodes/_wage_certificate.py`)

Until 2024 the employer taxed severance and pay for several years at the reduced rate (§ 39b Abs. 3 Satz 9 and 10 EStG,
repealed from 2025 on). The certificate shows them beside the gross wage. `employment.reduced_wages_in_gross` is `0` in
these years:

| Certificate | Fact | Use |
|---|---|---|
| Nr. 9 | `service_pension_multi_year` | added to the gross wage |
| Nr. 10 | `reduced_wages` | added to the gross wage; at most `severance` + `multi_year_wage` |
| Nr. 11 to 13 | `reduced_wage_tax`, `reduced_solidarity_withheld`, `reduced_church_tax_withheld` | credited with Nr. 4 to 6 |

`severance` and `multi_year_wage` hold the whole amounts, from Nr. 10 and Nr. 19. If Nr. 10 is higher than both together,
the case is refused (`reduced_wages_unexplained`): the reduced rate would be given or missed without a reason.
Not asked: Nr. 14, the church tax withheld for the spouse, like Nr. 7 (named by the import of the certificate).

## Mandatory assessment (`nodes/tax.py`)

- § 46 Abs. 2 Nr. 3 EStG until 2025: any refund of health contributions (`mandatory_assessment_refund_threshold` = 0; the 410
  EUR apply from 2026, § 52 Abs. 36 Satz 3), or a minimum lump sum above the contributions. The lump sum is
  12 percent of the wage, at most 1,900 EUR, in class III 3,000 EUR (`employment.minimum_health_allowance`).
- § 46 Abs. 2 Nr. 5: wages taxed at the reduced rate.

## Other shapes

| Rule | Parameter |
|---|---|
| Childcare: two thirds until 2024, four fifths from 2025 (§ 10 Abs. 1 Nr. 5) | `special-expenses.childcare_share` |
| Savings bonus: own income limits for funds and building savings (§ 13 Abs. 1 5. VermBG) | `employment.savings_bonus_income_limit`, `savings_bonus_building_income_limit` |
| Small photovoltaic systems: limits before 2025 for every system (§ 52 Abs. 4 Satz 28) | `rental.pv_new_rules_from_year` |
| 75 percent for electric cars (§ 7 Abs. 2a): no window before July 2025 | `business.electric_window` missing |
| Border commuters to Austria: until 2023 days with home office count and the 20 percent are not rounded up | `foreign.border_share_rounded_up` |
| § 32c: assessment year of the smoothing | `agriculture.smoothing_assessment` |
| Moves: the lump sum of the day of the move | `employment.moving_amounts` |
| Loss carryforward above the threshold: 60 percent until 2023, 70 percent 2024 to 2027 | `loss.carryforward_share_above` |
| Funds: a negative base rate (3 January 2022: -0.05 percent) gives no advance lump sum | `capital.advance_lump_sum_base_rate_previous_year` |

## Energy lump sum of pensioners (`nodes/recurring.py`)

Paid in December 2022, to some only in 2023. § 22 Nr. 1 Satz 3 Buchst. c EStG taxes it in full. It is no Leibrente of
Buchst. a, so § 24a counts it. `pension_energy_payment` is added to the recurring payments and shares the lump sum of 102
EUR. Only the catalogue of 2023 asks for it. For retired civil servants it is part of the gross wage on the certificate.

## Church tax

The rules of a state are stored only as far as a church tax law or resolution of the year was read. Where a couple with one
member would need a rule that is missing (special fee, split), the engine refuses (`church_rule_missing`).
In 2024: HE, RP and SL have no rules; ST, TH, BB, BE, MV, HH and SH only the cap; SN, NI and NW are complete.
2023 is the same; its notices of NI and NW name the same rates and the same table of the special fee.
