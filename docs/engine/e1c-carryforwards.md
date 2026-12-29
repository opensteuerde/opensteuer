# E1c – loss deduction and carry-forwards, VZ 2026

Adds § 10d EStG (carryback, carry-forward, minimum taxation) and the donation carry-forward of § 10b
Abs. 1 Satz 9 and 10 to the E1a engine (`e1a-employees.md`). Carry-forwards belong to a taxpayer, not to a
household (ADR-0001 § 2). The law was read verbatim on gesetze-im-internet.de on 16.12.2026: § 10d Abs.
1 to 4, § 52 Abs. 18b Satz 2 and 3, § 10b Abs. 1 Satz 9 and 10, § 62d EStDV.

## Principles

- `total_income` stays the Gesamtbetrag der Einkuenfte (GdE) before any loss deduction. § 33 Abs. 3 and the
  § 10b 20 % limit use it. The new node `loss_deduction` is subtracted in `income`, before special
  expenses and extraordinary burdens (§ 10d "vorrangig vor Sonderausgaben ...").
- A loss arises only when the sum of income of a taxpayer is below 0 (after offsetting, joint: between
  spouses). Where the law leaves an allocation open the engine raises NotSupported.
- Pure arithmetic lives in `steuerkern/losses.py` (numbers only); nodes in `nodes/losses.py`; several years
  in `steuerkern/years.py`.

## Inputs

| input | meaning |
|---|---|
| `Assessment.carryforwards` | opening balances per taxpayer and pot (`loss_10d`, `large_donation`, others) |
| fact `tp.<id>.loss_carried_back` (A) | part of this year's loss carried back; required when a loss arises, unless waived |
| claim `waive_loss_carryback` | § 10d Abs. 1 Satz 6: no carryback at all (all or nothing since VZ 2022); one claim per assessment |
| fact `hh.loss_carryback_received` (A) | loss of a following year deducted from this year (set by `calculate_years`) |

## Parameters (`regeln/2026/loss.yaml`, all `checked: true`)

`carryback_cap` 1,000,000, `carryback_cap_joint` 2,000,000, `carryback_years` 2, `carryforward_threshold`
1,000,000, `carryforward_threshold_joint` 2,000,000, `carryforward_share_above` 70 %.
The 70 % version of § 10d Abs. 2 applies from VZ 2024 (§ 52 Abs. 18b Satz 3).

## Nodes

- `loss_arising` [taxpayer]: negative sum of income. Joint: spouses offset first, a net loss is split by
  the ratio of the spouses' own negative sums (§ 62d Abs. 2 Satz 2 EStDV applied to the loss year).
- `loss_opening` [taxpayer]: balance `loss_10d`. Unknown taxpayer, duplicate pot entry or negative amount
  raise NotSupported.
- `loss_carried_back` [taxpayer]: the fact, or 0 with the waiver claim; stated carryback without a loss, or
  with the waiver, or above the loss raises NotSupported. Missing fact with a loss: incomplete.
- `loss_available_for_carryback`: loss, capped at 1,000,000 / 2,000,000 (joint).
- `loss_carryback_received`: from the fact; at most the positive total income.
- `loss_carryforward_deduction`: min(balance, limit) where limit = base up to the threshold plus 70 % of
  the excess; base = `total_income` minus carryback received (carryback first, Satz 3).
- `loss_deduction` = carryback received + carry-forward deduction.
- `loss_used` [taxpayer]: share of the deduction of a taxpayer. If the balances of both spouses are only
  partly deductible the law gives no allocation: NotSupported.
- `loss_carryforward_closing` [taxpayer]: opening + arising - carried back - used (§ 10d Abs. 4 Satz 2).
- `donation_opening`, `donation_carryforward_closing` [taxpayer]: pot `large_donation`. The pool
  (carry-forward plus current donations) is deducted up to 20 % of `total_income`; the rest goes forward.
  Joint with a remainder and current donations or with several holders: NotSupported (allocation unknown).
- `donations_deduction` uses the pool. Deductible: min(pool, 20 % cap, max(0, second base)), the second
  base being total income minus loss deduction, provisions and § 10c lump sum (§ 10b Abs. 1 Satz 9). The
  rest, in a loss year all of it, is carried forward.

## Result and several years

`TaxResult.loss_arising`, `.loss_available_for_carryback`, `.carryforwards` (origin `previous_result`;
None when a balance is undeterminable). `calculate(..., rules_directory=...)` exists for tests with
synthetic years.

`calculate_years(assessments)`: consecutive years, same taxpayer ids. Loss amounts and total income of a
year do not depend on carry-forwards, so one planning pass suffices: per loss year (ascending) the loss
goes into year -1 and then -2 with one cap for both, then each year is computed with its opening balances.
The carryback has priority over the carry-forward of the receiving year (Satz 3), so the carry-forward
used there shrinks and the rest rolls on. Opening balances in the input win (origin `separate_finding`);
a different computed value is returned in `differences`. Losses that could go to years outside the chain,
or to a year with another filing status, are returned in `hints` (apply for an amendment, § 10d Abs. 1
Satz 4) and never dropped silently. A user fact `loss_carried_back` or the waiver stops the automation.

## Not supported (NotSupported)

Joint partial carry-forward use with two holders; joint donation excess that cannot be allocated; invalid carry-forward entries; holdings (E1b). Carryback across a change of filing
status is only a hint. Other pots (`capital_loss_shares`, `capital_loss_other`, `other_services_22_3`,
`private_sales_23`, `commercial_animal_15_4`) pass through unchanged; their use came with E1b part B (capital, `other_services_22_3`, `private_sales_23`). § 10b Abs.
1a (Vermoegensstock) is out of scope.

## Deviations and open legal points

1. OPEN: cap of the carryback applied to both preceding years together (Satz 1 names the cap, Satz 2 is
   silent). Matches a reading of the statute, no primary source.
2. OPEN: minimum taxation base is the GdE after the carryback received. Same status as point 1.
3. The 70 % share is cut to the cent (`ab_cent`); the law gives no rounding.
4. § 24a and § 24b reliefs do not increase a loss (R 10d EStR / H 10d EStH not read; decided by statute).
5. § 10d Abs. 1 Satz 3 (§ 34a Abs. 3 amounts reduce the target GdE) is not modelled because no profit
   income exists yet. E1b MUST add a guard (NotSupported) as soon as profit income can occur.
6. The waiver claim is per assessment: in a joint assessment both spouses must apply (Satz 6), so one claim
   per assessment is correct.
7. Order of carry-forward and current donations does not change the sums, so it is not modelled.
8. Partial carryback is impossible since VZ 2022. Inside the chain `calculate_years` always computes the
   carryback; a stated `loss_carried_back` that differs is replaced and listed in `differences`. A value
   with origin `assessment_notice` is booked into the targets (nearest year first); if it does not fit
   completely, NotSupported. A stated value above cap or loss is NotSupported in the node.
9. A preceding year inside the chain that is INCOMPLETE makes the loss year incomplete (it does not prove
   that the loss does not fit, Satz 2); another filing status or an unsupported target is NotSupported.
   Years outside the chain give a hint.
10. Stated `loss_carried_back` values are resolved per key with `resolve_facts` (origin priority, so a
    user value beats an `assessment_notice` value in any order); a conflict is NotSupported. Planning
    problems (other filing status, unsupported target year, notice amount that does not fit, conflict)
    never abort `calculate_years`: only the loss year gets status UNSUPPORTED with the reason (its bookings
    are rolled back, `carryforwards` is None, so later years get a roll warning). Other years keep results.
