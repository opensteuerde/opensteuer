# E1a – employees with family, VZ 2026

Scope of the first real calculation: employees (Anlage N) with or without spouse and children, single
(§ 25), joint (§ 26b) or separate (§ 26a) assessment, assessment year 2026. Engine design: ADR-0001 and
`pakete/steuerkern/src/steuerkern/engine.py`. Input model: `model.py`. Parameters: `regeln/2026/*.yaml`.

Anything outside this scope raises `NotSupported` with a clear reason. It never yields a wrong number.

## Principles

- Amounts are `Euro` and all arithmetic goes through `steuerkern.geld`. Every rounding states its legal
  basis. If the law gives no rounding, keep the cents. The only exception is an administrative rounding that
  is stored as an unchecked parameter in `regeln/` (e.g. `provisions.health_sick_pay_reduction_rounding`).
- Facts that the law needs and the user has not given make the node **incomplete**. This applies to
  wages, birth dates and church membership.
- A deduction the taxpayer did not claim (`default=Euro(0)`) is legally 0. Such defaults are allowed
  only for optional claims and for blank lines of the wage tax certificate. They are listed below.
- Every tax figure comes from `regeln/2026/*.yaml` through `c.param...`. Code holds no figures.
- Node functions carry the citation in `@node(citation=...)` and a one-line docstring.

## Fact keys

Type: A = amount (Euro), N = number, B = yes/no, T = text, D = date. "opt" means an optional claim with
default 0 or False.

### Taxpayer `tp.<id>.`

| key | type | meaning |
|---|---|---|
| birth_date | D | required |
| church_member | B | required; member of a church that levies church tax |
| state | T | required if church_member; residence state code (BW … TH) on 31 Dec |
| civil_servant | B | opt; true reduces the pension cap (§ 10 Abs. 3 S. 3) and uses the 1,900 cap (§ 10 Abs. 4 S. 2), see e3d-pensions.md |
| basic_pension_contributions | A | opt; Rürup/basic pension, § 10 Abs. 1 Nr. 2 b |
| private_basic_health | A | opt; own basic health and care insurance, § 10 Abs. 1 Nr. 3 |
| health_refunds | A | opt; refunds of basic health contributions |
| other_insurance | A | opt; § 10 Abs. 1 Nr. 3a (liability, accident, term life …) |
| maintenance_paid | A | opt; § 10 Abs. 1a Nr. 1 (recipient consented) |
| disability_degree | N | opt; GdB (0 = none) |
| disability_helpless_or_blind | B | opt; marks H, Bl, TBl |
| disability_mark_g | B | opt; mark G |
| disability_mark_ag | B | opt; mark aG |
| care_grade | N | opt; Pflegegrad of a person this taxpayer cares for unpaid at home (§ 33b Abs. 6) |
| care_persons_sharing | N | opt, default 1; number of carers sharing the care lump sum |
| single_parent_months | N | required if a linked child has child status in the year (and filing is not joint): months alone in a household with a child (§ 24b); 0 means not claimed |
| health_cost_support | B | required for `other_provisions` unless a wage statement of the taxpayer has `health_employee` > 0 (then derived as true): claim to reimbursement or assumption of health costs, Beihilfe or tax-free subsidy to the health insurance (§ 10 Abs. 4 Satz 2); decides cap 1,900 (true) or 2,800 (false). An explicit fact overrides the derivation |
| eu_spouse_or_unlimited_by_application | B | opt; true raises NotSupported (§ 46 Abs. 2 Nr. 7); the remarriage rule (Nr. 6) is modelled since E3c, see `e3c-family.md` |
| support_paid | A | opt; total of the support payments; if > 0 the persons are required (§ 33a Abs. 1, see `e3b-deductions.md`) |
| concurrent_employment | B | required for `assessment_reason` if the taxpayer has more than one employment source: several employers at the same time (§ 46 Abs. 2 Nr. 2) |
| bonus_without_earlier_wages | B | opt; letter S in line 2 of a certificate (§ 46 Abs. 2 Nr. 5a). `filing_duty` needs the answer if the taxpayer has more than one employment source and nothing else obliges |

### Employment `src.<id>.` (one per wage tax certificate)

| key | type | meaning (line of Lohnsteuerbescheinigung 2026) |
|---|---|---|
| gross_wage | A | required; line 3 |
| wage_tax | A | required; line 4 |
| solidarity_withheld | A | opt; line 5 |
| church_tax_withheld | A | opt; lines 6 and 7 |
| pension_employee | A | opt; line 23a |
| pension_employer | A | opt; line 22a (tax-free employer share) |
| health_employee | A | opt; line 25 |
| health_sick_pay | B | required if health_employee > 0; entitled to sick pay (4 % cut) |
| care_employee | A | opt; line 26 |
| unemployment_employee | A | opt; line 27 |
| commuting_tax_free_reimbursement | A | opt; lines 17 and 18, reduce the commuting allowance |
| tax_class | T | required; "1" … "6", with "4f" for class IV with factor |
| allowance_on_card | B | opt; tax-free amount recorded for wage tax (§ 46 Abs. 2 Nr. 4) |
| commuting_km | N | opt; one-way distance in full km |
| commuting_days | N | opt |
| commuting_own_car | B | opt; own or provided car (allows more than the 4,500 cap) |
| home_office_days | N | opt |
| other_work_expenses | A | opt; free sum for anything not covered by the structured blocks (E3b-1, `e3b-work-expenses.md`) |

### Child `child.<id>.` and link `link.<child>.<taxpayer>.`

| key | type | meaning |
|---|---|---|
| child.birth_date | D | required |
| child.training_all_year, … | F, D | months from age 18 in which § 32 Abs. 4 applies: [e3n-burdens-children.md](e3n-burdens-children.md), section 2 |
| child.disabled_over_25 | B | opt; if true raise NotSupported |
| child.child_benefit_months | N | required; months with a Kindergeld claim |
| child.childcare_costs | A | opt; § 10 Abs. 1 Nr. 5, costs borne by the parents |
| child.school_fees | A | opt; § 10 Abs. 1 Nr. 9 |
| child.education_away_months | N | opt; months of § 33a Abs. 2 (adult child in education away from home) |
| child.disability_degree | N | opt; the child's lump sum is transferred to the parents (§ 33b Abs. 5) |
| child.disability_helpless_or_blind | B | opt |
| child.disability_mark_g / child.disability_mark_ag | B | opt; marks of the child, needed for its travel lump sum (§ 33 Abs. 2a) |
| link.disability_allowance_transfer | B | required if the child has a disability lump sum (or travel lump sum) and months of child status: the parent claims the child's lump sum (§ 33b Abs. 5). Missing: `child_disability_transfer` is incomplete; false: 0. Joint filing: same value on both links |
| link.costs_borne_by_both | B | opt, default false; both parents bore childcare costs or school fees and the child lives in each household: each gets half the cap (BMF 14.03.2012, Rz. 25 to 29). Not for joint filing |
| link.other_parent_full_share | B | required for single/separate filing with relation "own"; true if the other parent died or is not liable to tax in Germany (§ 32 Abs. 6 S. 3) |

Transfers of child allowances are modelled since E3c (`e3c-family.md`); the claim kind `transfer_child_allowance` no longer exists.

### Household `hh.`

| key | type | meaning |
|---|---|---|
| household_minijob | A | opt; § 35a Abs. 1 |
| household_services | A | opt; § 35a Abs. 2 (incl. care services) |
| craftsmen_labour | A | opt; § 35a Abs. 3, labour and travel costs only |
| shared_household | B | opt; unmarried taxpayers sharing one household; if true raise NotSupported |
| illness_costs | A | opt; § 33 |
| donations | A | opt; § 10b Abs. 1 |
| party_donations | A | opt; § 34g / § 10b Abs. 2 |
| church_tax_paid_other | A | opt; church tax paid in 2026 for earlier years (special expense) |
| church_tax_refunded | A | opt; church tax refunded in 2026 |
| foreign_tax_paid | A | opt; if > 0 raise NotSupported (§ 34c, not in E1a) |

## Nodes (names are the contract)

Entity in brackets. Each is one `@node`.

**Employment and income** (`nodes/employment.py`, `nodes/income.py`)
- `commuting_allowance` [taxpayer]: km × days × rate per source; the cap of 4,500 applies to the sum of
  all sources without own car (per taxpayer and year, not per employer); tax-free reimbursements of all
  sources are subtracted (not below 0). Days are at most the calendar days of the year (derived from
  the year). § 9 Abs. 1 S. 3 Nr. 4, Abs. 2.
- `home_office_allowance` [taxpayer]: days of all sources, at most `home_office_max_days` in total,
  × daily rate. § 4 Abs. 5 S. 1 Nr. 6c.
- `work_expenses` [taxpayer]: the larger of the actual costs (all sources, including the structured blocks of
  `e3b-work-expenses.md`) and the lump sum. The lump
  sum is at most the wages (§ 9a S. 2). § 9, § 9a S. 1 Nr. 1a.
- `wages` [taxpayer], `employment_income` [taxpayer] = wages − work_expenses.
- `side_income` [taxpayer]: income of an employee without wage tax for § 46: the positive business profit and other income (E1b); 0 for a taxpayer without an employment source.
- `sum_of_income` [assessment]; `old_age_relief` [taxpayer]: NotSupported if the taxpayer turned 64
  before 1 Jan 2026 (§ 24a), else 0; the age is the parameter `income.old_age_relief_age` (64, § 24a Satz 3); `single_parent_relief` [taxpayer] (§ 24b, monthly pro rata,
  needs a child with allowance or benefit; 0 for joint filing); `total_income` [assessment]
  (Gesamtbetrag der Einkünfte, § 2 Abs. 3).

**Special expenses** (`nodes/special_expenses.py`, `nodes/provisions.py`)
- `pension_provisions` [assessment]: employee + employer + basic pension, capped (doubled for joint),
  minus the tax-free employer share. § 10 Abs. 1 Nr. 2, Abs. 3.
- `basic_health_provisions` [taxpayer]: health_employee (−4 % if sick pay) + care + private basic −
  refunds. § 10 Abs. 1 Nr. 3.
- `other_provisions` [assessment]: § 10 Abs. 4. The cap is 1,900 per taxpayer with a claim to health cost support (`tp.<id>.health_cost_support`, derived from a wage statement with statutory health contributions), else 2,800. Basic
  health is always deductible. Nr. 3a amounts only up to the cap that basic health leaves free.
- `childcare_expenses` [assessment]: 80 % per child under 14, at most 4,800 per child. If the child
  has two parents who are not assessed jointly, each parent gets half the cap (BMF 14.03.2012,
  verify the paragraph).
- `school_fees` [assessment]: 30 %, at most 5,000 per child.
- `church_tax_special_expense` [assessment]: church tax withheld + other paid − refunded.
- `donations_deduction` [assessment]: § 10b Abs. 1, at most 20 % of total_income. The party donation
  part that exceeds § 34g is capped at 3,300 / 6,600. Donations above 20 %
  go into the carry-forward (E1c, § 10b Abs. 1 Satz 9, see `e1c-carryforwards.md`); they are not cut.
- `maintenance_deduction` [assessment]: capped per payer.
- `special_expenses_lump_sum` [assessment]: 36 / 72 when the § 10c expenses are lower.
- `special_expenses` [assessment]: the sum.

**Extraordinary burdens** (`nodes/burdens.py`)
- `children_for_reasonable_burden` [assessment]: number of children with an allowance or benefit.
- `reasonable_burden` [assessment]: stepwise (BFH VI R 75/14) over the thresholds in
  `burdens.reasonable_burden_*`, keeping cents, rounded down in the taxpayer's favour (ab_cent; state
  this in the citation).
- `illness_burden` [assessment] = max(0, illness_costs − reasonable_burden).
- `disability_lump_sum` [taxpayer], `child_disability_transfer` [taxpayer], `care_lump_sum` [taxpayer],
  `disability_travel_lump_sum` [taxpayer] (§ 33 Abs. 2a, deducted under § 33 without reasonable
  burden), `education_allowance` [assessment] (§ 33a Abs. 2, 1,200 per year, 1/12 per month, split
  half/half for single filing unless full share).
- `extraordinary_burdens` [assessment]: the sum.

**Children** (`nodes/children.py`)
- `child_months` [child]: months with § 32 Abs. 3/4 status in 2026. Under 18 at the start of a
  month counts (all months from the birth month on), plus the months from 18 on (e3n-burdens-children.md). Child born after 2026:
  0.
- `child_allowance_share` [child]: per parent 0, half or full, and for joint filing the sum for the
  couple. Full share for joint filing or when `other_parent_full_share` is true, half share otherwise.
- `child_allowances_full` [child]: (3,414 + 1,464) × share factor × months / 12. § 32 Abs. 6 grants
  monthly twelfths. Use ab_cent; it does not arise for whole-year children.
- `child_benefit_credit` [child]: Kindergeld claim × share (§ 31 S. 4).
- `child_allowance_test` [assessment]: § 31 comparison, one child after another in birth order. For
  each child, compare the tax with that child's allowance (plus the allowances already granted) to the
  tax without it. Grant the allowance when the saving exceeds the child's benefit credit. The
  derivation shows both tax amounts for each child.
- `child_allowances` [assessment]: the granted allowances. In context `surcharge` it is all
  allowances; in context `without_child_allowance` it is 0.
- `child_benefit_addition` [assessment]: the benefit of children whose allowance is granted. It is 0
  in context `surcharge`.

**Tax** (`nodes/tax.py`)
- `income` [assessment] (Einkommen) = total_income − special_expenses − extraordinary_burdens.
- `hardship_relief` [assessment]: § 46 Abs. 3 / § 70 EStDV on the side income, deducted from income.
- `taxable_income` [assessment] = income − hardship_relief − child_allowances, floored to full euro
  (§ 32a Abs. 1 S. 1). It is never negative.
- `tariff_tax` [assessment]: basic tariff or splitting tariff for joint filing (existing `tarif.py`).
- `party_donation_reduction` [assessment] (§ 34g), `household_reduction` [assessment] (§ 35a, caps per
  household, not more than the remaining tax).
- `assessed_income_tax` [assessment] = tariff_tax − § 34g − § 35a (not below 0) + child_benefit_addition.
  The order of reductions follows § 2 Abs. 6.
- `solidarity_surcharge` [assessment]: SolZG on `assessed_income_tax@surcharge`, splitting threshold
  for joint filing.
- `church_tax` [assessment]: rate of the state on `assessed_income_tax@surcharge`. For joint filing
  both must be members of the same state. Otherwise raise NotSupported, because Halbteilung and mixed
  marriages come later. A positive `church_tax_withheld` for a non-member raises NotSupported
  (contradicting facts). Kappung is an optional relief on application and is not applied. Later
  optimisation hint: compute the capped amount and offer it as a saving, without NotSupported.
- `withheld_income_tax`, `withheld_solidarity`, `withheld_church_tax` [assessment]. The sum of
  each kind of withheld income tax is rounded up to full euros (§ 36 Abs. 3), the surcharge taxes stay in cents.
- `prepaid_income_tax`, `prepaid_solidarity`, `prepaid_church_tax` [assessment]: facts `hh.prepaid_*`, credited under
  § 36 Abs. 2 Nr. 1. Prepaid church tax is a special expense of the year of payment, entered separately.
- `balance` [assessment]: map {income_tax, solidarity, church_tax, total}. Positive means payment and
  negative means refund.
- `filing_duty` [assessment]: "must" with the sections, "voluntary" or "unknown" with a doubt; see
  `docs/app/e5d-filing.md`. `assessment_reason` covers § 46 only and must not be read as the duty to file.
- `assessment_reason` [assessment]: "mandatory" with § 46 Abs. 2 numbers, or "application". The
  reasons are Nr. 1 (side income > 410), Nr. 2 (several employers at once or class 6), Nr. 3 (refund
  of basic health contributions > 410 and wages above the threshold), Nr. 3a (joint, both with wages,
  one in class 5, 6 or 4f), Nr. 4 (allowance_on_card and wages above the threshold).
  Anything else is "application". If unknown, it is incomplete. Nr. 1 cannot trigger yet because
  `side_income` is the positive business profit of an employee (E1b). Nr. 4a is covered by the
  unsupported unequal split. Nr. 5 `src.<id>.other_remuneration_39c3`, Nr. 5a `src.<id>.tax_class_s`,
  Nr. 6 is modelled since E3c (`e3c-family.md`); Nr. 7 `tp.<id>.eu_spouse_or_unlimited_by_application` is an
  optional fact: true raises NotSupported, so this case never becomes "application" silently.

Holdings in the input raise NotSupported (capital income and private sales are aggregates, E1b part B). Carry-forwards are handled since E1c (`e1c-carryforwards.md`).

## Deviations from the first draft and additions (as implemented)

Where the draft and the law differed, the code follows the law.

1. **§ 33 Abs. 2a Satz 7:** the travel lump sum for disabled persons is added to the costs of § 33 and
   the reasonable burden is subtracted from the sum. `illness_burden` includes it and
   `extraordinary_burdens` does not add it again. (The draft said it was deducted without reasonable burden.)
2. **Childcare and school fees (BMF 14.03.2012, Rz. 25 to 29):** the half cap applies only if both
   parents bore costs. New optional fact `link.<child>.<tp>.costs_borne_by_both`.
3. **New node `child_education_months`** [child] (used by `child_months` and `education_allowance`) and
   the optional child facts `disability_mark_g` / `disability_mark_ag`.
4. **Other provisions (§ 10 Abs. 4 Satz 2):** the cap of 1,900 depends on a claim to health cost support, not
   on having an employer: fact `tp.<id>.health_cost_support` (derived as true from statutory health
   contributions on a wage statement, otherwise required), else 2,800; joint filing is the sum of both caps.
5. **Party donations (§ 34g, § 10b Abs. 2):** the part up to 3,300 EUR (6,600 joint) is reduced by 50 %
   (`party_donation_reduction`); the part above is a special expense (`donations_deduction`) up to
   3,300 EUR (6,600 joint). The basis is the cap divided by the rate from `reductions.*`. If the
   reduction exceeds the tariff tax, the node raises NotSupported (the split would change).
6. **§ 24a age:** parameter `income.old_age_relief_age` in `regeln/2026/income.yaml`.
7. **§ 46 Abs. 2:** Nr. 3 added; Nr. 3a counts classes 5, 6 and 4f (not 3). Class 6 or the fact
   `concurrent_employment` gives Nr. 2. Hardship relief for joint filing: sum of both spouses (E3j).
8. **Foreign tax:** `hh.foreign_tax_paid` > 0 raises NotSupported (§ 34c).
9. **Commuting and home office caps** are per taxpayer and year: the nodes are taxpayer nodes that sum all
   sources (review fix). Statutory figures formerly in code (§ 33 Abs. 2a degrees 80/70, § 33 Abs. 3
   child count 3) are parameters `burdens.disability_travel_min_degree`,
   `burdens.disability_travel_min_degree_with_mark_g`, `burdens.reasonable_burden_many_children_count`;
   valid GdB and care grades are the keys of `burdens.disability_lump_sums` / `burdens.care_lump_sums`.
10. **Single parent relief:** `single_parent_months` is required when a linked child has child status
    (incomplete otherwise); joint filing returns 0.
11. **Fact conflicts** (`resolve_facts`) compare normalised values (numbers as Decimal), so 1 and "1.00" agree.
12. **Review of `checked` flags:** `pension_contributions_max` is checked since 01.01.2027; `church_tax_rates` stay `checked: false` (no official source was readable).
13. **Engine:** `Engine.parameters_used` (key to checked flag) is filled in `Calc.param`, so
   `parameters_unchecked` works with `trace=False`.

Not supported (raise NotSupported): GdB that is not a multiple of 10 or below 20 (§ 152 Abs. 1 SGB IX),
childcare costs in the year the child turns 14 or for a disabled child over 14, a different split of
lump sums on joint application, church tax refunds above
payments (§ 10 Abs. 4b), church tax
Halbteilung.

## Public API (`steuerkern/calculation.py`)

`calculate(assessment, *, trace=True) -> TaxResult` with `status`, `values` (name → Euro or structure),
`missing` (keys), `refusals` (reasons with code, see `docs/app/refusal-reasons.md`), `steps` (derivation) and `parameters_unchecked` (keys of
parameters with `checked: false` that were used). Every top-level node is evaluated even if another
one fails.

## Tests

- `tests/test_engine.py`: engine mechanics (status propagation, conflicts, contexts, memo, cycle,
  versions, unsupported).
- One test module per node module, with synthetic cases written by hand. Each expected value has a
  short derivation in a comment.
- `tests/test_cases_2026.py`: at least 8 end-to-end families. They cover a single person, a couple
  with III/V, a single parent, children who reach 18 during the year, high incomes where the § 31
  allowance wins, low incomes where Kindergeld wins, household services, illness costs and church tax
  BY vs NW. They also cover one incomplete case and one placeholder case.
- Official examples (EStH / BMF letters) where their parameters are stated in the example, with the
  source in the test name or docstring.
