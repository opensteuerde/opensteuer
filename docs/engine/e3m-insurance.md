# E3m: insurance and provision

Years 2025 and 2026; closes the insurance lines of [e2c-form-lines.md](../app/e2c-form-lines.md),
section 5. Read on 22.12.2026: § 10 and § 3 EStG on gesetze-im-internet.de, the versions of § 10 on buzer.de (last
change in force since 01.01.2025, so both years have the same rules), § 10 as of 31.12.2004 (EStH 2020, Anhang 22 IV), BMF letter
of 24.05.2017 as amended (EStH 2025, Anhang 1a II, "Rz." below), EStR R 2 and EStH H 10.1 (2025), the form lines in the
official print forms 2025 and their guides. Only the cap of the basic provision and the assessment ceiling differ
between the years (`regeln/<year>/provisions.yaml`).

## 1. Formulas

`S(x)` = 4 % of x, cut to a full euro (`health_sick_pay_reduction_rounding`).

| Item | Formula | Citation |
|---|---|---|
| Statutory insurance paid by oneself (`basic_health_provisions`) | health + care - subsidy (not below 0) - refunds - S(health with sick pay - its subsidy - its refunds) | § 10 Abs. 1 Nr. 3 Satz 1 Buchst. a Satz 4, Abs. 2 Satz 1 Nr. 1; Rz. 86, 101 to 109, 115 |
| Pensioners | the same, no sick pay, so nothing is cut; deducted in full although the pension is only partly taxed | Rz. 107, 108, 200 |
| Employee with employer subsidy | (Nr. 25 - Nr. 24 a) as above; private and care insurance - Nr. 24 b, 24 c and other subsidies | § 3 Nr. 62; Rz. 115, 116 |
| Foreign insurance (`foreign_health_provisions`) | like statutory insurance; insurer in EU or EEA or licensed in Germany, or a social insurer anywhere; else 0 | § 10 Abs. 2 Satz 1 Nr. 2; Rz. 95 to 97 |
| Contributions on tax-free income | 0, except wages from EU, EEA or Switzerland exempt by treaty without relief in the other state | § 10 Abs. 2 Satz 1 Nr. 1 |
| Prepayments | what was prepaid above 3 x the contributions of the year is not deducted, health and care compared separately | Nr. 3 Satz 5; Rz. 136 to 149 |
| Child in the own policy, other persons in it (`dependants_health_provisions`) | health + care - refunds, whoever is insured | Rz. 81 |
| Child with a policy of its own, or in the policy of the other parent | what the taxpayer bore, only with a claim to child allowance or child benefit; 4 % as above | Nr. 3 Satz 2, 3; Rz. 81 |
| Refunds above the contributions (`excess_health_refund`) | offset within Nr. 3 and between spouses, the rest is added to the income after the loss deduction | § 10 Abs. 4b Satz 2, 3; EStR R 2 Abs. 1; BFH 12.03.2019, IX R 34/17 |
| Further insurance (`further_insurance`) | liability, accident, disability, unemployment, additional cover; contracts from before 2005: 88 % with a lump sum option or endowment, 100 % without | Nr. 3a; § 10 Abs. 1 Nr. 2 Buchst. b as of 31.12.2004; Rz. 121 to 124 |
| Share for sick pay (`sick_pay_contributions`) | the 4 % of the own contributions count here | Rz. 121 |
| Cap (`other_provisions`) | 1,900 or 2,800 per person, joint sum; basic insurance always in full, so the cap is only asked for if there is further insurance. Any tax-free subsidy sets 1,900 | § 10 Abs. 4; Rz. 125 to 130 |
| Basic provision (`pension_provisions`) | employee + employer + occupational scheme + voluntary + basic pension - refunds and subsidies, up to the cap, - employer | § 10 Abs. 1 Nr. 2, Abs. 3 Satz 1, 2, 5; Rz. 56, 57 |
| Cap without compulsory pension insurance | cap - 18.6 % x min(wages of that job without inactive wages, assessment ceiling), for civil servants and for employees with a promised pension | § 10 Abs. 3 Satz 3 Nr. 1; Rz. 62, 63, 66 to 68 |
| Maintenance (`maintenance_deduction`) | per recipient min(paid, 13,805 + insurance in it - S(its part with sick pay)) | § 10 Abs. 1a Nr. 1 Satz 1, 2; EStR R 10.2 Abs. 3 |

The better-of comparison with the law of 2004 (§ 10 Abs. 4a) ended with 2019.

A pensioner is asked once: the tile for pensions opens the screen for insurance paid by oneself, and its help asks for
the sum of everything withheld from pensions or transferred. No pension question asks for contributions.
Wages are asked separately (Nr. 22 to 27), so nothing counts twice. Help texts say that the insurance of a former spouse
within maintenance belongs to that spouse (Nr. 3 Satz 4) and children in the own policy to the child questions.

## 2. NotSupported

| Code | Case |
|---|---|
| `foreign_global_contribution` | One contribution for all branches of social insurance: the split is set per state and year by BMF letters (Rz. 205) |
| `contributions_partly_tax_free` | Contributions on income that is partly tax-free: a division needs data of the other state |
| `insurance_part_too_high`, `prepayment_too_high` | The answers contradict each other |

`health_refund_too_high` is gone, the case is computed.

## 3. Explained instead of asked

- Line 10, employer share of a flat-taxed mini-job: counts on application only (§ 10 Abs. 1 Nr. 2 Satz 7, Abs. 3 Satz 7).
  It is added and deducted again, so it is neutral below the cap and lowers the deduction above it. The help of
  `voluntary_pension_contributions` says to leave it out; the own share of the mini-job belongs there.
- Refunds of pension contributions above the contributions leave 0 for the year; the rest corrects the year of the
  payment (Rz. 203), which the help text says.
- Bonus payments of the insurer up to 150 EUR a year are no refund (§ 10 Abs. 2b Satz 2, help text).
- A premium surcharge (§ 193 Abs. 4 VVG) and costs paid under a deductible are no contributions (Rz. 82).

## 4. Assumptions

- A subsidy is counted against health contributions without sick pay first, then with sick pay, then care insurance.
- A refund entered with the wage certificate counts against its health contributions with sick pay, unless there is a
  private insurance.
- The excess of one spouse is offset against the contributions of the other (§ 26b).
- The rounding of the 4 % (`checked: false`, observed in assessment notices) also applies to the new contributions.
- 88 % are cut to the cent.

## 5. Entries: topic and screen

| Group / topic | Screen | Entries |
|---|---|---|
| `health` / `own_health` | `own_health` | `statutory_health_paid`, `statutory_sick_pay`, `statutory_health_with_sick_pay`, `statutory_care_paid`, `statutory_subsidy`, `statutory_refunds`, `statutory_refunds_with_sick_pay` |
| `job` / `employment` | `cert_b` | `employer_subsidy` |
| `job` / `employment` | `cert_subsidy` | `employer_subsidy_statutory`, `employer_subsidy_private`, `employer_subsidy_care` |
| `health` / `private_health` | `private_health` | `private_subsidy`, `insurance_prepaid` |
| `health` / `private_health` | `health_prepaid` | `insurance_prepaid_health`, `insurance_annual_health`, `insurance_prepaid_care`, `insurance_annual_care` |
| `health` / `other_insurance` | `other_insurance` | `extra_private_health`, `extra_statutory_health`, `disability_insurance`, `private_unemployment_insurance` |
| `health` / `other_insurance` | `old_life_insurance` | `old_life_insurance`, `old_endowment_insurance`, `old_pension_insurance` |
| `provision` / `basis_pension` | `basis_pension` | `occupational_scheme`, `voluntary_pension_contributions`, `pension_refunds` |
| `job` / `civil_servant` | `civil` | `pension_exempt`, `pension_from_job`, `pension_exempt_wages`, `inactive_wages` |
| `abroad` / `foreign_insurance` | `foreign_insurance` | `foreign_insurer`, `foreign_insurance_tax_free`, `foreign_health`, `foreign_health_without_sick_pay`, `foreign_care` |
| `abroad` / `foreign_insurance` | `foreign_insurance_back` | `foreign_refunds`, `foreign_refunds_without_sick_pay`, `foreign_extra` |
| `special` / `insured_others` | `child_insurance` | `insurance_policy`, `insurance_health`, `insurance_care`, `insurance_refunds`, `insurance_extra` |
| `special` / `insured_others` | `child_own_insurance` | `own_insurance_health`, `own_insurance_care`, `own_insurance_refunds`, `own_insurance_subsidy` |
| `special` / `insured_others` | `child_insurance_more` | `own_insurance_sick_pay`, `own_insurance_refunds_sick_pay`, `foreign_insurance_health`, `foreign_insurance_sick_pay` |
| `special` / `insured_others` | `others_insurance` | `hh.others_health`, `hh.others_care`, `hh.others_refunds`, `hh.others_extra` |
| `family` / `maintenance_ex` | `maintenance_insurance` | `maintenance_insurance`, `maintenance_insurance_sick_pay`, `maintenance_second_recipient` |
| `family` / `maintenance_ex` | `maintenance_second` | `maintenance_second_paid`, `maintenance_second_insurance`, `maintenance_second_insurance_sick_pay` |

New tiles: `own_health` (health; implied by `pension_received`, so its screens stand in the group `provision`, after both tiles), `insured_others` (special; hinted at the end when there
is a child and a private insurance), `foreign_insurance` (abroad). `employer_subsidy` is the only new question for every
employee: without it, people who are insured privately or voluntarily would deduct the subsidy as well.

## 6. Tests

`pakete/steuerkern/tests/test_nodes_insurance.py` and `test_cases_e3m.py`: pensioner with statutory insurance (2025),
self-employed with voluntary insurance and occupational scheme (2026), privately insured employee with subsidy, spouse
and child (2025), divorced couple with maintenance including insurance (2025). All values are computed by hand.
