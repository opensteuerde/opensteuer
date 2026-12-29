# E3b-2 – small deductions and the energy efficiency reduction, VZ 2025 and 2026

Adds § 33a Abs. 1 and 3 (support), § 33b Abs. 4, § 10 Abs. 1 Nr. 7, § 10 Abs. 1a Nr. 2 to 4 and § 35c EStG
to the engine, and rejects § 10b Abs. 1a and § 3 Nr. 26/26a. Texts read on gesetze-im-internet.de on
21.12.2026 (current wording). The amendment lists on buzer.de show for each section that the amounts below are
unchanged between VZ 2025 and VZ 2026, except § 3 Nr. 26/26a (see "NotSupported").
Coverage: `docs/ABDECKUNG.md`.

## Parameters

| key | VZ 2025 and 2026 | citation | checked |
|---|---|---|---|
| `burdens.support_max` | 12,096 (2025), 12,348 (2026): basic allowance | § 33a Abs. 1 Satz 1 with § 32a Abs. 1 Satz 2 Nr. 1 | true (existing) |
| `burdens.support_own_income_allowance` | 624 | § 33a Abs. 1 Satz 5 | true (existing) |
| `burdens.survivors_lump_sum` | 370 | § 33b Abs. 4 | true (existing) |
| `special-expenses.vocational_training_cap` | 6,000 | § 10 Abs. 1 Nr. 7 Satz 1 | true |
| `reductions.energy_rate_first_years` | 7 % | § 35c Abs. 1 Satz 1 | true |
| `reductions.energy_cap_first_years` | 14,000 | § 35c Abs. 1 Satz 1 | true |
| `reductions.energy_rate_third_year` | 6 % | § 35c Abs. 1 Satz 1 | true |
| `reductions.energy_cap_third_year` | 12,000 | § 35c Abs. 1 Satz 1 | true |
| `reductions.energy_cap_total` | 40,000 | § 35c Abs. 1 Satz 5 | true |
| `reductions.energy_audit_rate` | 50 % | § 35c Abs. 1 Satz 4 | true |

No entry has `checked: false`. For 2025 the notes cite the amendment history instead of a 2025 text.
New rounding: `auf_euro` in `steuerkern.geld` (round up to the next full euro, § 33a Abs. 3 Satz 1).

## § 33a Abs. 1, 3 – node `support_deduction` (assessment, part of `extraordinary_burdens`)

Facts: `hh.support_paid` (total of the own payments, optional), `hh.support_persons` (count, 0 to 10, required
as soon as `support_paid` > 0) and per person n (`hh.support_<n>_`): `paid` (own payments), `months` (full
months of support, 0 to 12), `conditions_met` (required yes/no), `paid_by_others` (default 0), `own_income`
(own income and benefits of the support months, default 0), `training_aid` (default 0), `insurance` (basic
health and care contributions paid for the person and not used elsewhere, default 0), `abroad` (default no).

For each person with `conditions_met`:

1. `yearly = support_max + insurance` (Satz 1 and 2).
2. `prorated = ceil(yearly * months / 12)` to the full euro (Abs. 3 Satz 1).
3. `available = max(0, prorated - max(0, own_income - 624 * months / 12) - training_aid)` (Satz 5). The 624 EUR
   are an amount named in Abs. 1, so Abs. 3 Satz 1 reduces them by month. The sacrifice limit (Opfergrenze)
   caps the sum, see `e3r-foreign-church.md`, 1. Own income of months without support is not an input at all
   (Abs. 3 Satz 2), training aid counts only for the support months (Abs. 3 Satz 3).
4. `deduction = min(paid, available * paid / (paid + paid_by_others))`, cents cut off (Satz 7: the part of the
   payer's share in all payments). If nobody paid, 0.

The node sums the persons. Joint filing: the spouses are one payer, the cap exists once per supported person.
Without `conditions_met` (legal duty to support, no allowance or child benefit for the person, no relevant
assets, Satz 3 and 4) the person gives 0. The deduction is taken from the total income and is not reduced by
the reasonable burden; § 33 for the same costs is excluded (Abs. 4), the node does not touch `illness_costs`.

Consistency: the listed `paid` amounts must add up to `hh.support_paid`, otherwise the facts contradict each
other and the node is NotSupported (replaces the E3a safety net, which rejected any `support_paid` > 0).

## § 33b Abs. 4 – node `survivors_lump_sum` (taxpayer)

370 EUR per taxpayer with fact `tp.<id>.survivors_pension` (yes/no, default no). Each spouse has it on their
own. Added to the lump sums in `extraordinary_burdens`.

## § 10 Abs. 1 Nr. 7 – node `vocational_training_deduction`

Fact `tp.<id>.vocational_training_costs`: `min(costs, 6,000)` per taxpayer, each spouse with the full cap
(Satz 2). Costs of a second training are work expenses (other node family) and not an input here.

## § 10 Abs. 1a Nr. 2 to 4 – nodes `transfer_support_deduction`, `equalisation_deduction`

Facts `tp.<id>.transfer_support_paid` (Nr. 2), `equalisation_avoidance_paid` (Nr. 3) and
`equalisation_paid_taxed` (Nr. 4, only the part of the underlying income that the payer pays tax on). The law
sets no cap for any of them; the amounts are deducted as paid. Conditions (kind of transferred asset, consent
of the recipient, recipient with unlimited tax liability) are part of the question texts, the tax identification
numbers are form fields. All three, and the Nr. 7 amount, belong to the expenses that the § 10c lump sum
replaces (`special_expenses_lump_sum`; § 10c names "Absatz 1a" and Nr. 7).

## § 35c – node `energy_reduction` (assessment)

Facts: `hh.energy_objects` (count, 0 to 10) and per object n (`hh.energy_<n>_`): `completion_year` (required),
`costs` (the taxpayer's costs of the measure without the consultant, required), `audit_costs` (default 0),
`prior_claims` (reductions of earlier years for this object, default 0), `certificate` (required yes/no),
`conditions_met` (required yes/no: building older than ten years, exclusive own use, payment by transfer,
no other deduction or subsidy of the costs), `co_owned` (default no).

Per object, age = year - completion_year:

- age 0 and 1: `min(7 % of costs, 14,000)`; age 2: `min(6 % of costs, 12,000)`; later: 0 (cents cut off).
- age 0 only: plus 50 % of `audit_costs`, inside the yearly cap (corrected in E3j: BMF letter of 21.08.2025,
  Rn. 56 with example 10). Co-owned objects: see `e3j-small-gaps.md`, section 6.
- the object total is limited to `40,000 - prior_claims` (Satz 5, includes the consultant share).
- no certificate or conditions not met: 0 (not NotSupported; the user answers no).

Sum over the objects, then limited to the tax that is left: the node is `min(claim, max(0, tariff tax - § 35
reduction - § 34g - § 35a))` ("vermindert um die sonstigen Steuerermäßigungen"; § 35 Abs. 1 itself excludes
§ 35c). It is the last reduction in `assessed_income_tax` and in `tax_before_benefit` (child allowance
comparison, § 31). Unused amounts are not carried over; the next year's claim is independent.
The church tax base is `assessed_income_tax + trade_tax_reduction`; as with § 34g and § 35a, the limit by the
tax is not recomputed for it (open point).

## NotSupported and not modelled

- Support: totals that contradict each other, negative
  amounts; the proof conditions (identification number, payment by transfer, Satz 9 to 12) are the user's
  responsibility. Support for a divorced spouse stays the separate node `maintenance_deduction`
  (13,805 EUR, without the increase for insurance contributions).
- Survivors lump sum of a child and its transfer to the parents (§ 33b Abs. 5).
- § 10b Abs. 1a (foundation's capital stock) and § 35c with several owners: computed since E3j
  (`e3j-small-gaps.md`, sections 5 and 6).
- § 3 Nr. 26/26a (trainer allowance, volunteer allowance): not in the engine. Employees get the exemption in
  the wage tax certificate, so `gross_wage` is already net of it. For self-employed income the engine has only
  `profit` and not revenue and expenses; the Satz 2 rule (expenses only above the exempt revenue) cannot be
  applied. Statute values: 2026 3,300 and 960 (Neuntes Gesetz zur Änderung von Vorschriften im
  Steuerberatungsrecht sowie im Steuerrecht, BGBl. 2026 I Nr. 197, effective 01.01.2026), 2025 3,000 and 840
  (read for E3g). Computed since E3g, see `e3g-business.md`.

## Catalogue and interface

`catalogue/base.yaml` has the new keys; indexed groups use `{n}` (`hh.support_{n}_*`, `hh.energy_{n}_*`) with
the counts `hh.support_persons` and `hh.energy_objects`. The web interface (`web/src/plan.ts`) asks each group
once per counted person or object, one after the other. Start check: `support_payments` became `support_abroad` (gone since E3h);
`energy_measures` and `vocational_training` are gone (supported); `foundation_donation` and
`volunteer_allowance` are new. Nodes with German texts: `survivors_lump_sum`, `support_deduction`,
`vocational_training_deduction`, `transfer_support_deduction`, `equalisation_deduction`, `energy_reduction`.
