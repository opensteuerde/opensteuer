# E3j: smaller gaps for private persons

For 2025 and 2026. Statutes were read on gesetze-im-internet.de on 21. and
22.12.2026, the versions of 2025 in the amendment lists of buzer.de. The progression clause and the hardship
relief correct existing nodes.

"Refused" always means: the fact is asked for and the calculation ends as `unsupported` with the reason, never
with a number.

## 1. Church tax (`nodes/church.py`)

`B` = income tax of § 51a Abs. 2 EStG (after child allowances), `T` = taxable income of the same base, `r` = rate
of the state, `F` = part of `B` at the flat rate of § 32d, `m` = months of liability.

| Case | Formula |
|---|---|
| every taxpayer is a member | `min(r x (B - F), cap% x T) + r x F`; the cap only where the church applies it by itself |
| spouses of different churches | each owes half of the rate, the sum is the same as above |
| one of two spouses is a member | `max(min(r x (B - F) x share, cap% x T x income share), fee(T)) + r x F_own` |
| liability for a part of the year | yearly amount `x m / 12` per state, summed after a move |

- `share`: tax of the basic tariff on the sum of income of the spouse, divided by the same for both; Bavaria: by the
  sums of income. A negative sum counts as 0.
- `fee(T)`: table of the special church fee (besonderes Kirchgeld), 96 to 3,600 EUR, nothing below 50,000 EUR.
- `F_own`: flat tax on the capital income of the member; `capital_flat_tax` splits per spouse.
- Cents are cut. The rules per state and church are in `regeln/<year>/church-tax.yaml` (`rules_<state>`).

What is known per state (2025 and 2026 unless stated):

| State | Couple with one member | Cap | Basis |
|---|---|---|---|
| SN, BB | both churches | both | read in official publications |
| ST, TH, MV, HH, SH | Protestant only | Protestant only | read in official publications |
| BE, NW, BW, BY | both churches | both | `checked: false`, a part of the source is a reprint or an overview |
| NI | 2025 only | 2025 only | `checked: false`; no notice for 2026 found |
| HE, RP, SL | refused | none applied by itself | `checked: false` |
| HB | refused | refused above 3 % of `T` | no source |

Refused: parishes with other rates or churches than the state (`church_area_special`); other religious bodies in
the special cases; spouses with different rates or a different number of months; a part-year liability together
with flat-rate capital income; the special fee when the marriage did not last the whole year or the spouse pays
dues to another body (`hh.church_fee_special_case`); different capital tax per spouse with loss pots or foreign tax.
A cap on application is a decision of the church outside the assessment and is not applied.

| Entry | topic | screen |
|---|---|---|
| `tp.{taxpayer}.church_denomination` | family | church |
| `tp.{taxpayer}.church_months` | family | church |
| `tp.{taxpayer}.church_months_previous_state` | family | church |
| `tp.{taxpayer}.church_previous_state` | family | church |
| `tp.{taxpayer}.church_area_special` | family | church |
| `hh.church_fee_special_case` | family | church |

## 2. Tax-free wages, mobility premium, savings bonus (`nodes/employee_benefits.py`)

**Wages after the standard retirement age** (§ 3 Nr. 21 EStG, "Aktivrente", from 2026; FAQ of the ministry of
25.06.2026). The certificate shows the taxed wage and, in an extra line, the tax-free amount `A`; `A` never
enters the wages.

- Check: `A <= 2,000 x months`; `months <=` months of the year after the month in which the standard age of
  § 235 Abs. 2 or § 35 SGB VI is reached (the age is complete on the day before the birthday). 2025: any `A` refused.
- Work expenses: `max(actual x W / (W + A), 1,230)` with `W` = taxed wages; union fees are split the same way.
- Contributions on the certificate already cover only the taxed share (LStH 2026, Anhang 23).

Refused: wages taxed although exempt (`active_pension_missed`); voluntary or private health insurance (certificate
shows the full amount); work expenses above the lump sum with several jobs or a part of the year.

**Mobility premium** (§§ 101 to 107 EStG), on application:

`D` = distance allowances from the 21st full km (commute of jobs and of cash-accounting businesses, family trips of
a double household), `W` = all work expenses of the jobs (2025 with, 2026 without union fees), `G` = basic allowance
(joint twice), `T` = taxable income.

`premium = 14 % x min(min(D_jobs, max(0, W - 1,230)) + D_business, max(0, G - T))`, cents cut, 0 below 10 EUR.
It lowers `balance`; the assessed tax and the surcharges do not change.

Refused with an application: allowance capped at 4,500 EUR, reduced by the employer or replaced by ticket costs
(the act does not say which kilometres remain); family trips with a reimbursement; a business entered only with its
result; tax-free wages under § 3 Nr. 21.

**Savings bonus** (§ 13 5. VermBG; BMF letter on the 5. VermBG from 2024, Rn. 70, 82, 88; § 6 VermBDV), per person:
`ceil(20 % x min(400, ceil(funds))) + ceil(9 % x min(470, ceil(building)))` if the taxable income after all child
allowances is at most 40,000 EUR, joint 80,000. Own result node, not part of `balance`, because it is paid at the
end of the blocking period. Refused: several contracts of the same kind; only flat-taxed capital income or tax-free
parts of income lift the income above the limit (§ 2 Abs. 5a EStG not addressed by the letter).

| Entry | topic | screen |
|---|---|---|
| `src.{source}.active_pension_tax_free` | job | active_pension |
| `src.{source}.active_pension_missed` | job | active_pension |
| `src.{source}.active_pension_full_health` | job | active_pension |
| `tp.{taxpayer}.active_pension_months` | job | active_pension |
| `hh.mobility_premium_request` | job | commute |
| `tp.{taxpayer}.savings_funds` | job | savings_bonus |
| `tp.{taxpayer}.savings_building` | job | savings_bonus |
| `tp.{taxpayer}.savings_several_contracts` | job | savings_bonus |

## 3. Moving costs (`nodes/moving.py`)

R 9.9 LStR, §§ 6 to 10 BUKG, BMF letter of 28.12.2023 (BStBl I 2024 S. 84). Per job:

`transport + travel + double rent + agent (rented home) + sum min(tuition per child, 1,286) + max(proven other
costs, L) - reimbursement`, at least 0, added to the actual work expenses.

`L` = 964 EUR + 643 EUR per further person (without an own dwelling before and after: 193 EUR), plus 50 percent for
a second move for work within five years (§ 10 Abs. 5 BUKG). `L` counts only in the year of the move and not when
the move starts or ends a double household (R 9.11 Abs. 9 LStR). The amounts are stored by the day from which they
apply (`employment.moving_amounts`); the day before loading decides. Travel and meal amounts are taken as entered
(the help text names the rates).

Refused: moves across the border (AUV); a move before 01.03.2024; several moves in one assessment with further
persons (each person counts once, § 10 Abs. 6 BUKG). Moves of the self-employed are business expenses and are
entered there.

All entries: topic job; screens `moving` (`moving`, `moving_date`, `moving_abroad`, `moving_own_dwelling`,
`moving_other_persons`), `moving_details` (`moving_again_within_five_years`, `moving_double_household`,
`moving_reimbursement`), `moving_costs` (`moving_transport`, `moving_travel`, `moving_double_rent`,
`moving_agent_fees`, `moving_other_costs`), `moving_tuition` (`moving_tuition_children`,
`moving_child_{n}_tuition`).

## 4. Capital income (`nodes/capital_special.py`)

**Insurance payouts** (§ 20 Abs. 1 Nr. 6, § 32d Abs. 2 Nr. 2, § 52 Abs. 28 EStG), per policy, `U` = payout - premiums:

| Contract | Taxed |
|---|---|
| before 2005 | tax-free, or the interest the insurer certified, at the flat rate |
| from 2005, twelve years over and age 60 (contracts from 2012: 62) | `U x 50 %` at the tariff, unless the death cover is too low |
| from 2005, otherwise | `U - 15 % x fund part` at the flat rate; a loss is an ordinary capital loss |

The half gains use the saver allowance before all other capital income (BMF letter of 14.05.2025, Rn. 129); they do
not take part in the netting of losses (§ 32d Abs. 2 Nr. 2 Satz 2). Tax withheld by the insurer goes into the
fields of the bank. The letter was read in a reprint.

**Fund units bought before 2009** (§ 56 Abs. 6 InvStG): the gain since 2018, after the partial exemption as on the
tax certificate, is tax-free up to the personal rest of 100,000 EUR; the gain is part of the capital income entered
elsewhere, the engine deducts `min(gain, rest)`. Losses are not netted against it. The rest is asked for every year
and taken from the last notice; it is no carry-forward pot. Shares bought before 2009 are tax-free and not entered.
Units bought from 2009 to 2017: the certificate contains the fictitious gain of 2017; without a German bank it is
entered in `cap_other`.

**Community** (Anlage KAP-BET): share of the gains and losses from shares and of the other income, from the notice.

Refused: policies bought or managed for one owner; losses and fund income where only half counts; different church
tax per spouse together with half gains; hidden profit distributions (start check `capital_special`).

Topic money for all; screens: `capital_community` (`cap_community_other`, `cap_community_shares`), `old_funds`
(`old_fund_gains`, `old_fund_allowance_left`), `insurance` (`insurance_items`, `insurance_{n}_contract_date`,
`insurance_{n}_bought_or_managed`), `insurance_old` (`insurance_{n}_old_tax_free`, `insurance_{n}_old_interest`),
`insurance_payout` (`insurance_{n}_payment_date`, `insurance_{n}_payout`, `insurance_{n}_premiums`,
`insurance_{n}_fund_part`, `insurance_{n}_low_death_cover`).

## 5. Donations into the capital stock of a foundation (`foundation_donations_deduction`)

§ 10b Abs. 1a EStG; guidance of the tax administration NRW on foundations (01.07.2026) with the examples of the
BMF letter of 18.12.2008. `P` = donated this year + open from the last nine years, `U` = deducted in the last nine
years, `M` = 1 million EUR (joint 2 million).

The deduction is the amount the taxpayer chooses, `0 <= chosen <= min(P, M - U)`; it is a special expense beside the
caps of Abs. 1 and counts against the lump sum of § 10c. The rest stays in the finding of the office: `P` and `U`
are asked for every year, there is no carry-forward pot. After ten years the rest is an ordinary donation
carry-forward (pot `large_donation`).

Refused: a chosen amount above the limit; the joint application of § 26a Abs. 2 Satz 2. An amount above the income
of the year is lost (help text). Topic special, screen `foundation`: `hh.foundation_donations`,
`hh.foundation_carried`, `hh.foundation_used_nine_years`, `hh.foundation_deduct`.

## 6. Co-owned objects under § 35c (`nodes/energy.py`)

BMF letter of 21.08.2025 (IV C 1 - S 2296-c/00004/018/050), Rn. 31, 33 to 35, 56. `q` = own share (parts / whole;
spouses assessed jointly together), halved for the joint application of § 26a Abs. 2 Satz 2:

`claim = min(q x costs x 7 % (6 %) + q x consultant x 50 % (first year), q x 14,000 (12,000), q x 40,000 - earlier
claims)`

Costs are those of the whole object. If each co-owner lives in an own flat of the building, each has the full caps
for the own costs (Rn. 35): the answer to `co_owned` is no. Corrected on the way: the consultant costs are inside the
yearly cap (Rn. 56, example 10), before they were added on top; and the halves of separately assessed spouses share
one cap.

Refused: a share that changed hands within the three years (Rn. 36 to 39). Topic home, screen `energy_ownership`:
`hh.energy_{n}_co_owned`, `hh.energy_{n}_share_own`, `hh.energy_{n}_share_whole`,
`hh.energy_{n}_ownership_changed`.

## 7. Together with foreign income (E3h) and business cars (E3k)

| Case | Result |
|---|---|
| foreign income under the progression clause | rate cut to four decimals, tax to full euros; increased income of 0 or less: no tax |
| the same with the reduced rate of § 34 Abs. 3 | average rate on taxable plus foreign income; 14 percent if that sum is not positive |
| five-year rule, negative remaining income and negative foreign income | refused |
| mobility premium with exempt foreign wages | unchanged: foreign costs are no deductible work expenses, exempt wages no taxable income (§ 101 EStG) |
| mobility premium with trips by business car | the allowance counts (§ 4 Abs. 5 Satz 1 Nr. 6 Satz 2 EStG); refused with flat expenses |
| tax-free wages under § 3 Nr. 21 with foreign wages under the progression clause | refused |
| church tax with a residence abroad or a move to or from Germany | refused (`residency_check`); the months of section 1 only cover Germany |
| moving costs with a residence abroad or a move in the year | `moving_abroad` must be answered; yes is refused |
| hardship relief with foreign wages without wage tax | part of the common sum of both spouses, after their work expenses |
| savings bonus | taxable income only; exempt income and the credit of § 34c change nothing |
| § 35c with consultant costs | limited by the tax left after the credit of § 34c |
