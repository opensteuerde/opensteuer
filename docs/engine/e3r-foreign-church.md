# E3r: maintenance limit and foreign leftovers

For 2023 to 2026. "Refused" always means: the fact is asked for and the calculation
ends as `unsupported` with a reason, never with a number.

## 1. What the payer of maintenance can afford (`nodes/support_limit.py`)

BMF letters of 15.10.2025, IV C 3 - S 2285/00031/001/025 (general) and /024 (persons abroad), both from 2025 on; for
2024 and before the general letter of 06.04.2022 (BStBl I 2022 S. 617) applies, with the same formula. Examples 1 to 3 of the first letter and
example 13 of the second are tests.

`N` = net income of the year, spouses assessed jointly together:

`N = income + tax-free income - insurance contributions - taxes withheld - taxes paid + taxes refunded`

| Part | Rule | Rn. |
|---|---|---|
| income | all kinds of § 2 Abs. 1 with their losses, lump sums of § 9a deducted; capital income at the flat rate without the saver allowance | 17, 20 |
| profits (§§ 13, 15, 18) | average of this and the two previous years, investment deductions (§ 7g) added back | 18, 21 |
| tax-free income | known: benefits, tax-free part of pensions, relief of service pensions, tax-free wages, exempt foreign income, partial income; asked: the rest | 17 |
| insurance | employees: statutory contributions; pensioners: health and care; others: basic health and care | 19 |
| taxes | withheld and paid in the year, never the assessed tax: **no circular dependence** | 19, 21 |

| Supported person | Limit |
|---|---|
| spouse, also separated or divorced | none (Rn. 23) |
| everybody else, taken together | `N' x (min(50, N' div 500) - min(25, 5 (spouse) + 5 x months / 12 per child)) %`, `N' = N +` child benefit received |
| partner or other member of a community of need (Bedarfsgemeinschaft) | `(N + N of the persons + K) / heads` for each (Rn. 24) |

`K` = child benefit minus minimum maintenance (§ 1612a BGB) of the children in the community: full for common
children, half for children of the payer only (Rn. 25, 26). The deduction is cut to the limit, not refused.

Assumptions: one reduction of 5 points for the spouse, also with a former and a present one; a joint couple counts as
two heads; a child of both payers counts in full; a year before the business started counts as 0 in the average; the
limits are cut to the cent. Contributions for the insurance of children do not reduce `N` (Rn. 19: "eigene").

Refused: a person in the household and others outside at once (`support_relations_mixed`); a community of need for a
part of the year, if the payment is above the share of these months (`support_household_part_year`).

Parameters: `burdens.sacrifice_limit`, `burdens.minimum_child_maintenance` (by year), both checked.

| Entry | topic | screen |
|---|---|---|
| `hh.support_{n}_relation`, `hh.support_{n}_net_income` | support | support_person |
| `hh.support_former_spouse`, `support_tax_paid`, `support_tax_refunds`, `support_child_benefit` | support | support_net |
| `hh.support_profit_previous_1`, `support_profit_previous_2` | support | support_profit |
| `hh.support_own_social_benefits`, `_other_receipts`, `_training_aid`, `_other_tax_free` | support | support_tax_free |
| `child.{child}.support_household` | support | support_children |

The last four screens appear only when they matter (`only_with: support_...`): never for a spouse, profits only with
a business, children only with a person in the household.

## 2. Border commuters (`nodes/border_commuters.py`)

Item `abroad_{n}` of kind `wages` in Switzerland, France or Austria with `border_commuter`. The wages are taxed here
only, so the answer `unknown` to the method becomes `credit`; `exempt` contradicts it (`border_method_wrong`).

| | Switzerland | France | Austria |
|---|---|---|---|
| Rule | Art. 15a DBA, §§ 7 to 9 KonsVerCHEV | Art. 13 Abs. 5 DBA, BMF 28.12.2021 | Art. 15 Abs. 6 DBA, agreement of 18/19.12.2023 |
| Whole year, five days a week | at most 60 days without a return | at most 45 days outside the zone | at most 45 |
| Otherwise | `days <= 60 x work days / 250` passes, more than 60 fails, in between refused `border_part_time_unclear` | at most 45 and at most 20 % of the work days | the same, 20 % rounded up to whole days |
| Austria until 2023 | | | agreement of April 2019: daily return home; days of home office count; 20 % not rounded up |
| Zone | none | home and work within 20 km of the border | within 30 km |
| Employer is the state | no matter | refused | refused |
| Foreign tax | up to 4.5 % of the gross wages counts as withheld tax (Art. 15a Abs. 3, § 36 EStG, not § 34c), rounded up to full euros | not creditable (`border_tax_not_creditable`) | the same |

Conditions not met: `border_conditions_not_met`; the text sends the person to the normal rules for foreign wages.

## 3. Rent abroad taxed in Germany (`nodes/rental.py`)

The property is entered like one in Germany; `rental_credits` adds state, tax and income to the credit of § 34c per state.

| `rental_abroad_method` | State | Result |
|---|---|---|
| `credit` | any | computed |
| `unknown` | without a treaty (§ 34c Abs. 1), or Switzerland (Art. 24) and Spain (Art. 22 Abs. 2) | computed with credit |
| `unknown` | any other | refused `foreign_method_unknown` |
| `exempt` | the states above | refused `rental_abroad_credited` |
| `exempt` | any other | refused `rental_abroad`: enter it as foreign income |

A loss in the EU or EEA counts in full, elsewhere it is refused (`foreign_loss`, § 2a Abs. 1 Satz 1 Nr. 6). Also refused:
monument, special and declining depreciation outside their area (`rental_abroad_relief`), sale (`rental_abroad_sale`),
rent of a person who lives abroad all year (`rental_abroad_not_taxable`).

## 4. Foreign tax and trade tax (§ 35 Abs. 1 Satz 4 EStG)

The credit of § 34c comes first; the maximum of § 35 uses the tariff tax after it. If the foreign tax falls on commercial
income the case stays refused (`foreign_tax_and_trade_tax`): the foreign establishment bears no trade tax and would have to
be taken out of the maximum.

## 5. Limited liability (`nodes/limited_liability.py`, form ESt 1 C)

`limited_liability` with `lives_abroad`; only for a single person.

| Step | Rule | Citation |
|---|---|---|
| wages | only if an assessment is mandatory or applied for by a citizen of the EU, the EEA or Switzerland living there | § 50 Abs. 2 S. 1, 2 Nr. 4, S. 7, 8 |
| work expenses | lump sum by months with wages (days: 1/360) | § 50 Abs. 1 S. 6 |
| special expenses | donations and transfer payments; for wages also pension, basic health and care insurance and the lump sum of § 10c by months, at most the wages after costs | § 50 Abs. 1 S. 4 to 6 |
| tariff | taxable income + basic allowance; the allowance stays up to the wages after costs and the deductions of Satz 5 | § 50 Abs. 1 S. 2 |
| foreign income | raises the rate only with wages; the rate for the raised income applies to the taxable income itself | § 32b Abs. 1 S. 1 Nr. 5, § 50 Abs. 1 S. 3 |
| left out | children, burdens, §§ 35a, 35c | § 50 Abs. 1 S. 4 |

Refused: spouses (`limited_joint`), wages settled by the wage tax (`limited_wages_final`, `limited_wages_no_choice`),
capital income (`limited_capital`), tax withheld under § 50a and the mobility premium (`limited_withheld`), extended
liability of § 2 AStG (`limited_extended`), income the treaty limits (`treaty_limited_income`), special rates
(`limited_special_rates`): how the added allowance goes together with §§ 34, 34b is not stated.

## 6. A year with a move

- **Children:** months in which a parent has a home in Germany on at least one day (§ 32 Abs. 6 S. 5, R 32.3 S. 4 EStR), also
  if German income of the time abroad is included (§ 2 Abs. 7 S. 3).
- **Church tax:** `church-tax.move_abroad_rule` says whether the yearly amount is split by months, `move_abroad_months` for which
  states the months are known: from the month after the move here to the month of the move away. A split without known
  months is refused (`church_tax_while_abroad`). Both tables are `checked: false`; the notes name the text read per state.

| Rule | States | No German income from the time abroad | Such income included |
|---|---|---|---|
| 2 | BB, BE | full amount | by months |
| 2 | NW, RP | full amount | refused: first and last month not read |
| 1 | MV, NI, SN | full amount | refused: not stated |
| 2 / 1 | SL | full amount | 2023, 2024 by months; 2025, 2026 refused: cut off in the text read |
| 3 | ST | by months | by months |
| 3 | BW | refused: first and last month not read | refused |
| none | BY, HB, HE, HH, SH, TH | refused: no text on file | refused |

- Refused as well: a member who moved and is assessed with a spouse, a couple of members of whom one lives abroad all year,
  and a second change (other state, joining or leaving) in the same year. A person who lives abroad all year owes none.

## 7. Capital income of a person who lives abroad

It counts for the limits of § 1 Abs. 3 although it is taxed at a flat rate (BFH 12.08.2015, I R 18/14). As a rule a treaty limits
the German tax on it, so all of it counts as not taxed here (Satz 3), which can only refuse a case, never grant one. It does not
raise the rate: § 2 Abs. 5b, WA-ESt line 14 and ESt 1 C line 43 leave it out; the BFH left this open.

## 8. Entries

Parameters of every year: `foreign.swiss_border_withholding_max`, `border_days_away_max`, `border_days_away_share`,
`swiss_border_reference_days`, `border_share_rounded_up`, `states_with_rent_credited`, `church-tax.move_abroad_rule`, `move_abroad_months`.

| Entry | topic | screen |
|---|---|---|
| `tp.{taxpayer}.` residence_from, residence_until, income_here_while_abroad (members) | abroad_residence | residence_period |
| `tp.{taxpayer}.` limited_liability | abroad_residence | residence_conditions |
| `tp.{taxpayer}.` limited_extended, capital_abroad_income | abroad_residence | residence_money |
| `tp.{taxpayer}.` limited_wage_assessment, limited_wage_months, limited_wage_days | employment | limited_wages |
| `tp.{taxpayer}.abroad_{n}_` border_days_away, border_full_time, border_work_days, border_obstacles, border_gross | abroad_income | abroad_border |
| `src.{source}.` rental_abroad_state, rental_abroad_method, rental_abroad_eu_eea, rental_abroad_tax | rental | rental_abroad |

The tiles `border_commuter` and `limited_liability` are gone: both cases are asked where they occur.
