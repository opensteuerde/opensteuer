# E3q: partnerships, sales of shares, business leftovers

Years 2025 and 2026. Read on 22.12.2026: §§ 2a, 3, 3c, 15, 15a, 15b, 16, 17, 18, 34, 34c, 35, 36, 48c, 50a,
50d and 51a EStG, § 6 AStG, § 19 InvStG and § 10 FZulG on gesetze-im-internet.de; the amendment history of §§ 15a, 16, 17
and 35 on buzer.de; EStR and EStH 2025 on §§ 16 and 17; BMF 03.11.2016 on § 35 (with 17.04.2019 and 24.02.2025); the official
forms G, S, L, V, AUS, WA-ESt and Sonstiges 2025.

New parameters in `business.yaml`, the same in both years, all `checked: true`: `share_sale_min_holding` 1 %,
`share_sale_allowance` 9,060, `share_sale_allowance_threshold` 36,100. Reused: `capital.partial_income_exempt_share` 40 %,
`reductions.trade_tax_factor` 4, the disposal values of § 16 Abs. 4 and § 34 Abs. 3.

## 1. Separate notices (`nodes/participations.py`)

The notice (§§ 179, 180 AO) binds the assessment (§ 182 Abs. 1 AO), so its amounts are typed. One entry per notice:
`tp.<id>.participation_{n}_*`. The common case is type, kind of income, own share, with a trade also the shares of the base
amount and of the trade tax, and "does the notice name anything else?" with No.

- `current` = `share` + `special_result` + `loss_not_deductible` - `loss_offset` - 40 % of `partial_income`, the last only if
  the share contains the partial income in full (`partial_income_included`).
- `loss_not_deductible` (§ 15a Abs. 1) is at most the loss share, `loss_offset` (Abs. 2) at most the profit share, else
  refused `participation_loss_contradicts`.
- The 40 % raise the base of the church tax in both cases (§ 51a Abs. 2 Satz 2, `partial_income_adjustment`).
- `extraordinary` gets the five-year rule if paid in one year (§ 34 Abs. 2 Nr. 2 to 4).
- Trade and self-employment go into `business_profit`, farms into `agriculture_income`. Carried interest (§ 18 Abs. 1 Nr. 4)
  is typed as the taxable part the notice states.
- Sale of the whole share (§ 16 Abs. 1 Nr. 2, § 18 Abs. 3, § 14): gain from the notice before the allowance. Allowance and
  reduced rate follow the rules of own businesses and are given once, over businesses and shares together. Every partner has the
  whole allowance, decided in the income tax assessment (R 16 Abs. 13 EStR).

### § 35

Reduction = min(sum over the businesses of min(4 x base amount, trade tax), limit) (Rn. 9); base amounts of a person without
positive commercial income are left out (Rn. 10). `trade_tax_indirect` (G 57) is capped in the notice already and is added
as it is (Rn. 25, 26). Limit = tariff x positive commercial income / sum of positive kinds of income. Gains of §§ 16 and 17 are
netted in the denominator only (Rn. 14, 16, 17).

## 2. Sale of shares of at least 1 percent (`nodes/share_sales.py`, § 17)

One entry per company and year: `tp.<id>.share_sale_{n}_*`.

- `gain` = price - costs of the sale - acquisition costs - extra costs - later costs (Abs. 2, Abs. 2a)
- `partial` = 60 % of the gain or loss (§ 3 Nr. 40 Satz 1 Buchst. c, § 3c Abs. 2)
- allowance = max(0, 9,060 x p - max(0, `partial` - 36,100 x p)), at most `partial`; p = sold part of the company. It is measured
  on the taxable part (R 17 Abs. 9 EStR).
- Losses (Abs. 2 Satz 6) are asked only if there is one: `loss_shares`. They count after five years with at least 1 percent, or
  if the purchase founded such a holding or came after it. For shares received free within five years they count if the
  person before could have deducted them (`loss_predecessor`).
- Repaid capital without liquidation (Abs. 4) lowers the acquisition costs first, so it gives a gain but never a loss.
- The result is part of `business_profit`; § 34 does not apply to partial income (§ 34 Abs. 2 Nr. 1).

Shares from before 31.03.1999 or before the threshold of 1 percent can have a higher starting value (BMF 20.12.2010 and
16.12.2015); the help says so.

## 3. Credits

`withheld_income_tax` also contains construction withholding tax (`src.<id>.profit_construction_tax`,
`participation_{n}_construction_tax`): only what wage tax and prepayments left over (§ 48c Abs. 1), and the assessed research
allowance (`..._research_allowance`, § 10 FZulG; a surplus is paid out). Neither changes the surcharges.
`tp.<id>.abroad_tax_withheld` and `abroad_solidarity_withheld`: § 50a, with § 50a Abs. 7 in the same field.

## 4. Letting (Anlage V)

`rental_garages` (26). `rental_vat` opens VAT collected (27), refunded (28), paid (79) and contained in costs (84). VAT is a receipt
and a cost like any other payment; paid and input VAT belong to the let part only and are not cut by the area share. Costs are typed
without VAT. Line 12 (own use or given away free) = whole area - let area.

## 5. Refused, asked once

| Question | Code | Why |
|---|---|---|
| `participation_{n}_rare_cases` | `participation_special_cases` | §§ 3a, 5a, 15 Abs. 4, 15b, 34a, 50d Abs. 10 EStG, § 2 Abs. 4 UmwStG, § 14 KStG: findings of other years or a valuation |
| `participation_{n}_disposal_partial_income` | `participation_disposal_shares` | allowance and reduced rate have to be split between two parts of the gain (BFH X R 61/08) |
| `share_sale_{n}_event` = other | `share_sale_event` | § 6 AStG, § 17 Abs. 5 and 6, § 13 UmwStG, § 50i, price as a pension: valuation |
| `share_sale_{n}_loss_shares` = mixed | `share_sale_loss_mixed` | the loss has to be split by blocks of shares |
| `share_sale_{n}_holding_percent` below 1 | `share_sale_below_minimum` | capital income (§ 20 Abs. 2) |
| `exit_tax_shares` | `exit_tax` | § 6 AStG, § 19 Abs. 3 InvStG: valuation |
| `abroad_rare_cases` | `abroad_special_cases` | § 34c Abs. 5, § 50d Abs. 7 and 10, open losses of § 2a |
| tile `business_special` | start check | the same cases in an own business with a typed profit |
| tile `capital_special` | start check | § 15b with capital or other income (KAP 55, SO 33); letting: tile `rental_commercial` |

L 71 to 77 are not needed if the amounts follow from the profit determination, says the form; G 80, 81, 97 and 98 only describe.

## 6. Screens

| Topic | Screens | Entries |
|---|---|---|
| `participations` (group `capital`) | `participation_count`, `participation`, `participation_more`, `participation_disposal` | `participations`, `participation_{n}_*` |
| `share_sale` (group `capital`) | `share_sale_count`, `share_sale`, `share_sale_amounts` | `share_sales`, `share_sale_{n}_*` |
| `business` | `business` | `profit_construction_tax`, `profit_research_allowance` |
| `rental` | `rental_income`, `rental_costs` | `rental_garages`, `rental_vat*` |
| `abroad_income` | `abroad_rare` | `abroad_rare_cases` |
| `abroad_residence` | `residence_abroad` | `exit_tax_shares`, `abroad_tax_withheld`, `abroad_solidarity_withheld` |

The money group is full with eight tiles, so both new tiles are behind `capital_other`, renamed to name partnerships.

## 7. Tests

`pakete/steuerkern/tests/test_nodes_e3q.py`, calculations in the comments, for both years: employee with a limited partner's
share and § 35, joint practice with special expenses, sale of 10 percent below, within and above the reduction of the
allowance, loss of § 17. Form lines: `test_partnerships_and_sale_of_shares` in `pakete/app/tests/test_forms.py`.
