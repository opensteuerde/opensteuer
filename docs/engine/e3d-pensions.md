# E3d: pensions, pension-like benefits, civil servants and Riester

Covers gaps G-3, G-4 and G-8 for the years 2025 and 2026. Parameters live in `regeln/<year>/pensions.yaml` and
`regeln/<year>/retirement-savings.yaml`; all are `checked: true` (read against the statute text).

## 1. Pensions (`nodes/pensions.py`)

Source kind `pension`, fact `src.<id>.pension_kind`:

| Kind | Formula | Citation |
|---|---|---|
| statutory | taxable = annual amount minus exempt part. Exempt part = annual amount of the first full year (`pension_previous_years` for follow-up pensions) times (1 - taxable share of the start year), rounded up to full euros, then fixed. `pension_changed_annual` adjusts it (Satz 6). Back payments count in the annual amount. | § 22 Nr. 1 S. 3 a aa, Satz 4 to 8 |
| annuity | taxable = annual amount times yield share by age at start (`annuity_yield_share`) | § 22 Nr. 1 S. 3 a bb |
| temporary | yield share by term (`temporary_annuity_yield_share`, with age limit); term >= 80 years uses the lifetime table | § 55 Abs. 2 EStDV |
| payout | per notice line: full amount, life annuity (yield share by `pension_start_age`), difference (§ 22 Nr. 5 S. 2 Nr. 3) | § 22 Nr. 5 S. 1 to 3 |

Payout lines must not be negative and must not exceed `pension_annual`, otherwise NotSupported.
`pension_income` subtracts the 102 EUR lump sum (§ 9a S. 1 Nr. 3) once per taxpayer.
The taxable share table runs to 2058 and follows the Wachstumschancengesetz (0.5 point steps from 2023).

## 2. Versorgungsbezüge (`nodes/service_pensions.py`)

Modelled as part of an employment source (wage tax certificate line 3). Nodes: `service_pension_gross`,
`service_pension_relief`, `service_pension_income`.

- Relief = percent (table `service_pension_table` by start year of each source) of the base, capped at the
  maximum, plus the Zuschlag (maximum: base minus Freibetrag). Maximum and Zuschlag by the earliest start year.
- Months without payment reduce by 1/12 each (§ 19 Abs. 2 S. 12); all sources must agree on the gap months.
  One-off payments, arrears and costs: [e3o-employment.md](e3o-employment.md).
- Income = gross minus relief minus min(rest, 102 EUR) (§ 9a S. 1 Nr. 1 b instead of 1,230 EUR).
- Rounding: § 19 Abs. 2 EStG states none. The percentage part (Versorgungsfreibetrag) is rounded up to the cent,
  the maximum and the Zuschlag (also after the 1/12 reduction) up to full euros, the Zuschlag limit
  (base minus Versorgungsfreibetrag) up to full euros. Source: Programmablaufplan fuer den Lohnsteuerabzug
  of the BMF (§ 39b Abs. 6 EStG), section MZTABFB (`ROUND_UP` at scale 2 for FVB, at scale 0 for the maximum
  and FVBZ), identical in the 2025 and 2026 versions. R 19.8 LStR/LStH could not be opened (BMF site
  unavailable), so the rounding is an open point for the plain assessment procedure.
- `wages` excludes Versorgungsbezüge, so § 24a and the 1,230 EUR lump sum do not apply to them.
- Age relief (§ 24a): of a payout notice, the full amount (§ 22 Nr. 5 S. 1) and the difference (S. 2 Buchst. b, c)
  count; Leibrenten, the lifelong part (S. 2 Buchst. a), Nr. 4 and pension funds (S. 11) do not. Corrected on 22.12.2026,
  before that no payout counted; formula in `docs/engine/e3p-pensions-other.md`, section 2.

## 3. Civil servants

- `pension_provisions`: cap reduced by min(wages, contribution ceiling) times the contribution rate
  (§ 10 Abs. 3 S. 3), floored at 0.
- Health costs: the cap of 1,900 EUR applies (§ 10 Abs. 4 S. 2) when `civil_servant` is set.

## 4. Riester (`nodes/riester.py`)

- `riester_allowance`: basic allowance 175, youth bonus 200 (born after 1 Jan of year-25), child allowance 185 or
  300 (born 2008 or later), per child via `link.<child>.<tp>.riester_child_allowance` and the child benefit months.
  Minimum own contribution = max(60, min(4 % of prior-year income, 2,100) minus allowances); the allowance is cut
  proportionally if missed (§ 86).
- Indirect entitlement: only with joint filing, a direct spouse and own contributions of at least 60 EUR.
- `riester_deduction_claim` = min(2,100 (2,160 with indirect spouse), contributions + allowance) (§ 10a Abs. 1).
- `riester_deduction` (Günstigerprüfung, § 10a Abs. 2): the income tax is computed twice, each time after the
  reductions (§ 35, § 34g, § 35a, § 35c), the § 31 child allowance comparison and the child benefit addition:
  with the deduction (and the allowance added after the reductions) and without. The deduction applies if the
  first is strictly lower (saving higher than the allowance); otherwise 0. Both computations are
  self-contained (`tax_before_benefit` and `allowance_checks` take the income as argument), so there is no
  cycle with `income`.
- `riester_allowance_addition` is added after all reductions (§ 2 Abs. 6 S. 2; BFH 09.04.2025, X R 11/21): the
  reductions are capped by the tariff tax without the allowance. The deduction is dropped if the added
  allowance makes the final tax higher (same decision).

## 5. Assumptions

- The solidarity surcharge and church tax stay out of the Günstigerprüfung (like in § 31 S. 4).
- The youth bonus is included in the minimum-contribution reduction (literal § 86).
- The civil servant reduction caps the wages at the contribution ceiling.
- Fixed-term annuities without life dependence (Zeitrente, § 20 Abs. 1 Nr. 7) are not covered.

## 6. NotSupported

- § 22 Nr. 5 capital payouts, harmful use, Wohnförderkonto: precheck `retirement_payout_special`.
- Employee savings bonus (Sparzulage, VL): precheck `retirement_savings`.
- Several Versorgungsbezüge with different gap months; recalculation of the Versorgungsfreibetrag after changes
  (§ 19 Abs. 2 S. 10, 11).
- Indirectly entitled spouse when the direct spouse missed the minimum; indirect status without joint filing.
- EZVA, members of parliament (§ 22 Nr. 4, asked and refused), pensions starting before 1955. Foreign pensions, costs
  and the opening clause: `docs/engine/e3p-pensions-other.md`.
- The age limit 63/60 for Versorgungsbezüge is left to the user.
- Riester with the 2026 parameter `provisions.pension_contributions_max` (`checked: false`, pre-existing).
