# E3e: five-year rule and capital income in detail

Covers gap G-5 and most of G-11 for 2025 and 2026. Statute texts were read on
21.12.2026 on gesetze-im-internet.de; the buzer.de version lists show no amendment of §§ 3c, 32d, 34 EStG and
§§ 18, 20 InvStG taking effect for 2025 or 2026. § 20 Abs. 6 Satz 5 and 6 (derivative and bad debt caps) were
repealed by the JStG 2024 and apply to no open case (§ 52 Abs. 28 EStG).

## 1. § 34 Abs. 1 EStG (`nodes/extraordinary.py`, `tax.five_year_tax`)

`E` = extraordinary income of all taxpayers, `T` = taxable income, `tax()` = basic or splitting tariff with the
progression clause, `P` = progression amount.

| Case | Formula |
|---|---|
| `T - E >= 0` (Satz 2) | `tax(T - E) + 5 x (tax(T - E + E/5) - tax(T - E))` |
| `T - E < 0` and `T > 0` (Satz 3) | `5 x tax(T/5)`, rate found with `max(0, P + T - E)` |

`E = 0` or `T = 0`: plain tariff. The rule sits in `tariff_amount`, so it also applies in the comparison of § 31,
the Riester comparison, the Günstigerprüfung and the surcharge base. Amounts are cut to full euros before the
tariff; with `P > 0` each tax is also cut to full euros. This reproduces the four examples of EStH 2025,
H 34.2, exactly (BFH 22.09.2009, IX R 93/07; BFH 11.12.2012, IX R 23/11). Without § 34 the progression clause
keeps cents as before (open point: H 34.2 cuts the tax to full euros).

Solidarity surcharge: computed from the reduced income tax. Church tax: the state rate on the reduced tax.

### Inputs

| Fact | Meaning |
|---|---|
| `src.<id>.severance` | compensation (§ 24 Nr. 1), contained in the gross wage (certificate line 3, shown in line 19) |
| `src.<id>.multi_year_wage` | pay for several years (§ 34 Abs. 2 Nr. 4), contained in the gross wage |
| `src.<id>.extraordinary_concentrated` | Zusammenballung, yes/no; required as soon as one of the two is above 0 |
| `src.<id>.extraordinary_costs` | costs caused only by these payments; counted as work expenses, do not enter them twice |
| `src.<id>.profit_extraordinary`, `..._concentrated` | the same for business and self-employed profit |

Not concentrated: taxed normally. Employment: `E = payments - direct costs - max(0, other work expenses -
ordinary wages)`; the lump sum of § 9a is used against the ordinary wages first (practice following BFH
29.10.1998, XI R 63/97; the judgment was not read for this stage).

### NotSupported or refused

- Disposal gains (§ 34 Abs. 2 Nr. 1, Abs. 3, § 16): see `e3g-business.md`.
- Back payments of pensions and Versorgungsbezüge for several years: start check `pension_back_payment`.
- Usage fees and interest (§ 34 Abs. 2 Nr. 3): no input (rental income).
- § 34b (forestry) and the partial church tax remission some states grant on application: not modelled.
- Payments negative, costs above payments, payments above the wage of the source: NotSupported.

Since 2025 the employer no longer applies the rule in wage tax withholding (the current § 39b Abs. 3 EStG has
no reference to § 34), so the whole relief appears in the return.

## 2. Capital income (`nodes/capital.py`)

| Topic | Formula / rule | Citation |
|---|---|---|
| Related parties, 10 % shareholder | `cap_tariff_taxed` (net, may be negative) joins the sum of income; no saver allowance, no loss pots | § 32d Abs. 2 Nr. 1 |
| Option for a shareholding (25 %, or 1 % with professional influence; yes/no input) | `60 % x dividends - 60 % x expenses` joins the sum of income; without application the dividends are ordinary capital income and expenses are ignored | § 32d Abs. 2 Nr. 3, § 3 Nr. 40 Satz 1 d, § 3c Abs. 2 |
| Partial income in a business | `profit - partial_income_exempt + partial_income_nondeductible` | §§ 3 Nr. 40, 3c Abs. 2 |
| Church tax with partial income | tax difference for `T + exempt - nondeductible` added to the church tax base | § 51a Abs. 2 Satz 2 |
| Assessment of withheld income | all aggregates are always assessed and the withheld tax credited, so the application of Abs. 4 needs no input | § 32d Abs. 3, 4 |
| No withholding (foreign broker, private loan, tax refund interest) | amounts go into the normal fields; `cap_without_withholding` makes the assessment mandatory (`32d`) | § 32d Abs. 3 Satz 3 |
| Foreign tax | `q = cap_foreign_tax + sum(min(paid, 25 % x income))` per item; flat tax `max(0, 25 % x e - q) / (1 + 25 % x k)` | § 32d Abs. 1 Satz 4, Abs. 5 |
| Günstigerprüfung | unchanged comparison of tax, soli and church tax; in the tariff variant `min(q, additional tariff tax on the capital)` is credited before the reductions | § 32d Abs. 6 |
| Loss pots | shares separate (Satz 4, unconstitutional per BVerfG 17.11.2026 but applicable up to 31.12.2027); other losses offset all capital income | § 20 Abs. 6 |
| Saver allowance | joint 2,000 EUR over the capital income of both spouses, which equals the transfer of Abs. 9 Satz 3 | § 20 Abs. 9 |

### Advance lump sum of investment funds

Only for holdings without a German tax certificate (`fund_items`); German banks already include it. Per
holding: `basic = value at start x base rate x 70 %`, `limit = max(0, value end - value start +
distributions)`, `lump = max(0, min(basic, limit) - distributions) x (12 - months before purchase) / 12`,
then the partial exemption of § 20 InvStG. It counts as received on the first working day of the next year, so
assessment year 2025 uses the base rate of 2024 (2.29 %) and 2026 that of 2025 (2.53 %). Gains from a later
sale must be entered reduced by the lump sums already taxed (§ 19 Abs. 1 Satz 3 InvStG).

`advance_lump_sum_base_rate_previous_year` of 2025 is `checked: false`: only a third-party copy of the BMF
letter of 05.01.2024 was available.

### NotSupported or refused

- Life insurance (§ 32d Abs. 2 Nr. 2) and hidden profit distributions (Nr. 4): start check `capital_special`.
- Foreign tax on income under § 32d Abs. 2: not computed. Other income (§ 34c): see `e3h-foreign.md`.
- Bank losses without a loss certificate (§ 20 Abs. 6 Satz 5 as numbered in the current text) cannot be told
  apart from other losses; the help text asks not to enter them (assumption).
- Old protected fund units, computation of disposal gains from purchase data, KAP-BET: not modelled.
- Church tax with partial income where reductions use up the whole tax: NotSupported.

## 3. Catalogue entries: intended topic and screen

| Entries | topic | screen |
|---|---|---|
| `severance`, `multi_year_wage`, `extraordinary_concentrated`, `extraordinary_costs` | `severance` (group job) | `severance` |
| `profit_extraordinary`, `profit_extraordinary_concentrated` | `severance` | `business_severance` |
| `cap_without_withholding` | `capital` (group money) | `capital_withholding` |
| `foreign_tax_items`, `foreign_tax_{n}_income`, `foreign_tax_{n}_paid` | `capital_foreign` (money) | `foreign_tax` |
| `fund_items`, `fund_{n}_type`, `_value_start`, `_value_end`, `_distributions`, `_months_before` | `capital_foreign` | `fund` |
| `cap_option_dividends`, `cap_option_expenses`, `cap_option_request` | `capital_shareholding` (money) | `shareholding` |
