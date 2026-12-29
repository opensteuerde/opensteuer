# E3c – family status, separate assessment and allowance transfers, VZ 2025 and 2026

Covers splitting for widows and in the year of a dissolution, the § 26 checks, the allocation of
expenses in separate assessment, the transfer of child allowances, foster, step and grandchildren, disabled
children over 25, and childcare costs in the year the child turns 14.

Sources: § 26, § 26a, § 26b, § 24b, § 31, § 32, § 32a, § 46, § 10 Abs. 1 Nr. 5 EStG read on gesetze-im-internet.de
on 21.12.2026 (current wording). buzer.de shows that § 26 (last change 2013), § 26a (2020) and § 24b (2023) are
unchanged for VZ 2025 and 2026, and that § 32 Abs. 6 Satz 6 to 14 and § 32a Abs. 6 are word for word the same in the
version valid until 31.12.2025 (`https://www.buzer.de/gesetz/4499/al0-233617.htm` and `al0-233618.htm`); the 2026
amendments change only amounts. BFH 28.11.2019, III R 11/18 (caps per spouse after halving the expenses).

## Parameters

No new tax parameter. The statutory amounts used are the existing, checked ones in `regeln/<year>/children.yaml`
(child allowance 3,336 / 3,414, care allowance 1,464, child benefit 255 / 259, age limits 18 and 25) and
`special-expenses.yaml` (childcare rate 80 %, cap 4,800, age limit 14). The structural numbers (12 months, one half,
units 0 to 2 of the per-parent amount) stay in the code as in E1a.

## Splitting tariff (`family.splitting_tariff`)

| case | rule |
|---|---|
| joint assessment | splitting, § 32a Abs. 5 |
| separate assessment | basic tariff (§ 32a Abs. 6 Satz 2) |
| single, spouse died in the previous year | splitting if `joint_conditions_at_death` and not `married_again` (§ 32a Abs. 6 Satz 1 Nr. 1) |
| single, marriage dissolved in the year | splitting if `joint_conditions_before_dissolution`, `former_spouse_remarried` and `former_spouse_new_marriage_qualifies` (Nr. 2 a to c) |
| otherwise | basic tariff |

The node feeds `tariff_tax`, the solidarity surcharge threshold (§ 3 Abs. 3 SolZG, splitting cases of § 32a Abs. 5 and
6) and the reasonable burden row of § 33 Abs. 3. Joint-only rules (saver allowance, § 10 caps, § 10d thresholds, the
doubling of § 10c) stay tied to joint assessment.

Facts (`tp.<id>.`): `spouse_death_date`, `joint_conditions_at_death`, `marriage_dissolved_date`,
`joint_conditions_before_dissolution`, `former_spouse_remarried`, `former_spouse_new_marriage_qualifies`,
`married_again` (default false), `marriage_conditions_in_year` (default true).

Validation (§ 26 Abs. 1): joint and separate assessment are rejected (NotSupported) if `marriage_conditions_in_year`
is false. Spouses divorced in the year keep the choice if `joint_conditions_before_dissolution` (Satz 1 Nr. 3), unless
the former spouse married again and `former_spouse_new_marriage_qualifies` (Satz 2: only the new marriage counts);
if the taxpayer married again, the assessment is the one of the new marriage. Single assessment is rejected if `marriage_conditions_in_year` is true, if the taxpayer
married again, or if the spouse died in the year while the conditions held at the death (the survivor then chooses).
Worked example, 2026, taxable 100,000: half 50,000, tariff 10,548, doubled 21,096 (basic tariff 30,864); 2025: 21,382.

§ 46 Abs. 2 Nr. 6 (mandatory assessment): the marriage ended in the year by death or dissolution and the taxpayer
(`married_again`) or the former spouse (`former_spouse_remarried`) married again. It replaces the E3a safety net
`hh.remarried_in_year`.

## Separate assessment (§ 26a)

`hh.separate_expenses_halved` (default false). Default (§ 26a Abs. 2 Satz 1): special expenses, extraordinary
burdens and the reductions of § 35a and § 35c count for the spouse who bore them, so the household amounts entered
are what the taxpayer bore. With the joint application (Satz 2) the amounts are the total of both spouses and each
takes half, cents rounded down (`shared_amount`). Caps apply per spouse to the half amount (BFH III R 11/18).
Covered: `hh.church_tax_paid_other`, `church_tax_refunded`, `donations`, `party_donations`, `illness_costs`,
`craftsmen_labour`, `household_services`, `household_minijob`, costs and audit costs of energy objects. Amounts of
the person (`tp.<id>.…`) and child costs (`costs_borne_by_both`) are the taxpayer's own and unchanged. The task text
named "half each by default"; the statute makes who bore the costs the default and half each the application case.

§ 24b in separate assessment: 0. Spouses meet § 26 Abs. 1 and are not "allein stehend" (§ 24b Abs. 3 Satz 1); the
fact `single_parent_months` is no longer needed there.

## Child allowance transfers (`link.<child>.<taxpayer>.allowance_transfer`)

| value | effect | conditions (facts) |
|---|---|---|
| `received_maintenance` | + one unit (3,414 and 1,464 for 2026) for each status month except months with advance maintenance | `maintenance_fulfilled_by_me`, `other_parent_maintenance_not_met`, `advance_maintenance_months` (Satz 6, 7) |
| `given_maintenance`, `given_relative` | share 0 | none (the other side applied, Satz 6, 10) |
| `received_care` | + one unit of the care allowance for the minor status months | no `care_transfer_objected` (Satz 8, 9) |
| `given_care` | the own care allowance is lost for the minor status months | no `care_transfer_objected` |
| relation `step_or_grandparent` | share `transfer_from_parents` (1 or 2) | `transfer_agreed` and (`child_in_household` or `maintenance_obligation`) (Satz 10, 11) |

Nodes: `child_allowance_share` (units per month), `child_transfer_months` (Satz 6), `child_care_transfer_months`
(Satz 8, signed). `child_allowances_full = 3,414 x (months x share + transfer months) / 12 + 1,464 x (that +
care months) / 12`. Child benefit credit follows the child allowance share (§ 31 Satz 4 Halbsatz 2), so the extra
months of Satz 6 count with one more unit; Satz 8 does not change it. Example 2026, child 12 months, Satz 6 transfer:
allowances 9,756, credit 259 x 24 / 2 = 3,108; with 3 advance-maintenance months 8,536.50 and 2,719.50.
Foster children (§ 32 Abs. 1 Nr. 2) use `other_parent_full_share` for "the child stands in a relation to the taxpayer
alone" (§ 32 Abs. 6 Satz 3 Nr. 2). The claim kind `transfer_child_allowance` is removed (the app rejects it as
unknown).

## Disabled child over 25, childcare costs

`child.<id>.disabled_over_25` (cannot support itself because of a disability) with `disability_before_25` (Nr. 3):
status in every month from the birth month or January; the same pair lifts the age limit of § 10 Abs. 1 Nr. 5.
Childcare costs in the year the child turns 14: costs x (months at whose start the child is under 14) / 12, then
80 % and the cap (4,800, not prorated). Example: turns 14 on 1.9.2026, costs 1,200: 8 / 12 x 1,200 = 800, 80 % = 640.

## NotSupported (stays)

- `hh.eu_spouse_or_unlimited_by_application`: replaced by the residence questions of E3h (`e3h-foreign.md`).
- Transfers with joint assessment; step or grandchildren in joint assessment keep the doubled share.
- Half-each application with support payments (§ 33a Abs. 1) and with foundation donations or foreign tax.
- § 24b in the year of the spouse's death with separate assessment (months after the death).
- A new marriage without the § 26 conditions filed as single.

## Assumptions

- The month rule for the 14th birthday is the one of § 32 Abs. 3 (a month counts if the child is still under 14 at
  its start); the BMF letter of 14.03.2012 was not read for a day-exact rule.
- "Im Wesentlichen" in Satz 6 is left to the user's yes/no answer (the help text names three quarters of the
  maintenance owed as the usual measure).
- Care allowance transfer (Satz 8) is limited to months in which the child is under 18 at the start of the month.
