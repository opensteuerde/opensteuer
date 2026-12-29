# E3n: burdens, adult children, donations abroad

Years 2025 and 2026. Read on 22.12.2026: §§ 10, 10b, 32, 33, 33a, 33b, 34g, 35a and 35c EStG on
gesetze-im-internet.de with their amendment history on buzer.de; EStR and EStH 2025 on §§ 32, 33, 33a and 33b; BMF
09.11.2016 (§ 35a), BMF 14.03.2012 (childcare), BMF 28.06.2013 (transfer of child allowances), BMF 21.08.2025 (§ 35c); BFH
VI R 46/18, VI R 22/16, VI R 33/20; the official guides 2025 to the annexes Außergewöhnliche Belastungen, Kind,
Haushaltsnahe Aufwendungen, Energetische Maßnahmen.

New parameters, the same in both years, all `checked: true`: `burdens.care_lump_sum_helpless` 1,800,
`burdens.household_saving_days_per_year` 360, `children.child_age_limit_job_seeking` 21,
`children.child_transition_max_months` 4, `children.child_max_weekly_hours` 20 (named in the question only). Values that
differ between the years and are reused: `burdens.support_max` 12,096 / 12,348, `reductions.party_donation_reduction_cap`
825 / 1,650. The childcare values of § 10 Abs. 1 Nr. 5 (80 %, 4,800) are the same in 2025 and 2026.

## 1. Burdens (`nodes/other_burdens.py`, `nodes/burdens.py`; § 33, § 33b)

The common case stays one question: `hh.illness_costs`, medical costs after refunds. Everything else is behind the tile
"Pflege, Bestattung, große Kosten".

- `burden_costs` = illness + travel lump sums + own care + care of others + disability + funeral + other costs
- `illness_burden` = max(0, `burden_costs` - `reasonable_burden`)
- `own_care_costs` = max(0, costs - refunds - `household_saving`), 0 with the disability lump sum (§ 33b Abs. 1,
  R 33.3 Abs. 4 EStR). The person chooses with `disability_single_costs`; the answer is required once there are own care costs.
- `household_saving` = `support_max` x months / 12 + `support_max` x days / 360, only if the own household was given up
  (R 33.3 Abs. 2 EStR), for each spouse separately (BFH VI R 22/16)
- `care_costs_for_others`: only the care itself, housing and food are maintenance (§ 33a Abs. 1). For the same person either
  these costs or the care lump sum (§ 33b Abs. 6 Satz 1): `care_others_choice`.
- `funeral_costs` = max(0, costs - payments - estate). The estate has to be answered.
- `care_lump_sum`: mark H gives 1,800 with any grade, not in addition (§ 33b Abs. 6 Satz 4)

Not deductible, said in the help: lawsuit costs unless the livelihood was at stake (§ 33 Abs. 2 Satz 4), diet food (Satz 3).

### Share for § 35a

`burden_services_share` X = min(care services, mini-job and craftsmen inside the burdens; reasonable burden; `burden_costs`).
The reasonable burden falls first on the costs that § 35a covers too (BMF 09.11.2016, Rn. 32). Which of the three kinds
they are is open, so the reduction is min(R without them + 20 % x X, R with all of them), R within the caps.

## 2. Adult children (`nodes/adult_children.py`; § 32 Abs. 4)

`education_months` is gone: it was optional, and without it a child from 18 on silently had no month. Now
`training_all_year` is required for every child from 18 to 24, and otherwise up to two periods as on the form.

- A month counts if on one day of it the child is in training, service or search for a place and not harmed by work
  (monthly principle, R 32.3 EStR, DA-KG A 20.4).
- A break of at most four full calendar months between two sections belongs to them; of a longer one nothing counts
  (DA-KG A 16). A section of the year before or after may be entered for this.
- After the first completed training, days with work above 20 hours a week do not count (Satz 2, 3). Up to then work
  does no harm. The exceptions (mini-job, training contract, up to two months above the limit) are in the question.
- Seeking work counts under 21, whatever training was finished (Nr. 1). A disabled child counts as before (Nr. 3).

`child_education_months` holds the months of training only; it limits the allowance of § 33a Abs. 2.

## 3. Agreed splits and refunds between parents

Percent fields, only for parents who do not file jointly and each have half; empty means half:
`education_share_percent` (Kind 55, § 33a Abs. 2 Satz 5), `disability_share_percent` (63, also for the survivors lump sum) and
`travel_share_percent` (66, § 33b Abs. 5 Satz 3), `school_share_percent` (58) and `childcare_share_percent` (73) of the cap
if both bear costs. `child_survivors_transfer`: 370 EUR (62). `childcare_refund` reduces the costs (68).

Corrected on the way: a parent who received the transferred child allowance gets the whole disability lump sum (§ 33b Abs. 5
Satz 2), not half; the text of `other_parent_full_share` asked the opposite of what the engine reads.

## 4. Donations (`nodes/special_expenses.py`, `nodes/tax.py`)

`donations_eu` and `foundation_donations_eu` join the donations in Germany if the proof exists (§ 10b Abs. 1 Satz 2 to 6),
otherwise they count 0. `voter_group_donations`: 50 % with a cap of its own beside the one for parties (§ 34g Satz 2). The part
above it is lost, because § 10b Abs. 2 names parties only.

## 5. Energy (`nodes/energy.py`; § 35c)

Costs and consultant costs x `own_area` / `total_area` (BMF 21.08.2025, Rn. 14, 41), the caps stay whole.
`other_support` (loan, grant, § 35a or § 10f for the same work) leaves nothing (Abs. 3).

## 6. Shared household (`nodes/household_services.py`; § 35a Abs. 5 Satz 4)

Until now the whole caps were used without asking. Asked only where it can change the result (20 % of the costs above half
a cap, for spouses filing jointly above a cap):

- one other adult all year: half of each cap, or the agreed percentages (Rn. 53)
- an own household for a part of the year: the whole caps (Rn. 54)
- spouses filing jointly who both had one: two caps; the costs of each former household have one cap, the common ones fill
  what is left (example 12)
- spouses filing separately count as two persons in one household

## 7. Refused (all with a reason in German)

| Code | Case |
|---|---|
| `care_costs_halved_between_spouses` | Own care costs with the half-each application of § 26a: the costs of the other are not known |
| `burden_services_above_costs` | Share for § 35a above the costs that contain it |
| `period_reversed` | Last day before the first |
| `childcare_refund_too_high` | Refund above the costs of the year, changes an earlier year |
| `energy_area_and_share`, `energy_area_invalid` | Area together with co-ownership (Rn. 35); impossible areas |
| `household_caps_several_persons` | Several other adults without an agreed split, Rn. 53 names two persons only |
| `household_caps_one_own` | Only one spouse had an own household before |
| `own_household_above_total` | Costs of the former households above the total |
| `party_donations_above_tax` | Now also counts the reduction for voter groups |

## 8. Assumptions

- Up to two periods of training, two of work and one of seeking work per child, as many as the form has or more.
- The conditions of a burden (necessity, proof, § 33 Abs. 2) and of the training are part of the questions.
- The disability lump sum excludes own care costs only as far as they are entered as such; the help of the services
  question says that they do not belong there either.

## 9. Questions

| Entries | Topic / screen |
|---|---|
| `tp.care_mark_h` | care / care |
| `tp.care_own_costs`, `_refunds`, `_household_given_up`, `_home_months`, `_home_days` | other_burdens / care_own |
| `tp.disability_single_costs` | other_burdens / single_costs |
| `hh.care_others_costs`, `disability_costs`, `funeral_costs`, `other_burden_costs` | other_burdens / burden_kinds |
| the matching `_refunds`, `hh.funeral_estate` | other_burdens / burden_refunds |
| `hh.care_others_choice` (only when the result needs it) | other_burdens / care_choice |
| `hh.burden_services` (yes/no), `burden_minijob_costs`, `burden_services_costs`, `burden_craftsmen_costs` | other_burdens / burden_services |
| `child.training_all_year`, `training_from`, `_to`, `_2_from`, `_2_to` | always asked by age / adult_child |
| `child.first_training_done`, `first_training_date`, `work_over_20`, `work_from`, `work_to` | always asked by age / adult_child_work |
| `child.work_2_from`, `_to`, `job_seeking_from`, `_to` | always asked by age / adult_child_more |
| `link.education_share_percent` | child_education / education |
| `child.childcare_refund` | childcare / childcare |
| `link.childcare_share_percent`, `school_share_percent` | childcare / childcare_split |
| `link.survivors_allowance_transfer`, `disability_share_percent`, `travel_share_percent` | child_disability / child_disability_split |
| `hh.donations_eu`, `donations_eu_conditions_met`, `voter_group_donations` | donations / donations |
| `hh.foundation_donations_eu`, `foundation_eu_conditions_met` | foundation_spread / foundation_eu |
| `hh.energy_{n}_other_support`, `_total_area`, `_own_area` | energy / energy_use |
| `hh.household_others`, `household_split_agreed`, `household_split_minijob`, `_services`, `_craftsmen` | services / shared_household |
| `tp.own_household_part_year`, `own_household_minijob`, `_services`, `_craftsmen` (only when the result needs it) | services / own_household |

## 10. Tests

`pakete/steuerkern/tests/test_nodes_e3n.py`, calculations in the comments: care home with household saving and § 35a, funeral
with estate, child of 22 who finishes a first training and works afterwards, parents with an unequal split, BMF examples 9
(§ 35c), 11 and 12 (§ 35a). The lines of the forms: `pakete/app/tests/test_forms.py`.
