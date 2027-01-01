# E1b part A: 2025 rules, business income and calibration

Status: implemented. Extends `e1a-employees.md` and `e1c-carryforwards.md`; the engine is unchanged.

## 1. Rules for 2025

`regeln/2025/` holds every topic of 2026. The 2025 statute versions were not read, so every value is
`checked: false` (note at the top of each file) except `loss.yaml` (§ 52 Abs. 18b EStG read verbatim).
Differences to 2026 are listed in `regeln/QUELLE.md`. Nodes never branch on the year: a parameter whose shape
differs is a table in the rules.

- `employment.commuting_allowance_tiers` (replaces `commuting_allowance_per_km`): table `first km -> rate per
  full km`. 2026: `{1: 0.38}`; 2025: `{1: 0.30, 21: 0.38}`. The node `commuting_allowance` sums, per source,
  rate x km in the tier x days. The cap and the own-car exception are unchanged.
- Employer benefits (§ 9 Abs. 1 Satz 3 Nr. 4 Satz 5 for tax-free benefits in kind, § 40 Abs. 2 Satz 2 EStG for
  flat-rate taxed allowances; § 3 Nr. 16 is not the basis): E1a already reduces the allowance by the
  fact `src.<id>.commuting_tax_free_reimbursement` (amount, default 0; notice lines 17/18 of the wage tax
  certificate). Tested for both years.

### Several commuting routes and public transport (§ 9 Abs. 1 Satz 3 Nr. 4, Abs. 2 Satz 2)

| Fact | Meaning |
|---|---|
| `src.<id>.commuting_routes` | N routes (whole number 0..20; the cap of 20 is a sanity limit, more routes are NotSupported). Present: routes are read from the keys below. |
| `src.<id>.route_<n>_km` | Required for n = 1..N: one-way km (whole). Tier table applies per route. |
| `src.<id>.route_<n>_days` | Required for n = 1..N: days on this route. |
| `src.<id>.route_<n>_own_car` | Optional flag: own or provided car (route outside the 4,500 cap). |
| `src.<id>.public_transport_costs` | Optional: actual public transport costs, net of employer reimbursement. |

The old keys `commuting_km`, `commuting_days`, `commuting_own_car` stay valid and mean one route; with
`commuting_routes` present they are NotSupported (no silent mixing). Allowance = sum of the routes, the 4,500 cap on
the routes without car only, minus the reimbursement (not below 0). Actual public transport costs of all sources
apply where they exceed that total (§ 9 Abs. 2 Satz 2: "soweit sie den insgesamt als Entfernungspauschale
abziehbaren Betrag übersteigen"), without cap; result = max(allowance, costs). Open: the statute compares with the
total of all routes including car routes; the BMF treatment of mixed car/public-transport years was not read.

## 2. Business income (Anlage G and S)

`IncomeSource.kind` is `employment`, `business` (§ 15, Anlage G) or `self_employed` (§ 18, Anlage S).
E1b does not compute the profit (no EUeR): it is an input fact, typically from kontor.

| Fact | Meaning |
|---|---|
| `src.<id>.profit` | Profit of the year, may be negative. Required for both kinds. |
| `src.<id>.trade_tax_base_amount` | Gewerbesteuer-Messbetrag of the business (partnership: the share from the separate finding). Kind `business` only. Required if the profit is positive, else 0. |
| `src.<id>.trade_tax_payable` | Trade tax actually payable for the year (partnership: the share). Same rules. |
| claim `retained_profit_34a` | Application for the § 34a rate: NotSupported (E1c spec point 5). |

Nodes: `business_profit` [taxpayer] (sum of the profits of the taxpayer), `trade_tax_reduction` [assessment].
`sum_of_income` and `loss_arising` use `employment_income + business_profit`, so losses flow into E1c unchanged.
`side_income` is the positive business profit of a taxpayer with an employment source (§ 46 Abs. 2 Nr. 1, Abs. 3);
the tax class and withholding facts are read for employment sources only. A joint assessment uses the sum of
both spouses for the hardship relief (E3j).

### § 35 EStG

Per business: min(4 x base amount, trade tax payable) (Abs. 1 Satz 1 and 5). Total: at most
tariff tax x (positive commercial income) / (sum of all positive income) (Satz 2), cents cut off. The factor is
the parameter `reductions.trade_tax_factor`. Positive income is summed per kind of income over all taxpayers
(employment, business, self-employed); only positive sums count. The order of the reductions is § 35, then § 34g,
then § 35a (each statute reduces the tariff tax already reduced by the others); `assessed_income_tax` and
`tax_before_benefit` follow it. A self-employed source with trade tax facts is NotSupported (no trade tax).

## 3. Calibration harness

`steuerkern.calibration` and `scripts/calibrate.py CASE.yaml` compare the engine with expected values (for
example from a notice). Exit code 0 all match, 1 deviation, 2 case refused or invalid. Output goes to the terminal
only; nothing is written. A case file inside the repository (symlinks resolved) is refused, because real data
must never enter it.

```yaml
year: 2026            # must equal assessment.year
tolerance: "0.00"     # optional, EUR per node
assessment: {...}     # Assessment.model_dump form: year, filing, taxpayers, children, child_links, sources,
                      # facts [{key, value, origin}], claims, carryforwards, holdings
expected:             # node name of the result values -> amount
  total_income: "38770"
```

Numbers are read as text (floats and dates stay text); quote dates. A node that is missing or not computed is a
deviation. Example: `pakete/steuerkern/tests/cases/synthetic-single.yaml` (used through a copy in a temporary
directory).

## 4. Open legal points

1. Rounding of the § 35 limit (Satz 2) is not stated; cents are cut off. Open.
2. Closed by E3k: losses and gains within one kind of income are netted per person (BMF letter of 3 Nov 2016,
   see `e3k-business-leftovers.md`).
3. Trade tax payable is taken per business from the facts; whether a loss business with a positive base amount
   gets a reduction is not modelled (profit <= 0 gives only a 0 default).
4. Profit not subject to trade tax (§ 35 Abs. 1 Satz 3) is not modelled; the user must not enter it as profit
   of a trade-tax business without telling us. Open.
5. § 34a is guarded by the claim; § 10d Abs. 1 Satz 3 (§ 34a Abs. 3 amounts) therefore cannot occur.
6. The 2025 values are unchecked (see `regeln/QUELLE.md`); the factor 4 of § 35 was read for 2026 only.
7. `health_cost_support` stays a required fact for a taxpayer without employment source (cap 1,900 or 2,800).
8. Rounding of the 4 % sick-pay reduction: see section 5.

## 5. Sick-pay reduction rounding (§ 10 Abs. 1 Nr. 3 Satz 4)

Administrative practice: the 4 % reduction is rounded down to full euro in the taxpayer's favour. The parameter
`provisions.health_sick_pay_reduction_rounding` (number of decimals kept: 0 or 2; value 0, citation "administrative
practice, observed in assessment notices", `checked: false`) controls it and appears in `parameters_unchecked`.
Open: no statute or BMF text read that states the rounding. Other provision items (pension, other provisions)
were checked and have no such reduction; they are unchanged.


# Part B: capital income, other income, pensions, progression clause

Inputs are aggregates per taxpayer, as they appear on certificates and notices. Holdings (single assets)
stay NotSupported. Money only through `steuerkern.geld`; all figures in `regeln/<year>/{capital,
other-income,pensions}.yaml` and `income.yaml` (`old_age_relief_table`). 2026 values were read in the
statute text; 2025 values are copied with `checked: false`.

## 6. Capital income (Anlage KAP, KAP-INV): `nodes/capital.py`

Facts per taxpayer (signed, before the saver allowance; default 0): `tp.<id>.cap_shares` (share sales,
net), `cap_other`, `cap_fund_equity|mixed|real_estate|foreign_real_estate|other` (fund income by type),
`capital_tax_withheld`, `capital_soli_withheld`, `capital_church_tax_withheld`. Fund items are reduced by
the partial exemption rates (`capital.fund_exemption`: 30, 15, 60, 80 %; § 20 InvStG), losses too.
Nodes: `capital_netting`, `saver_allowance_used`, `capital_taxable`, `capital_flat_tax`,
`capital_income_in_sum`, `capital_tax_option`, `capital_loss_shares_closing`, `capital_loss_other_closing`.
- Netting (§ 20 Abs. 6): share losses (pot `capital_loss_shares`) only against share gains; other losses
  against everything. Spouses are netted together; a remaining loss goes to a pot of the single holder,
  else NotSupported. Saver allowance 1,000 (2,000 joint) once, not above the net income (§ 20 Abs. 9).
- Flat tax 25 % (§ 32d Abs. 1) with the church tax formula `(e - 4q) / (4 + k)`, cut to the cent.
- Solidarity surcharge: the flat tax (§ 32d Abs. 3 and 4) is excluded from the Freigrenze base and from the
  mitigation zone and always bears 5.5 %, cut to the cent (§ 3 Abs. 3 Satz 1 and 2, § 4 Satz 2 SolZG). The
  Freigrenze and mitigation apply only to the tariff part (assessed tax without the flat tax). § 3 Abs. 3
  names only Abs. 3 and 4 of § 32d, so capital income taken into the tariff by the option of Abs. 6 follows
  the normal rules. Church tax on the flat tax is the formula result and independent of child allowances,
  which only touch the tariff part (§ 51a Abs. 2b to 2d).
- No double counting: the input is the certificate's result after bank-internal netting; the engine
  applies the allowance once (a Freistellungsauftrag used at the bank is NOT an input) and bank-internal
  carried losses must not be entered again as pots. Withheld taxes are credited in `balance`.
- Option § 32d Abs. 6: claim `capital_tariff_check` (assessment-wide). Contexts `capital_flat` and
  `capital_tariff` (+ `_surcharge`) compute both variants; the cheaper total of income tax, soli and
  church tax wins, a tie keeps the flat tax. Guards: opening loss pots, negative employment/business/
  other sums, and § 24a together with tariff capital income raise NotSupported.
- NotSupported: `cap_foreign_tax` > 0, `cap_tariff_taxed` (§ 32d Abs. 2) != 0, negative withheld amounts,
  church members of different denominations, derivative loss cap (repealed, no rule in § 20 Abs. 6).

## 7. Anlage SO: `nodes/other_income.py`

Facts: `tp.<id>.services_22_3` (signed net), `private_sales_gains`, `private_sales_losses` (>= 0; holding
period and crypto are decided by the input). Nodes `services_income`, `private_sales_income`,
`services_closing`, `private_sales_closing`, `other_income`.
- § 22 Nr. 3: net below 256 EUR is free, from 256 taxable in full; losses are not offset, pot
  `other_services_22_3`. An opening pot together with positive income is NotSupported.
- § 23: net gain below 1,000 EUR free (Satz 5, all or nothing), else taxable; losses only against gains of
  the same year; pot `private_sales_23` is used against a taxable gain.
- A loss of the year would first go back (§ 10d Abs. 1); not computed, so a loss needs the claim
  `waive_loss_carryback` (carried forward in full), else NotSupported.

## 8. Anlage R: `nodes/pensions.py`

Source kind `pension`; facts `src.<id>.pension_kind` (`statutory` | `annuity`), `pension_annual`,
`pension_start_year`, `pension_start_age`, `pension_reference_annual`, `pension_exempt_amount`,
`pension_follow_up`. Statutory: taxable share by start year (`pensions.statutory_taxable_share`); the
exempt part is fixed from the year after the start (reference annual amount, or the stated amount);
in the start year the share applies to the annual amount. Annuity: yield share by age at the start.
Lump sum 102 EUR (§ 9a Nr. 3) per taxpayer, at most the taxable parts. NotSupported: follow-up pensions,
other kinds (Versorgungsbezuege, § 22 Nr. 5), start year after the tax year.
`old_age_relief` (§ 24a) is now computed from `income.old_age_relief_table`: wages plus the positive
sum of business, services and private sales; Leibrenten are excluded, payouts taxed in full count and the result is
rounded up to the full euro (docs/engine/e3p-pensions-other.md, section 2).

## 9. Progression clause (§ 32b): `nodes/progression.py`

Facts `tp.<id>.benefit_unemployment|sickness|parental|other` (gross, >= 0). `progression_amount` = sum
over taxpayers of benefits minus the unused part of the employee lump sum, never negative. The tariff
tax is `taxable x rate`, cut to full euros, with the rate `tariff(floor(taxable + amount)) / (taxable + amount)` in
percent cut to four decimals (E3j, EStH H 32b; `tax_at_special_rate` in `tariff_amount`, also for splitting). `assessment_reason` Nr. 1 also when the gross benefits of a
taxpayer with wages exceed 410 EUR. `side_income` includes other income, not capital income (§ 43 Abs. 5).

## 10. Open legal points (part B)

1. BVerfG 17.11.2026 - 2 BvL 3/21, confirmed on 16.12.2026 against the decision text
   (bundesverfassungsgericht.de, ls20261117_2bvl000321): § 20 Abs. 6 Satz 4 and § 43a Abs. 3 Satz 2 are
   incompatible with Art. 3 Abs. 1 GG (Nr. 1, 2), but stay applicable to capital income received up to a new
   rule, at the latest up to 31.12.2027 (Nr. 3); the legislator must act by then (Nr. 4). Consequence: VZ 2025
   and 2026 keep the share-loss ring-fencing, the engine is right as it is. Revisit when the new rule is
   published; it decides whether it applies retroactively. Recheck for VZ 2027 at the latest.
2. No rounding is stated for pension shares and § 24a amounts: cents are kept. The § 32b rate and tax follow the
   official examples since E3j.
3. § 23 Freigrenze is judged before an opening pot is used; whether this is right is unsettled.
4. Carryback of SO and § 23 losses is not computed (waiver claim).
5. Filing duty outside § 46 (for example for pure pensioners) is the node `filing_duty` since 01.01.2027.
6. Versorgungsbezuege cannot be separated for § 24a; they are NotSupported as pensions.
7. Church tax of members of different denominations on the flat tax stays NotSupported.
8. 2025 values of the new files are `checked: false`.
9. Church tax base (`church_tax_base`): the assessed tax plus the § 35 reduction, because § 51a Abs. 2
   Satz 3 EStG excludes § 35; the soli keeps it (§ 3 Abs. 2 SolZG has no exclusion). The limit of § 34g and
   § 35a by the tax after § 35 is not recomputed for the church tax base.
10. Teileinkuenfteverfahren: § 51a Abs. 2 Satz 2 (add § 3 Nr. 40, subtract § 3c Abs. 2) is not modelled;
    non-zero `src.<id>.partial_income_exempt` or `partial_income_nondeductible` is NotSupported.
